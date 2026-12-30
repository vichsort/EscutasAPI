"""Tela "Toda a discografia": canônicos e não canônicos numa lista só."""
from datetime import datetime, timezone

import pytest

from app.exceptions import SpotifyRateLimitError
from app.extensions import cache, limiter
from app.models import Album, AlbumCurationVote, AlbumReview, Artist

URL = "/api/artists/art1/discography/full"


@pytest.fixture(autouse=True)
def sem_estado_compartilhado(app):
    cache.clear()
    limiter.enabled = False
    yield
    limiter.enabled = True
    cache.clear()


def _item(album_id, nome, data, tipo="album"):
    return {"id": album_id, "name": nome, "album_type": tipo, "release_date": data,
            "artists": [{"id": "art1", "name": "Banda"}], "images": [{"url": f"https://img/{album_id}.jpg"}]}


@pytest.fixture
def artista(test_db, user_mock):
    """Artista já sincronizado, com um disco canônico no banco."""
    user_mock.token_expires_at = 4102444800
    agora = datetime.now(timezone.utc)
    test_db.session.add(Artist(spotify_artist_id="art1", name="Banda", image_url="https://img/a.jpg",
                               last_synced_at=agora, discography_synced_at=agora))
    test_db.session.flush()
    test_db.session.add(Album(spotify_album_id="alb", name="Um", clean_name="Um", artist_name="Banda",
                              artist_spotify_id="art1", cover_url="https://img/alb.jpg",
                              release_date="2020-01-01", is_canonical=True, last_synced_at=agora))
    test_db.session.commit()


@pytest.fixture
def spotify(mock_spotify):
    """Duas páginas, na ordem do Spotify: por tipo, não por data. O "alb" vem repetido."""
    sp = mock_spotify.return_value
    segunda = {"items": [_item("hits", "Best of Banda", "2022", "compilation"),
                         _item("alb", "Um", "2020-01-01")], "next": None}
    sp.artist_albums.return_value = {
        "items": [_item("alb", "Um", "2020-01-01"), _item("vivo", "Um (Live)", "2021-05-01"),
                  _item("single", "Um", "2019-11-01", "single")],
        "next": "pagina2",
    }
    sp.next.return_value = segunda
    return sp


def _abrir(client):
    resposta = client.get(URL)
    assert resposta.status_code == 200, resposta.get_json()
    return resposta.get_json()["data"]


def test_traz_tudo_do_mais_novo_para_o_mais_antigo(auth_client, artista, spotify):
    dados = _abrir(auth_client)

    assert dados["artist"]["name"] == "Banda"
    assert [(d["spotify_album_id"], d["is_canonical"]) for d in dados["discography"]] == [
        ("hits", False), ("vivo", False), ("alb", True), ("single", False)
    ]
    grupos = spotify.artist_albums.call_args.kwargs["include_groups"]
    assert set(grupos.split(",")) == {"album", "single", "compilation"}


def test_marca_so_a_edicao_avaliada(auth_client, user_mock, test_db, artista, spotify):
    _abrir(auth_client)  # a lista já está em cache
    test_db.session.add(AlbumReview(user_id=user_mock.id, spotify_album_id="single", album_name="Um",
                                    artist_name="Banda"))
    test_db.session.commit()

    avaliados = [d["spotify_album_id"] for d in _abrir(auth_client)["discography"] if d["is_completed"]]

    assert avaliados == ["single"]
    spotify.artist_albums.assert_called_once()


def test_voto_da_comunidade_vale_na_hora(auth_client, user_mock, test_db, artista, spotify, um_voto_decide):
    _abrir(auth_client)
    test_db.session.add(AlbumCurationVote(user_id=user_mock.id, spotify_album_id="alb", is_canonical=False))
    test_db.session.commit()

    assert not any(d["is_canonical"] for d in _abrir(auth_client)["discography"])


def test_canonico_fora_da_lista_do_spotify_continua_aparecendo(auth_client, artista, spotify):
    spotify.artist_albums.return_value = {"items": [_item("single", "Um", "2019", "single")], "next": None}

    assert [d["spotify_album_id"] for d in _abrir(auth_client)["discography"]] == ["alb", "single"]


def test_cota_estourada_retorna_503_e_nao_fica_em_cache(auth_client, artista, spotify):
    spotify.artist_albums.side_effect = SpotifyRateLimitError(quota_exceeded=True, retry_after=60)
    assert auth_client.get(URL).status_code == 503

    spotify.artist_albums.side_effect = None
    assert len(_abrir(auth_client)["discography"]) == 4
