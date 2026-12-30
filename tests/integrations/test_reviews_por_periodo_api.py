"""Filtro start_date/end_date das reviews, usado pela tierlist."""
from datetime import datetime

import pytest
from flask_jwt_extended import create_access_token

from app.extensions import cache
from app.models import AlbumReview, User


@pytest.fixture(autouse=True)
def sem_cache(app):
    cache.clear()


@pytest.fixture
def buscar(auth_client, user_mock, test_db):
    def nova(album, quando, privada=False):
        test_db.session.add(AlbumReview(
            user_id=user_mock.id, spotify_album_id=album, album_name=album, artist_name="Banda",
            created_at=quando, average_score=9.0, tier="A", is_private=privada))

    # Em UTC: o dia 1º de dezembro em Brasília vai das 03h às 03h
    nova("antes", datetime(2026, 12, 1, 2, 59))
    nova("inicio", datetime(2026, 12, 1, 3, 0))
    nova("privada", datetime(2026, 12, 3, 12), privada=True)
    nova("fim", datetime(2026, 12, 8, 2, 59))
    nova("depois", datetime(2026, 12, 8, 3, 0))
    test_db.session.commit()

    def _buscar(param="me", headers=None, **query):
        resposta = auth_client.get(f"/api/users/{param}/reviews", query_string=query, headers=headers)
        return resposta.status_code, {r["album_name"] for r in resposta.get_json().get("data") or []}
    return _buscar


def test_as_duas_pontas_entram_no_dia_de_brasilia(buscar):
    assert buscar(start_date="2026-12-01", end_date="2026-12-07") == (200, {"inicio", "privada", "fim"})


def test_uma_ponta_so_ou_nenhuma(buscar):
    assert buscar(start_date="2026-12-08") == (200, {"depois"})
    assert buscar(end_date="2026-11-30") == (200, {"antes"})
    assert len(buscar()[1]) == 5


def test_visitante_nao_ve_a_privada(buscar, user_mock, test_db):
    outro = User(spotify_id="outro", display_name="Outro")
    test_db.session.add(outro)
    test_db.session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(identity=str(outro.id))}"}

    assert buscar(user_mock.id, headers, start_date="2026-12-01", end_date="2026-12-07") == (200, {"inicio", "fim"})


@pytest.mark.parametrize("query", [
    {"start_date": "2026-12-07", "end_date": "2026-12-01"}, {"start_date": "01/12/2026"},
    {"end_date": "9999-12-31"}, {"start_date": "0001-01-01"},
])
def test_datas_invalidas(buscar, query):
    assert buscar(**query)[0] == 400
