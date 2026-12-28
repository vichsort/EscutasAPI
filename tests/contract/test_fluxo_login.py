"""Login e renovação do token do Spotify, que vence a cada hora."""
from unittest.mock import MagicMock

import pytest
from spotipy.exceptions import SpotifyException

from app.services.spotify_service import SpotifyService
from tests.contract.contrato import assert_contrato, dados_da

# Guardado na importação, antes de o fixture mock_spotify trocar o método
GET_CLIENT_REAL = SpotifyService.__dict__["get_client"]


def test_url_de_login(api, monkeypatch):
    # auth_store.js lê response.data.url; é a única resposta fora do envelope padrão
    oauth = MagicMock()
    oauth.get_authorize_url.return_value = "https://accounts.spotify.com/authorize?x=1"
    monkeypatch.setattr(SpotifyService, "get_oauth_object", lambda redirect_uri=None: oauth)

    resposta = api.get("/api/auth/spotify-url", query_string={"redirect_uri": "http://127.0.0.1:5173/auth/callback"})

    assert resposta.status_code == 200
    assert resposta.get_json()["url"].startswith("https://accounts.spotify.com/")


def test_url_de_login_leva_o_state_do_front(api, monkeypatch):
    # auth_store.js confere na volta se o state é o que ele gerou
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "x")
    monkeypatch.setenv("SPOTIFY_CLIENT_SECRET", "x")

    resposta = api.get("/api/auth/spotify-url", query_string={"redirect_uri": "https://x/auth/callback", "state": "abc-123"})

    assert "state=abc-123" in resposta.get_json()["url"]


def test_callback(client, test_db, monkeypatch):
    oauth = MagicMock()
    oauth.get_access_token.return_value = {
        "access_token": "a", "refresh_token": "r", "expires_at": 4102444800,
    }
    sp = MagicMock()
    sp.current_user.return_value = {
        "id": "novo", "display_name": "Nova Pessoa", "images": [{"url": "https://img/novo.jpg"}],
    }
    monkeypatch.setattr(SpotifyService, "get_oauth_object", lambda redirect_uri=None: oauth)
    monkeypatch.setattr("app.services.auth_service.EscutasSpotify", lambda **kwargs: sp)

    dados = dados_da(client.get("/api/auth/callback", query_string={"code": "123", "redirect_uri": "http://x"}))

    # auth_store.js (handleCallback)
    assert_contrato(dados, {
        "access_token": str,
        "user": {"id": str, "display_name": str, "avatar_url": str},
    })
    me = client.get("/api/me", headers={"Authorization": f"Bearer {dados['access_token']}"})
    assert dados_da(me)["id"] == dados["user"]["id"]


class ClienteComTokenVencido:
    def __getattr__(self, nome):
        def falhar(*args, **kwargs):
            raise SpotifyException(401, -1, "The access token expired")
        return falhar


@pytest.fixture
def token_vencido(api, user_mock, test_db, spotify, monkeypatch):
    """O usuário está com a aba aberta há mais de uma hora; só o token novo funciona no Spotify."""
    user_mock.token_expires_at = 1
    test_db.session.commit()

    oauth = MagicMock()
    oauth.refresh_access_token.return_value = {
        "access_token": "novo", "refresh_token": "r2", "expires_at": 4102444800,
    }

    def criar_cliente(auth=None, client_credentials_manager=None, **kwargs):
        return spotify if client_credentials_manager or auth == "novo" else ClienteComTokenVencido()

    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "x")
    monkeypatch.setenv("SPOTIFY_CLIENT_SECRET", "x")
    monkeypatch.setattr(SpotifyService, "get_client", GET_CLIENT_REAL)
    monkeypatch.setattr(SpotifyService, "get_oauth_object", lambda redirect_uri=None: oauth)
    monkeypatch.setattr("app.services.spotify_service.EscutasSpotify", criar_cliente)
    getattr(SpotifyService, "_client_cache", {}).clear()
    yield
    getattr(SpotifyService, "_client_cache", {}).clear()


@pytest.mark.parametrize("rota", [
    "/api/me/now-playing",
    "/api/me/suggestions",
    "/api/albums/alb1",
    "/api/albums/search?q=disco",
    "/api/artists/search?q=banda",
    "/api/artists/art1/discography",
])
def test_token_vencido_e_renovado(api, token_vencido, rota):
    resposta = api.get(rota)

    assert resposta.status_code == 200, resposta.get_json()


def test_review_com_token_vencido_guarda_os_generos(token_vencido, criar_review):
    assert criar_review()["artist_genres"] == ["rock"]


def test_wrapped_com_token_vencido_cria_a_playlist(api, token_vencido, criar_review):
    criar_review(listened_date="15/04/2026")

    dados = dados_da(api.post("/api/wrapped/generate-monthly", json={"month": 4, "year": 2026}))

    assert dados["playlist_url"].endswith("/playlist/playlist1")
