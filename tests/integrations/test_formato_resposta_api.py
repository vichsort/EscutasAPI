"""Frente B: datas em ISO com fuso, ids do artista, filtros da biblioteca e edição de notas."""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import uuid

import pytest
from flask import jsonify
from flask_jwt_extended import create_access_token
from spotipy.exceptions import SpotifyException

from app.exceptions import SpotifyRateLimitError
from app.extensions import cache, limiter
from app.models import AlbumReview, Artist, TrackReview, User, UserPlatinum

ARTISTA = {"id": "art1", "name": "Banda", "images": [], "genres": ["rock"]}


@pytest.fixture(autouse=True)
def ambiente(app):
    cache.clear()
    limiter.enabled = False
    yield
    limiter.enabled = True
    cache.clear()


@pytest.fixture
def spotify(mock_spotify):
    mock_spotify.return_value.artist.return_value = ARTISTA
    return mock_spotify.return_value


@pytest.fixture
def api(auth_client, user_mock, test_db, spotify):
    user_mock.token_expires_at = 4102444800
    test_db.session.commit()
    return auth_client


@pytest.fixture
def outro(test_db):
    user = User(spotify_id="outro", display_name="Outro")
    test_db.session.add(user)
    test_db.session.commit()
    return {"Authorization": f"Bearer {create_access_token(identity=str(user.id))}"}


def _criar(api, album=None, **extra):
    payload = {
        "album": {"id": "alb1", "name": "Disco", "artist": "Banda", "artist_id": "art1", **(album or {})},
        "tracks": [
            {"id": "t1", "name": "Faixa 1", "track_number": 1, "userScore": 8},
            {"id": "t2", "name": "Faixa 2", "track_number": 2, "is_ignored": True},
        ],
        "review_text": "antes",
        **extra,
    }
    resposta = api.post("/api/reviews", json=payload)
    assert resposta.status_code == 201, resposta.get_json()
    return resposta.get_json()["data"]


def _tem_fuso(valor):
    return datetime.fromisoformat(valor).utcoffset() == timedelta(0) and valor.endswith("+00:00")


# --- Datas ---

def test_jsonify_serializa_data_em_iso_com_fuso(app):
    brasilia = timezone(timedelta(hours=-3))
    with app.test_request_context():
        dados = jsonify(
            sem_fuso=datetime(2026, 12, 23, 2, 30),
            brasilia=datetime(2026, 12, 22, 23, 30, tzinfo=brasilia),
        ).get_json()

    assert dados == dict.fromkeys(("sem_fuso", "brasilia"), "2026-12-23T02:30:00+00:00")


def test_datas_fora_do_contrato_tambem_tem_fuso(api, user_mock, test_db):
    test_db.session.add(Artist(spotify_artist_id="art1", name="Banda"))
    test_db.session.flush()
    test_db.session.add(UserPlatinum(user_id=user_mock.id, spotify_artist_id="art1", artist_name="Banda"))
    test_db.session.commit()

    platina = api.get("/api/users/me/platinums").get_json()["data"][0]
    custom = api.post("/api/albums/custom", json={"name": "Demo", "artist_name": "Eu"}).get_json()["data"]

    assert _tem_fuso(platina["achieved_at"])
    assert _tem_fuso(custom["created_at"])


# --- Artista da review ---

def test_review_reaproveita_o_artista_sincronizado(api, spotify):
    primeira = _criar(api)
    segunda = _criar(api)

    assert spotify.artist.call_count == 1
    for review in (primeira, segunda):
        assert review["spotify_artist_id"] == "art1"
        assert review["artist_genres"] == ["rock"]


@pytest.mark.parametrize("falha", [
    SpotifyException(404, -1, "not found"),
    SpotifyRateLimitError(retry_after=30),
    ConnectionError("fora do ar"),
], ids=["inexistente", "429", "fora_do_ar"])
def test_falha_no_spotify_nao_impede_a_review(api, spotify, falha):
    spotify.artist.side_effect = falha

    review = _criar(api)

    assert review["spotify_artist_id"] is None
    assert review["artist_genres"] == []
    assert spotify.artist.call_count == 1  # sem segunda tentativa: o usuário está esperando


def test_artista_ja_gravado_vira_link_mesmo_com_o_spotify_fora(api, spotify, test_db):
    # A busca grava o artista sem marcar last_synced_at, às vezes sem gêneros
    test_db.session.add(Artist(spotify_artist_id="art1", name="Banda", genres=[]))
    test_db.session.commit()
    spotify.artist.side_effect = ConnectionError("fora do ar")

    assert _criar(api)["spotify_artist_id"] == "art1"


@pytest.mark.parametrize("album_id", ["custom:123e4567-e89b-12d3-a456-426614174000", None])
def test_album_custom_nao_sincroniza_o_artista(api, spotify, album_id):
    review = _criar(api, album={"id": album_id})

    assert review["spotify_artist_id"] is None
    spotify.artist.assert_not_called()
