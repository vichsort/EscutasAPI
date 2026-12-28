"""Frente A: escreve -> lê -> vê a mudança na hora, e nada de objetos ou falhas no cache."""
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from flask_jwt_extended import create_access_token

from app.extensions import cache, limiter
from app.models import Album, Artist, User
from app.services import AlbumService, ArtistService, SpotifyService
from app.services.spotify_sync_service import SpotifySyncService

# Capturado no import, antes de o fixture mock_spotify trocar o get_client pelo dublê
GET_CLIENT_REAL = SpotifyService.get_client


@pytest.fixture(autouse=True)
def ambiente(app):
    cache.clear()
    limiter.enabled = False
    yield
    limiter.enabled = True
    cache.clear()


@pytest.fixture
def visitante(test_db):
    user = User(spotify_id="visitante", display_name="Visitante", access_token="a", refresh_token="b")
    test_db.session.add(user)
    test_db.session.commit()
    return user


@pytest.fixture(params=["dono", "visitante"])
def leitor(request, app, user_mock, visitante):
    """Lê a biblioteca e o calendário do user_mock, como ele mesmo ou como outro usuário."""
    dono_id = str(user_mock.id)
    quem = user_mock if request.param == "dono" else visitante
    headers = {"Authorization": f"Bearer {create_access_token(identity=str(quem.id))}"}
    http = app.test_client()

    class Leitor:
        eh_dono = request.param == "dono"

        def lista(self):
            r = http.get(f"/api/users/{dono_id}/reviews", headers=headers)
            assert r.status_code == 200
            return r.get_json()["data"]

        def calendario(self):
            r = http.get(f"/api/users/{dono_id}/calendar?month=4&year=2026", headers=headers)
            assert r.status_code == 200
            return [rev for dia in r.get_json()["data"].values() for rev in dia]

        def tudo(self):
            return self.lista(), self.calendario()

    return Leitor()


def _criar(auth_client, album_id="alb1"):
    r = auth_client.post("/api/reviews", json={
        "album": {"id": album_id, "name": "Album", "artist": "Banda"},
        "tracks": [{"id": "t1", "name": "Faixa", "track_number": 1, "userScore": 8}],
        "listened_date": "15/04/2026",
        "review_text": "antes",
    })
    assert r.status_code == 201
    return r.get_json()["data"]["id"]


# --- Lista e calendário ---

def test_criar_review_aparece_na_hora(auth_client, leitor):
    assert leitor.tudo() == ([], [])
    review_id = _criar(auth_client)
    for reviews in leitor.tudo():
        assert [r["id"] for r in reviews] == [review_id]


def test_editar_review_aparece_na_hora(auth_client, leitor):
    review_id = _criar(auth_client)
    for reviews in leitor.tudo():
        assert reviews[0]["review_text"] == "antes"

    assert auth_client.put(f"/api/reviews/{review_id}", json={"review_text": "depois"}).status_code == 200
    for reviews in leitor.tudo():
        assert reviews[0]["review_text"] == "depois"


def test_tornar_privada_some_na_hora_para_o_visitante(auth_client, leitor):
    review_id = _criar(auth_client)
    for reviews in leitor.tudo():
        assert len(reviews) == 1

    assert auth_client.put(f"/api/reviews/{review_id}", json={"is_private": True}).status_code == 200
    for reviews in leitor.tudo():
        assert len(reviews) == (1 if leitor.eh_dono else 0)


def test_apagar_review_some_na_hora(auth_client, leitor):
    review_id = _criar(auth_client)
    for reviews in leitor.tudo():
        assert len(reviews) == 1

    assert auth_client.delete(f"/api/reviews/{review_id}").status_code == 200
    assert leitor.tudo() == ([], [])


# --- Progresso de platina ---

@pytest.fixture
def discografia(test_db, monkeypatch):
    artist = Artist(spotify_artist_id="art1", name="Banda")
    test_db.session.add(artist)
    test_db.session.flush()
    for i in (1, 2):
        test_db.session.add(Album(
            spotify_album_id=f"alb{i}", name=f"Disco {i}", clean_name=f"Disco {i}", artist_name="Banda",
            artist_spotify_id="art1", release_date=f"202{i}-01-01", is_canonical=True,
        ))
    test_db.session.commit()
    sync = MagicMock(side_effect=lambda artist_id, sp=None: Artist.query.filter_by(spotify_artist_id=artist_id).first())
    monkeypatch.setattr(SpotifySyncService, "sync_artist_discography", sync)
    return sync


def _stats(user):
    return ArtistService.get_platinum_progress(user, "art1")["stats"]


def test_platina_acompanha_criar_e_apagar_review(auth_client, user_mock, visitante, discografia, mock_spotify):
    # Mesmo cliente em todas as chamadas: o teste não pode passar só porque o cliente mudou
    assert _stats(user_mock)["completed_count"] == 0
    assert _stats(visitante)["completed_count"] == 0

    primeira = _criar(auth_client, "alb1")
    assert _stats(user_mock)["completed_count"] == 1
    _criar(auth_client, "alb2")
    assert _stats(user_mock)["is_platinum"] is True
    assert _stats(visitante)["completed_count"] == 0

    assert auth_client.delete(f"/api/reviews/{primeira}").status_code == 200
    assert _stats(user_mock)["is_platinum"] is False


def test_platina_acompanha_voto_da_curadoria(auth_client, user_mock, discografia, um_voto_decide):
    assert _stats(user_mock)["total_required"] == 2
    assert auth_client.post("/api/albums/alb2/curate", json={"is_canonical": False}).status_code == 200
    assert _stats(user_mock)["total_required"] == 1


def test_segunda_visita_ao_artista_nao_volta_ao_spotify(user_mock, test_db, mock_spotify):
    """Quem poupa a cota é o prazo gravado no banco (Artist.needs_discography_sync), não um cache."""
    test_db.session.add(Artist(spotify_artist_id="art1", name="Banda", last_synced_at=datetime.now(timezone.utc)))
    test_db.session.commit()
    primeiro, segundo = MagicMock(), MagicMock()
    primeiro.artist_albums.return_value = {"items": [], "next": None}

    mock_spotify.return_value = primeiro
    _stats(user_mock)
    mock_spotify.return_value = segundo
    _stats(user_mock)

    primeiro.artist_albums.assert_called_once()
    assert segundo.method_calls == []


# --- Catálogo: cliente fora da chave, curadoria fora do cache ---

def _album_spotify():
    return {
        "id": "alb1", "name": "Disco", "album_type": "album", "images": [], "release_date": "2021-01-01",
        "artists": [{"id": "art1", "name": "Banda"}],
    }


def test_busca_de_albuns_reusa_cache_e_aplica_voto(auth_client, user_mock, discografia, mock_spotify, um_voto_decide):
    primeiro, segundo = MagicMock(), MagicMock()
    for sp in (primeiro, segundo):
        sp.search.return_value = {"albums": {"items": [_album_spotify()]}}

    mock_spotify.return_value = primeiro
    assert AlbumService.search_albums(user_mock, "disco")[0].is_canonical is True

    auth_client.post("/api/albums/alb1/curate", json={"is_canonical": False})
    mock_spotify.return_value = segundo
    assert AlbumService.search_albums(user_mock, "disco")[0].is_canonical is False
    segundo.search.assert_not_called()


def test_detalhes_do_album_reusam_cache_e_aplicam_voto(auth_client, user_mock, discografia, mock_spotify, monkeypatch, um_voto_decide):
    sync = MagicMock(side_effect=lambda album_id, sp=None: Album.query.filter_by(spotify_album_id=album_id).first())
    monkeypatch.setattr(SpotifySyncService, "sync_album", sync)
    Album.query.update({Album.total_tracks: 0})

    assert AlbumService.get_album_details(user_mock, "alb1").is_canonical is True
    auth_client.post("/api/albums/alb1/curate", json={"is_canonical": False})
    mock_spotify.return_value = MagicMock()
    assert AlbumService.get_album_details(user_mock, "alb1").is_canonical is False
    assert sync.call_count == 1


@pytest.mark.parametrize("logado", [True, False])
def test_busca_de_artistas_reusa_cache_com_cliente_novo(user_mock, mock_spotify, logado):
    user = user_mock if logado else None
    primeiro, segundo = MagicMock(), MagicMock()
    primeiro.search.return_value = {"artists": {"items": [{"id": "art1", "name": "Banda", "images": []}]}}

    mock_spotify.return_value = primeiro
    esperado = ArtistService.search_artists(user, "banda")
    mock_spotify.return_value = segundo
    assert ArtistService.search_artists(user, "banda") == esperado
    segundo.search.assert_not_called()


# --- Falhas e clientes ---

def test_falha_ao_buscar_generos_nao_fica_em_cache(user_mock, mock_spotify):
    sp = mock_spotify.return_value
    sp.artist.side_effect = RuntimeError("spotify fora do ar")
    assert SpotifyService.get_artist_genres(user_mock, "art1") == []

    sp.artist.side_effect = None
    sp.artist.return_value = {"genres": ["rock"]}
    assert SpotifyService.get_artist_genres(user_mock, "art1") == ["rock"]


def test_cliente_usa_sempre_o_token_atual(app, user_mock):
    """Token renovado por outro worker: este processo só fica sabendo pelo banco."""
    assert GET_CLIENT_REAL(user_mock)._auth == "fake_token"
    user_mock.access_token = "token_renovado"
    assert GET_CLIENT_REAL(user_mock)._auth == "token_renovado"
