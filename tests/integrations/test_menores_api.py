"""P3 da API: token vencido na review, token no log, ordem das faixas e playlist incompleta."""
from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from flask_jwt_extended import create_access_token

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


@pytest.mark.parametrize("privada, status", [(False, 200), (True, 403)], ids=["publica", "privada"])
def test_token_ruim_le_a_review_como_anonimo(client, gravar, token_ruim, privada, status):
    review = gravar(is_private=privada)

    resposta = client.get(f"/api/reviews/{review.id}", headers=token_ruim)

    assert resposta.status_code == status, resposta.get_json()
