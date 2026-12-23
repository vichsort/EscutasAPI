"""Álbum com mais de um disco: ordem das faixas no álbum, na review e no wrapped."""
from unittest.mock import MagicMock

import pytest

from app.extensions import cache, limiter
from app.models import AlbumReview, AlbumTrack, TrackReview
from app.services.spotify_sync_service import SpotifySyncService
from app.utils.stats_util import _best_track_ids

# Os ids não seguem a ordem dos discos, para o desempate por id não esconder um erro
FAIXAS = [("z", 1, 1), ("y", 1, 2), ("b", 2, 1), ("a", 2, 2)]


@pytest.fixture(autouse=True)
def ambiente(app):
    cache.clear()
    limiter.enabled = False
    yield
    limiter.enabled = True
    cache.clear()


@pytest.fixture
def album_duplo(test_db):
    sp = MagicMock()
    sp.artist.return_value = {"id": "art1", "name": "Banda", "images": [], "genres": ["rock"]}
    sp.album.return_value = {
        "id": "duplo", "name": "Duplo", "artists": [{"id": "art1", "name": "Banda"}], "images": [],
        "release_date": "1979-11-30", "total_tracks": 4,
        "tracks": {"next": None, "items": [
            {"id": id_, "name": f"Faixa {id_}", "disc_number": disco, "track_number": numero, "duration_ms": 1000}
            for id_, disco, numero in FAIXAS
        ]},
    }
    SpotifySyncService.sync_album("duplo", sp)
    test_db.session.commit()


def _avaliar(auth_client, album, ids):
    numeros = {id_: numero for id_, _, numero in FAIXAS}
    resposta = auth_client.post("/api/reviews", json={
        "album": album,
        "tracks": [{"id": id_, "name": f"Faixa {id_}", "track_number": numeros[id_], "userScore": 8} for id_ in ids],
    })
    assert resposta.status_code == 201, resposta.get_json()
    return resposta.get_json()["data"]


def _discos(faixas):
    return [(faixa["disc_number"], faixa["track_number"]) for faixa in faixas]


def test_album_lista_as_faixas_disco_a_disco(auth_client, album_duplo, user_mock, test_db):
    user_mock.token_expires_at = 4102444800  # 01/01/2100: a rota não tenta renovar
    test_db.session.commit()

    resposta = auth_client.get("/api/albums/duplo")

    assert resposta.status_code == 200, resposta.get_json()
    faixas = resposta.get_json()["data"]["tracks"]
    assert [faixa["id"] for faixa in faixas] == ["z", "y", "b", "a"]
    assert _discos(faixas) == [(1, 1), (1, 2), (2, 1), (2, 2)]


def test_review_grava_o_disco_mesmo_que_o_front_nao_mande(auth_client, album_duplo):
    # Ordem intercalada e sem disco: como um rascunho anterior à coluna
    review = _avaliar(auth_client, {"id": "duplo", "name": "Duplo", "artist": "Banda"}, ["b", "z", "a", "y"])

    lida = auth_client.get(f"/api/reviews/{review['id']}").get_json()["data"]
    for faixas in (review["tracks"], lida["tracks"]):
        assert [faixa["track_name"] for faixa in faixas] == ["Faixa z", "Faixa y", "Faixa b", "Faixa a"]
        assert _discos(faixas) == [(1, 1), (1, 2), (2, 1), (2, 2)]


def test_review_de_album_customizado_fica_no_disco_1(auth_client):
    review = _avaliar(auth_client, {"name": "Demo", "artist": "Banda"}, ["z", "y"])

    assert _discos(review["tracks"]) == [(1, 1), (1, 2)]


def test_wrapped_desempata_pelo_disco(auth_client, album_duplo, test_db):
    review = _avaliar(auth_client, {"id": "duplo", "name": "Duplo", "artist": "Banda"}, ["b", "z", "a", "y"])

    assert _best_track_ids([test_db.session.get(AlbumReview, review["id"])]) == ["z"]


def test_faixa_sem_disco_vai_para_o_fim(auth_client, user_mock, test_db):
    review = AlbumReview(user_id=user_mock.id, spotify_album_id="alb", album_name="Disco", artist_name="Banda")
    review.tracks = [
        TrackReview(spotify_track_id=id_, track_name=id_, disc_number=disco, track_number=numero, score=8)
        for id_, disco, numero in [("a", None, 1), ("c", 2, 1), ("b", 1, 1)]
    ]
    test_db.session.add(review)
    test_db.session.commit()

    faixas = auth_client.get(f"/api/reviews/{review.id}").get_json()["data"]["tracks"]

    assert [faixa["track_name"] for faixa in faixas] == ["b", "c", "a"]
