"""Itens 15 e 16: reviews privadas na busca e no explorar, e renovação que falha no POST de review."""
from unittest.mock import MagicMock

import pytest
from flask_jwt_extended import create_access_token
from spotipy.exceptions import SpotifyException

from app.constants import HALL_OF_FAME_MIN_REVIEWS
from app.extensions import cache, limiter
from app.models import User
from app.services import SpotifyService


@pytest.fixture(autouse=True)
def ambiente(app):
    cache.clear()
    limiter.enabled = False
    yield
    limiter.enabled = True
    cache.clear()


@pytest.fixture
def spotify(mock_spotify):
    sp = mock_spotify.return_value
    sp.search.return_value = {}
    sp.artist.return_value = {"genres": ["rock"]}
    return sp


@pytest.fixture
def api(auth_client, user_mock, test_db, spotify):
    user_mock.token_expires_at = 4102444800  # 01/01/2100: não tenta renovar
    test_db.session.commit()
    return auth_client


def _headers_de_outro(test_db, spotify_id="outro"):
    user = User(spotify_id=spotify_id, display_name=spotify_id, access_token="a",
                refresh_token="r", token_expires_at=4102444800)
    test_db.session.add(user)
    test_db.session.commit()
    return {"Authorization": f"Bearer {create_access_token(identity=str(user.id))}"}


def _criar(api, headers=None, **extra):
    payload = {
        "album": {"id": "alb1", "name": "Disco", "artist": "Banda", "artist_id": "art1"},
        "tracks": [{"id": "t1", "name": "Faixa 1", "track_number": 1, "userScore": 8.0}],
        **extra,
    }
    resposta = api.post("/api/reviews", json=payload, headers=headers)
    assert resposta.status_code == 201, resposta.get_json()
    return resposta.get_json()["data"]


def _ler(api, rota, **kwargs):
    resposta = api.get(rota, **kwargs)
    assert resposta.status_code == 200, resposta.get_json()
    return resposta.get_json()["data"]


def test_busca_mostra_a_propria_review_privada_sem_vazar_para_outro(api, test_db):
    privada = _criar(api, is_private=True)
    outro = _headers_de_outro(test_db)

    do_dono = _ler(api, "/api/search?q=disco")
    do_outro = _ler(api, "/api/search?q=disco", headers=outro)

    assert [r["id"] for r in do_dono] == [privada["id"]]
    assert do_outro == []


@pytest.mark.parametrize("esconder", [
    lambda api, id_: api.put(f"/api/reviews/{id_}", json={"is_private": True}),
    lambda api, id_: api.delete(f"/api/reviews/{id_}"),
], ids=["vira_privada", "apagada"])
def test_review_escondida_some_do_explorar_na_hora(api, test_db, esconder):
    review = _criar(api)
    # Completa o mínimo do hall da fama com reviews de outras pessoas
    for i in range(HALL_OF_FAME_MIN_REVIEWS - 1):
        _criar(api, headers=_headers_de_outro(test_db, f"outro{i}"))

    def explorar():
        return {
            "feed": [r["id"] for r in _ler(api, "/api/explore/feed")],
            "trending": [a["review_count"] for a in _ler(api, "/api/explore/trending")],
            "hall": [a["review_count"] for a in _ler(api, "/api/explore/hall-of-fame")],
            "top": [u["display_name"] for u in _ler(api, "/api/explore/top-reviewers")],
        }

    antes = explorar()  # enche o cache
    assert review["id"] in antes["feed"]
    assert antes["hall"] == [HALL_OF_FAME_MIN_REVIEWS]
    assert "Tracie Tester" in antes["top"]

    assert esconder(api, review["id"]).status_code == 200
    depois = explorar()

    assert review["id"] not in depois["feed"]
    assert depois["trending"] == [HALL_OF_FAME_MIN_REVIEWS - 1]
    assert depois["hall"] == []
    assert "Tracie Tester" not in depois["top"]


@pytest.mark.parametrize("falha", [
    {"side_effect": Exception("invalid_grant")},
    {"return_value": None},
], ids=["excecao", "resposta_vazia"])
def test_review_salva_mesmo_se_a_renovacao_falhar(api, user_mock, test_db, spotify, monkeypatch, falha):
    user_mock.token_expires_at = 1
    test_db.session.commit()
    oauth = MagicMock()
    oauth.refresh_access_token = MagicMock(**falha)
    monkeypatch.setattr(SpotifyService, "get_oauth_object", lambda redirect_uri=None: oauth)
    spotify.artist.side_effect = SpotifyException(401, -1, "The access token expired")

    assert _criar(api)["artist_genres"] == []
    oauth.refresh_access_token.assert_called_once()

    # A lista vazia da falha não ficou no cache
    user_mock.token_expires_at = 4102444800
    test_db.session.commit()
    spotify.artist.side_effect = None
    assert _criar(api)["artist_genres"] == ["rock"]
