"""Escolher e mudar o dia de uma review, como a tela do calendário faz."""
from datetime import timedelta

import pytest

from app.extensions import cache, limiter
from app.models import User
from app.utils.date_util import now_brasilia

ABRIL = {"month": 4, "year": 2026}


@pytest.fixture
def api(auth_client, user_mock, test_db):
    cache.clear()
    limiter.enabled = False
    user_mock.token_expires_at = 4102444800  # 01/01/2100: a rota não tenta renovar
    test_db.session.commit()
    yield auth_client
    limiter.enabled = True
    cache.clear()


@pytest.fixture
def publicar(api):
    def _publicar(dia=None, nome="Disco"):
        resposta = api.post("/api/reviews", json={
            "album": {"name": nome, "artist": "Banda"},
            "tracks": [{"name": "Faixa", "track_number": 1, "userScore": 8}],
            **({"listened_date": dia} if dia else {}),
        })
        assert resposta.status_code == 201, resposta.get_json()
        return resposta.get_json()["data"]
    return _publicar


def _mudar(api, review, dia):
    return api.put(f"/api/reviews/{review['id']}", json={"listened_date": dia})


def _calendario(api, **mes):
    dados = api.get("/api/users/me/calendar", query_string=mes or ABRIL).get_json()["data"]
    return {dia: [review["album_name"] for review in reviews] for dia, reviews in dados.items()}


def _dia(dias_atras):
    return (now_brasilia() - timedelta(days=dias_atras)).strftime("%d/%m/%Y")


def _sequencias(test_db, user_mock):
    test_db.session.expire_all()
    user = test_db.session.get(User, user_mock.id)
    return user.current_streak, user.longest_streak


def test_review_muda_de_dia_no_calendario(api, publicar):
    review = publicar("15/04/2026")
    assert _calendario(api) == {"15": ["Disco"]}  # enche o cache

    assert _mudar(api, review, "17/04/2026").status_code == 200

    assert _calendario(api) == {"17": ["Disco"]}


def test_mudar_para_o_mesmo_dia_mantem_o_horario(api, publicar):
    review = publicar("2026-04-15T21:30:00-03:00")

    dados = _mudar(api, review, "15/04/2026").get_json()["data"]

    assert dados["created_at"] == review["created_at"]


def test_editar_outro_campo_nao_muda_a_data(api, publicar):
    review = publicar("15/04/2026")

    dados = api.put(f"/api/reviews/{review['id']}", json={"review_text": "oi"}).get_json()["data"]

    assert dados["created_at"] == review["created_at"]


def test_reviews_do_mesmo_dia_ficam_na_ordem_em_que_entraram(api, publicar):
    nomes = ["Um", "Dois", "Tres"]
    for nome in nomes:
        publicar("15/04/2026", nome)
    movida = publicar("10/04/2026", "Movida")
    _mudar(api, movida, "15/04/2026")

    assert _calendario(api) == {"15": [*nomes, "Movida"]}


@pytest.mark.parametrize("data", [_dia(-1), None, "", "ontem", "2026-04-15", 5])
def test_data_futura_ou_invalida_e_recusada(api, publicar, data):
    review = publicar("15/04/2026")

    assert _mudar(api, review, data).status_code == 400
    assert _calendario(api) == {"15": ["Disco"]}


def test_nao_publica_em_dia_futuro(api):
    resposta = api.post("/api/reviews", json={
        "album": {"name": "Disco", "artist": "Banda"},
        "tracks": [{"name": "Faixa", "track_number": 1, "userScore": 8}],
        "listened_date": _dia(-1),
    })

    assert resposta.status_code == 400


def test_so_o_dono_muda_a_data(api, publicar, test_db):
    from flask_jwt_extended import create_access_token
    review = publicar("15/04/2026")
    outro = User(spotify_id="outro", display_name="Outro", access_token="t", refresh_token="r")
    test_db.session.add(outro)
    test_db.session.commit()

    resposta = api.put(f"/api/reviews/{review['id']}", json={"listened_date": "17/04/2026"},
                       headers={"Authorization": f"Bearer {create_access_token(identity=str(outro.id))}"})

    assert resposta.status_code == 404
    assert _calendario(api) == {"15": ["Disco"]}


def test_mudar_a_data_refaz_a_sequencia(api, publicar, test_db, user_mock):
    publicar(_dia(0), "Hoje")
    review = publicar(_dia(5), "Antiga")
    assert _sequencias(test_db, user_mock) == (1, 1)

    _mudar(api, review, _dia(1))
    assert _sequencias(test_db, user_mock) == (2, 2)

    # O recorde não diminui
    _mudar(api, review, _dia(5))
    assert _sequencias(test_db, user_mock) == (1, 2)


def test_dias_antigos_preenchidos_contam_no_recorde(publicar, test_db, user_mock):
    for dia in ("15/04/2026", "17/04/2026", "16/04/2026"):
        publicar(dia)

    assert _sequencias(test_db, user_mock) == (0, 3)
