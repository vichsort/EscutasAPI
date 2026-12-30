"""Erro de quem chama responde 4xx, e não 500; textos têm tamanho máximo."""
import pytest

from app.constants import POST_CONTENT_MAX_LENGTH, REVIEW_TEXT_MAX_LENGTH
from app.extensions import limiter


@pytest.fixture(autouse=True)
def limites_zerados(app):
    limiter.reset()
    yield
    limiter.reset()


def _erro(resposta, status):
    assert resposta.status_code == status, resposta.get_json()
    corpo = resposta.get_json()
    assert corpo["status"] == "error" and corpo["message"]


def test_metodo_errado(client):
    _erro(client.post("/api/explore/feed"), 405)


def test_json_invalido_e_sem_content_type(auth_client):
    _erro(auth_client.patch("/api/me/settings", data="{x", content_type="application/json"), 400)
    _erro(auth_client.patch("/api/me/settings", data="x"), 415)


@pytest.mark.parametrize("rota", ["/api/interactions/vote", "/api/interactions/comment",
                                  "/api/me/monthly-title", "/api/me/monthly-title/generate"])
def test_lista_no_lugar_do_objeto(auth_client, rota):
    _erro(auth_client.post(rota, json=[1]), 400)


@pytest.mark.parametrize("rota", ["/api/me/monthly-title", "/api/me/monthly-title/generate"])
@pytest.mark.parametrize("mes", [{"month": "abc", "year": 2026}, {"month": 13, "year": 2026},
                                 {"month": 1, "year": 99999999999}, {"month": 1}])
def test_mes_invalido(auth_client, rota, mes):
    _erro(auth_client.post(rota, json={**mes, "title": "x"}), 400)


def test_corpo_grande_demais(auth_client, app):
    _erro(auth_client.post("/api/blog", json={"title": "Titulo", "content": "a" * app.config["MAX_CONTENT_LENGTH"]}), 413)


def test_texto_do_post_e_da_review_tem_limite(auth_client):
    _erro(auth_client.post("/api/blog", json={"title": "Titulo", "content": "a" * (POST_CONTENT_MAX_LENGTH + 1)}), 400)
    review = {
        "album": {"name": "Disco", "artist": "Banda"},
        "tracks": [{"name": "Faixa", "track_number": 1, "userScore": 8}],
    }
    _erro(auth_client.post("/api/reviews", json={**review, "review_text": "a" * (REVIEW_TEXT_MAX_LENGTH + 1)}), 400)
    assert auth_client.post(
        "/api/reviews", json={**review, "review_text": "a" * REVIEW_TEXT_MAX_LENGTH}
    ).status_code == 201


def test_criar_post_tem_limite_por_minuto(auth_client):
    status = [auth_client.post("/api/blog", json={"title": "Titulo", "content": "a"}).status_code for _ in range(11)]
    assert status == [201] * 10 + [429]
