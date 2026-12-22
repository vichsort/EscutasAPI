"""P3 da API: token vencido na review, token no log, ordem das faixas e playlist incompleta."""
from datetime import datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from flask_jwt_extended import create_access_token

from app.exceptions import AuthenticationError, SpotifyRateLimitError
from app.extensions import cache, limiter
from app.models import AlbumReview, BlogPost, TrackReview
from app.services import SpotifyService


@pytest.fixture(autouse=True)
def ambiente(app):
    cache.clear()
    limiter.enabled = False
    yield
    limiter.enabled = True
    cache.clear()


@pytest.fixture
def gravar(user_mock, test_db):
    """Grava uma review com as faixas (número, id do Spotify) na ordem dada, todas com a mesma nota."""

    def _gravar(faixas=((1, "t1"),), album_id="alb1", **campos):
        review = AlbumReview(user_id=user_mock.id, spotify_album_id=album_id,
                             album_name="Disco", artist_name="Banda", **campos)
        review.tracks = [
            TrackReview(spotify_track_id=id_, track_name=f"Faixa {id_}", track_number=numero, score=8)
            for numero, id_ in faixas
        ]
        review.update_stats()
        test_db.session.add(review)
        test_db.session.commit()
        return review

    return _gravar


@pytest.fixture(params=["vencido", "invalido"])
def token_ruim(request, user_mock):
    if request.param == "invalido":
        return {"Authorization": "Bearer nao-e-um-jwt"}
    token = create_access_token(identity=str(user_mock.id), expires_delta=timedelta(seconds=-60))
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("privada, status", [(False, 200), (True, 401)], ids=["publica", "privada"])
def test_token_ruim_so_bloqueia_review_privada(client, gravar, token_ruim, privada, status):
    review = gravar(is_private=privada)

    resposta = client.get(f"/api/reviews/{review.id}", headers=token_ruim)

    assert resposta.status_code == status, resposta.get_json()
    if status == 401:  # o front desloga no 401
        assert resposta.get_json()["message"] == "Token inválido ou expirado."


@pytest.mark.parametrize("quem, privada, status", [
    (None, False, 200), (None, True, 403),
    ("outro", False, 200), ("outro", True, 403),
    ("dono", False, 200), ("dono", True, 200),
])
def test_leitura_da_review_sem_token_ou_com_token_valido(client, gravar, user_mock, quem, privada, status):
    review = gravar(is_private=privada)
    headers = {}
    if quem:
        identidade = user_mock.id if quem == "dono" else uuid4()
        headers = {"Authorization": f"Bearer {create_access_token(identity=str(identidade))}"}

    resposta = client.get(f"/api/reviews/{review.id}", headers=headers)

    assert resposta.status_code == status, resposta.get_json()


def test_renovacao_vazia_nao_loga_pedaco_do_refresh_token(user_mock, test_db, monkeypatch, caplog):
    user_mock.refresh_token = "SEGREDOrefresh123"
    user_mock.token_expires_at = 1
    test_db.session.commit()
    oauth = MagicMock()
    oauth.refresh_access_token.return_value = None
    monkeypatch.setattr(SpotifyService, "get_oauth_object", lambda redirect_uri=None: oauth)

    with pytest.raises(AuthenticationError):
        SpotifyService.maybe_refresh_token(user_mock)

    assert "refresh retornou None" in caplog.text
    assert "SEGREDO" not in caplog.text


def test_erro_do_banco_no_login_nao_loga_os_tokens(client, test_db, monkeypatch, capsys):
    oauth = MagicMock()
    oauth.get_access_token.return_value = {
        "access_token": "SEGREDOacesso", "refresh_token": "SEGREDOrefresh", "expires_at": 4102444800,
    }
    monkeypatch.setattr(SpotifyService, "get_oauth_object", lambda redirect_uri=None: oauth)
    spotify = MagicMock()
    # Nome maior que a coluna: o banco recusa o INSERT que leva os tokens
    spotify.current_user.return_value = {"id": "novo", "display_name": "x" * 200}
    monkeypatch.setattr("app.services.auth_service.EscutasSpotify", lambda **kwargs: spotify)

    resposta = client.get("/api/auth/callback?code=abc")

    saida = capsys.readouterr().out
    assert resposta.status_code == 401
    assert "Erro Auth" in saida
    assert "SEGREDO" not in saida


def test_editar_notas_nao_muda_a_ordem_das_faixas(auth_client, gravar):
    # Gravadas fora de ordem; dois discos repetem o número 1
    review_id = gravar([(2, "c"), (1, "b"), (3, "d"), (1, "a")]).id
    rota = f"/api/reviews/{review_id}"
    antes = auth_client.get(rota).get_json()["data"]["tracks"]

    resposta = auth_client.put(rota, json={"tracks": [{"id": antes[0]["id"], "userScore": 5}]})

    esperado = ["Faixa a", "Faixa b", "Faixa c", "Faixa d"]
    assert [t["track_name"] for t in antes] == esperado
    assert [t["track_name"] for t in resposta.get_json()["data"]["tracks"]] == esperado
    assert [t["track_name"] for t in auth_client.get(rota).get_json()["data"]["tracks"]] == esperado


@pytest.mark.parametrize("albuns, falhas", [
    (1, [RuntimeError("Spotify fora")]),
    (101, [None, RuntimeError("caiu no segundo lote")]),
    (1, [SpotifyRateLimitError(quota_exceeded=False, retry_after=60)]),
], ids=["primeiro_lote", "meio_dos_lotes", "rate_limit"])
def test_wrapped_nao_linka_playlist_incompleta(
    auth_client, user_mock, test_db, gravar, mock_spotify, caplog, albuns, falhas
):
    user_mock.token_expires_at = 4102444800  # 01/01/2100: a rota não tenta renovar
    for i in range(albuns):
        gravar([(1, f"t{i}")], album_id=f"alb{i}", created_at=datetime(2026, 4, 10, 12))
    sp = mock_spotify.return_value
    sp.album.return_value = {"name": "Disco", "artists": [{"name": "Banda"}], "images": []}
    sp.current_user_playlist_create.return_value = {"id": "playlist1"}
    sp.playlist_add_items.side_effect = falhas

    resposta = auth_client.post("/api/wrapped/generate-monthly", json={"month": 4, "year": 2026})

    assert resposta.status_code == 200, resposta.get_json()
    dados = resposta.get_json()["data"]
    post = test_db.session.get(BlogPost, dados["post_id"])
    assert dados["playlist_url"] is None
    assert "playlist1" not in post.content and "playlist" not in (post.content + post.summary).lower()
    assert "erro ao adicionar faixas na playlist=playlist1" in caplog.text
