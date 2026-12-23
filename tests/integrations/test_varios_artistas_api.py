"""Álbum com mais de um artista: a API devolve o id e o nome de cada um."""
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from app.exceptions import SpotifyRateLimitError
from app.extensions import cache
from app.models import Album, AlbumTrack, Artist
from app.services.artist_service import ArtistService

DOIS = [{"id": "art1", "name": "Ana"}, {"id": "art2", "name": "Bia"}]


@pytest.fixture(autouse=True)
def cache_limpo(app):
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def sp(mock_spotify, user_mock, test_db):
    user_mock.token_expires_at = 4102444800
    test_db.session.commit()
    cliente = MagicMock()
    cliente.artist.return_value = {"id": "art1", "name": "Ana", "images": [], "genres": ["mpb"]}
    cliente.album.return_value = {
        "id": "alb1", "name": "Dueto", "album_type": "album", "artists": DOIS, "images": [],
        "release_date": "2020-01-01", "total_tracks": 1,
        "tracks": {"items": [{"id": "t1", "name": "Faixa", "track_number": 1, "duration_ms": 1000}], "next": None},
    }
    mock_spotify.return_value = cliente
    return cliente


@pytest.fixture
def antigo(test_db):
    """Álbum em dia, mas sincronizado antes de a coluna `artists` existir."""
    def _antigo(artist_name="Ana, Bia"):
        agora = datetime.now(timezone.utc)
        test_db.session.add(Artist(spotify_artist_id="art1", name="Ana", genres=["mpb"], last_synced_at=agora))
        test_db.session.flush()
        test_db.session.add(Album(
            spotify_album_id="alb1", name="Dueto", clean_name="Dueto", artist_name=artist_name,
            artist_spotify_id="art1", release_date="2020-01-01", total_tracks=1, is_canonical=False,
            last_synced_at=agora,
        ))
        test_db.session.flush()
        test_db.session.add(AlbumTrack(spotify_track_id="t1", album_spotify_id="alb1", name="Faixa",
                                       track_number=1, duration_ms=1000))
        test_db.session.commit()
    return _antigo


def _detalhes(client):
    resposta = client.get("/api/albums/alb1")
    assert resposta.status_code == 200, resposta.get_json()
    return resposta.get_json()["data"]


def _criar(client, album_id="alb1", artist="Ana, Bia"):
    resposta = client.post("/api/reviews", json={
        "album": {"id": album_id, "name": "Dueto", "artist": artist, "artist_id": "art1"},
        "tracks": [{"id": "t1", "name": "Faixa", "track_number": 1, "userScore": 8.0}],
    })
    assert resposta.status_code == 201, resposta.get_json()
    return resposta.get_json()["data"]


def test_detalhes_resumo_e_review_trazem_os_dois(auth_client, app, sp):
    album = _detalhes(auth_client)
    assert album["artists"] == DOIS
    assert (album["artist"], album["spotify_artist_id"]) == ("Ana, Bia", "art1")

    review = _criar(auth_client)
    visitante = app.test_client()
    assert visitante.get(f"/api/reviews/{review['id']}").get_json()["data"]["artists"] == DOIS
    assert visitante.get("/api/albums/alb1/reviews").get_json()["meta"]["album"]["artists"] == DOIS


def test_busca_e_tocando_agora_trazem_os_dois(auth_client, sp):
    item = {k: v for k, v in sp.album.return_value.items() if k != "tracks"}
    sp.search.return_value = {"albums": {"items": [item]}}
    sp.current_user_playing_track.return_value = {
        "is_playing": True, "currently_playing_type": "track", "item": {"name": "Faixa", "album": item},
    }

    assert auth_client.get("/api/albums/search?q=dueto").get_json()["data"][0]["artists"] == DOIS
    tocando = auth_client.get("/api/me/now-playing").get_json()["data"]["album"]
    assert (tocando["artists"], tocando["spotify_artist_id"]) == (DOIS, "art1")


def test_album_antigo_ganha_os_artistas_sem_perder_nada(auth_client, sp, antigo):
    antigo()

    assert _detalhes(auth_client)["artists"] == DOIS
    _detalhes(auth_client)

    sp.album.assert_called_once()
    album = Album.query.one()
    assert album.artists == DOIS
    assert album.is_canonical is False
    assert AlbumTrack.query.count() == 1


def test_album_antigo_abre_mesmo_com_o_spotify_fora_e_tenta_de_novo(auth_client, sp, antigo):
    antigo()
    completo = sp.album.return_value
    sp.album.side_effect = SpotifyRateLimitError(retry_after=30)

    album = _detalhes(auth_client)
    assert (album["artists"], album["artist"], album["spotify_artist_id"]) == ([], "Ana, Bia", "art1")
    assert len(album["tracks"]) == 1

    sp.album.side_effect = None
    sp.album.return_value = completo
    assert _detalhes(auth_client)["artists"] == DOIS


def test_album_antigo_de_um_artista_nao_vai_ao_spotify(auth_client, sp, antigo):
    antigo(artist_name="Ana")

    assert _detalhes(auth_client)["artists"] == [{"id": "art1", "name": "Ana"}]
    sp.album.assert_not_called()


def test_review_de_album_fora_do_banco_ou_customizado(auth_client, sp):
    assert _criar(auth_client)["artists"] == []
    assert _criar(auth_client, "fora", artist="Ana")["artists"] == [{"id": "art1", "name": "Ana"}]
    assert _criar(auth_client, None)["artists"] == []


def test_platina_continua_sendo_so_do_primeiro_artista(auth_client, sp):
    _detalhes(auth_client)

    assert set(ArtistService.get_progress_stats(None, ["art1", "art2"])) == {"art1"}
