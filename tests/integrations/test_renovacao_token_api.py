"""Só a recusa do Spotify encerra a sessão (401); falha temporária na renovação é 503."""
import json
import logging

import pytest
import requests

from app.extensions import cache, limiter
from app.services import SpotifyService


@pytest.fixture
def renovar(auth_client, user_mock, test_db, monkeypatch):
    """Token vencido; define o que a rede devolve à renovação (o spotipy roda de verdade)."""
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "id")
    monkeypatch.setenv("SPOTIFY_CLIENT_SECRET", "SEGREDOcliente")
    monkeypatch.setenv("SPOTIFY_REDIRECT_URI", "http://localhost/callback")
    user_mock.refresh_token = "SEGREDOrefresh"
    user_mock.token_expires_at = 1
    test_db.session.commit()
    cache.clear()
    limiter.enabled = False
    chamadas = []

    def _definir(resultado):
        def _post(self, url, **kwargs):
            chamadas.append(kwargs)
            if isinstance(resultado, Exception):
                raise resultado
            status, corpo = resultado
            resposta = requests.Response()
            resposta.status_code = status
            resposta.url = url
            resposta._content = (corpo if isinstance(corpo, str) else json.dumps(corpo)).encode()
            return resposta
        monkeypatch.setattr(requests.Session, "post", _post)
        return chamadas

    yield _definir
    limiter.enabled = True
    cache.clear()


TEMPORARIAS = {
    "rede": requests.ConnectionError("sem rede"),
    "timeout": requests.ReadTimeout("demorou"),
    "500": (500, {"error": "server_error"}),
    "503_html": (503, "<html>fora do ar</html>"),
    "429": (429, {"error": "rate_limited"}),
    "200_sem_json": (200, "<html></html>"),
}


@pytest.mark.parametrize("falha", TEMPORARIAS.values(), ids=TEMPORARIAS.keys())
def test_falha_temporaria_da_503(auth_client, renovar, falha, caplog):
    caplog.set_level(logging.INFO)
    renovar(falha)

    resposta = auth_client.get("/api/me/now-playing")

    assert resposta.status_code == 503, resposta.get_json()
    assert resposta.get_json() == {
        "status": "error",
        "message": "Não foi possível falar com o Spotify agora. Tente novamente em instantes.",
    }
    assert "exceção ao renovar token" in caplog.text
    assert "SEGREDO" not in caplog.text


@pytest.mark.parametrize("descricao", ["Refresh token revoked", "Invalid refresh token"])
def test_refresh_token_recusado_da_401(auth_client, renovar, descricao, caplog):
    renovar((400, {"error": "invalid_grant", "error_description": descricao}))

    assert auth_client.get("/api/me/now-playing").status_code == 401
    assert "SEGREDO" not in caplog.text


def test_sem_refresh_token_da_401(auth_client, renovar, user_mock, test_db):
    chamadas = renovar(requests.ConnectionError())
    user_mock.refresh_token = None
    test_db.session.commit()

    assert auth_client.get("/api/me/now-playing").status_code == 401
    assert chamadas == []


@pytest.mark.parametrize("falha", [
    requests.ConnectionError("sem rede"),
    (503, {"error": "server_error"}),
    (400, {"error": "invalid_grant"}),
], ids=["rede", "503", "recusado"])
def test_falha_na_renovacao_nao_bloqueia_a_review(auth_client, renovar, falha, mock_spotify):
    mock_spotify.return_value.artist.return_value = {"genres": []}
    chamadas = renovar(falha)

    resposta = auth_client.post("/api/reviews", json={
        "album": {"name": "Disco", "artist": "Banda"},
        "tracks": [{"name": "Faixa", "track_number": 1, "userScore": 8}],
    })

    assert resposta.status_code == 201, resposta.get_json()
    assert len(chamadas) == 1


def test_renovacao_tem_tempo_limite(renovar):
    # O padrão do spotipy é esperar para sempre: o timeout nunca viraria 503
    assert SpotifyService.get_oauth_object("http://localhost/callback").requests_timeout
