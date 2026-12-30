"""GET /api/explore/*: um item por álbum, a mesma média da página dele e nada de review privada."""
from datetime import datetime, timedelta, timezone

import pytest
from flask_jwt_extended import create_access_token

from app.constants import HALL_OF_FAME_MIN_REVIEWS, TRENDING_DAYS_LIMIT, calculate_tier
from app.extensions import cache, limiter
from app.models import Album, AlbumReview, CustomAlbum, User

EM_ALTA = "/api/explore/trending"
HALL = "/api/explore/hall-of-fame"
BOLHA = "/api/explore/bubble"
FEED = "/api/explore/feed"
TOP = "/api/explore/top-reviewers"


@pytest.fixture(autouse=True)
def ambiente(app):
    cache.clear()
    limiter.enabled = False
    yield
    limiter.enabled = True
    cache.clear()


@pytest.fixture
def pessoas(test_db):
    assert HALL_OF_FAME_MIN_REVIEWS <= 3, "faltaria gente para o álbum entrar no hall"
    usuarios = [User(spotify_id=f"p{i}", display_name=f"Pessoa {i}") for i in range(3)]
    test_db.session.add_all(usuarios)
    test_db.session.commit()
    return usuarios


@pytest.fixture
def avaliar(test_db):
    def _avaliar(user, nota=9.5, album_id="alb1", dias_atras=0, **campos):
        review = AlbumReview(**{
            "user_id": user.id, "spotify_album_id": album_id, "album_name": "Disco", "artist_name": "Banda",
            "cover_url": "https://img/capa.jpg", "average_score": nota, "tier": calculate_tier(nota),
            "is_private": False, "created_at": datetime.now(timezone.utc) - timedelta(days=dias_atras), **campos,
        })
        test_db.session.add(review)
        test_db.session.commit()
        return str(review.id)
    return _avaliar


@pytest.fixture
def api(auth_client, user_mock, test_db):
    user_mock.token_expires_at = 4102444800  # 01/01/2100: não tenta renovar
    test_db.session.commit()
    return auth_client


def _como(user):
    return {"Authorization": f"Bearer {create_access_token(identity=str(user.id))}"}


def _ler(client, rota, headers=None):
    resposta = client.get(rota, headers=headers)
    assert resposta.status_code == 200, resposta.get_json()
    return resposta.get_json()["data"]


def _pagina_do_album(client, album_id="alb1"):
    return client.get(f"/api/albums/{album_id}/reviews").get_json()["meta"]


def _nome_artista_capa(album):
    return album["name"], album["artist"], album["cover_url"]


# Um álbum, um item

@pytest.mark.parametrize("mudou", [
    {"album_name": "Disco (Deluxe)"},
    {"artist_name": "Banda, Convidado"},
    {"cover_url": "https://img/capa-nova.jpg"},
    {"cover_url": None},
], ids=["nome", "artista", "capa", "sem_capa"])
def test_album_com_dados_diferentes_entre_reviews_sai_uma_vez(client, user_mock, pessoas, avaliar, mudou):
    for i, pessoa in enumerate(pessoas):
        avaliar(pessoa, **(mudou if i == 0 else {}))

    em_alta, hall = _ler(client, EM_ALTA), _ler(client, HALL)
    bolha = _ler(client, BOLHA, _como(user_mock))

    assert [(a["spotify_album_id"], a["review_count"]) for a in em_alta] == [("alb1", 3)]
    assert [(a["spotify_album_id"], a["review_count"]) for a in hall] == [("alb1", 3)]
    assert [(a["id"], a["reason"]) for a in bolha] == [("alb1", "Aclamado por 3 pessoas na comunidade")]


def test_dados_do_album_sao_os_da_pagina_dele(client, test_db, user_mock, pessoas, avaliar):
    custom = CustomAlbum(user_id=user_mock.id, name="Demo", artist_name="Garagem", cover_url="https://img/demo.jpg")
    test_db.session.add_all([custom, Album(spotify_album_id="alb1", name="Do Catálogo", artist_name="Banda",
                                           cover_url="https://img/catalogo.jpg")])
    test_db.session.commit()
    # Um no catálogo, um customizado, um só com reviews e um customizado que perdeu o cadastro
    ids = ["alb1", custom.spotify_album_id, "alb2", "custom:7a0c9f8e-0000-4000-8000-000000000000"]
    for album_id in ids:
        for i, pessoa in enumerate(pessoas):
            avaliar(pessoa, album_id=album_id, dias_atras=i, album_name=f"Digitado {i}")

    esperado = {id_: _nome_artista_capa(_pagina_do_album(client, id_)["album"]) for id_ in ids}

    assert {a["spotify_album_id"]: _nome_artista_capa(a) for a in _ler(client, EM_ALTA)} == esperado
    assert {a["spotify_album_id"]: _nome_artista_capa(a) for a in _ler(client, HALL)} == esperado
    assert {a["id"]: _nome_artista_capa(a) for a in _ler(client, BOLHA, _como(user_mock))} == esperado


def test_dados_do_album_nao_vem_de_review_privada(client, user_mock, pessoas, avaliar):
    avaliar(user_mock, dias_atras=5, album_name="Segredo", is_private=True)
    for pessoa in pessoas:
        avaliar(pessoa)

    assert [a["name"] for a in _ler(client, EM_ALTA) + _ler(client, HALL)] == ["Disco", "Disco"]


# A mesma nota da página do álbum

@pytest.mark.parametrize("notas", [
    (9.5, 9.4, 9.5),  # 9,466...: com duas casas seria A; com uma, 9,5 e S
    (8.0, 7.9, 7.9),
    (8.3, 8.2, 8.3, 8.2),  # 8,25, no meio exato
    (0.0, 0.0, 0.0),
])
def test_media_e_a_da_pagina_do_album(client, pessoas, avaliar, notas):
    for i, nota in enumerate(notas):
        avaliar(pessoas[i % len(pessoas)], nota=nota)

    da_pagina = _pagina_do_album(client)["community"]["average_score"]

    assert da_pagina == round(da_pagina, 1)
    assert [a["average_score"] for a in _ler(client, EM_ALTA)] == [da_pagina]
    assert [a["average_score"] for a in _ler(client, HALL)] == [da_pagina]


def test_media_no_meio_exato_arredonda_para_cima(client, pessoas, avaliar):
    for pessoa, nota in zip(pessoas, (9.4, 9.5)):
        avaliar(pessoa, nota=nota)

    assert [a["average_score"] for a in _ler(client, EM_ALTA)] == [9.5]
    assert _pagina_do_album(client)["community"]["average_score"] == 9.5


def test_em_alta_conta_a_semana_mas_a_media_e_de_todas_as_reviews(client, pessoas, avaliar):
    avaliar(pessoas[0], nota=10.0)
    avaliar(pessoas[1], nota=5.0, dias_atras=TRENDING_DAYS_LIMIT + 1)

    [album] = _ler(client, EM_ALTA)

    assert (album["review_count"], album["average_score"]) == (1, 7.5)
    assert _pagina_do_album(client)["community"]["average_score"] == 7.5


def test_album_sem_review_na_semana_nao_esta_em_alta(client, pessoas, avaliar):
    avaliar(pessoas[0], dias_atras=TRENDING_DAYS_LIMIT + 1)

    assert _ler(client, EM_ALTA) == []


def _baixar_a_nota(client, review):
    faixa = {"id": review["tracks"][0]["id"], "userScore": 2.0}
    assert client.put(f"/api/reviews/{review['id']}", json={"tracks": [faixa]}).status_code == 200


@pytest.mark.parametrize("escrever", [
    _baixar_a_nota,
    lambda client, _: _publicar(client, nota=2.0),
], ids=["edicao", "review_nova"])
def test_nota_muda_no_explorar_junto_com_a_da_pagina(api, escrever):
    review = [_publicar(api, nota=10.0) for _ in range(3)][0]
    review = _ler(api, f"/api/reviews/{review['id']}")
    assert [a["average_score"] for a in _ler(api, EM_ALTA) + _ler(api, HALL)] == [10.0, 10.0]
    assert len(_ler(api, FEED)) == 3  # enche o cache

    escrever(api, review)

    da_pagina = _pagina_do_album(api)["community"]
    assert da_pagina["average_score"] < 10
    for rota in (EM_ALTA, HALL):
        [album] = _ler(api, rota)
        assert {campo: album[campo] for campo in da_pagina} == da_pagina
    assert 2.0 in [r["average_score"] for r in _ler(api, FEED)]


def test_review_que_vira_publica_aparece_na_hora(auth_client, user_mock, avaliar):
    minha = avaliar(user_mock, is_private=True)
    assert _ler(auth_client, FEED) == _ler(auth_client, EM_ALTA) == []

    auth_client.put(f"/api/reviews/{minha}", json={"is_private": False})

    assert [r["id"] for r in _ler(auth_client, FEED)] == [minha]
    assert len(_ler(auth_client, EM_ALTA)) == 1


def _publicar(client, nota):
    resposta = client.post("/api/reviews", json={
        "album": {"id": "alb1", "name": "Disco", "artist": "Banda"},
        "tracks": [{"id": "t1", "name": "Faixa 1", "track_number": 1, "userScore": nota}],
    })
    assert resposta.status_code == 201, resposta.get_json()
    return resposta.get_json()["data"]


# Privacidade

def test_review_privada_nao_entra_em_nenhuma_contagem_nem_media(client, user_mock, pessoas, avaliar):
    for pessoa in pessoas:
        avaliar(pessoa, nota=10.0)
        avaliar(pessoa, nota=0.0, is_private=True)
        avaliar(pessoa, nota=10.0, album_id="secreto", is_private=True)

    for rota in (EM_ALTA, HALL):
        assert [(a["spotify_album_id"], a["review_count"], a["average_score"]) for a in _ler(client, rota)] \
            == [("alb1", 3, 10.0)]
    assert [a["id"] for a in _ler(client, BOLHA, _como(user_mock))] == ["alb1"]
    assert {r["spotify_album_id"] for r in _ler(client, FEED)} == {"alb1"}
    assert [u["review_count"] for u in _ler(client, TOP)] == [1, 1, 1]


# Aclamados que faltam avaliar

def test_aclamados_nao_trazem_o_que_o_usuario_ja_avaliou(client, user_mock, pessoas, avaliar):
    avaliar(pessoas[0], album_id="avaliado")
    avaliar(pessoas[0], album_id="em_segredo")
    avaliar(pessoas[0], album_id="novo")
    avaliar(user_mock, nota=5.0, album_id="avaliado")
    avaliar(user_mock, nota=5.0, album_id="em_segredo", is_private=True)

    assert [a["id"] for a in _ler(client, BOLHA, _como(user_mock))] == ["novo"]


def test_aclamados_contam_pessoas_e_nao_reviews(client, user_mock, pessoas, avaliar):
    for _ in range(3):
        avaliar(pessoas[0], album_id="insistente")
    for pessoa in pessoas[:2]:
        avaliar(pessoa, album_id="querido")

    assert [(a["id"], a["reason"]) for a in _ler(client, BOLHA, _como(user_mock))] == [
        ("querido", "Aclamado por 2 pessoas na comunidade"),
        ("insistente", "Aclamado por 1 pessoa na comunidade"),
    ]


def test_aclamados_exigem_login(client, test_db):
    assert client.get(BOLHA).status_code == 401


@pytest.mark.parametrize("rota", [EM_ALTA, HALL, FEED, TOP])
def test_as_outras_abrem_sem_login_e_com_token_vencido(client, test_db, rota):
    assert _ler(client, rota) == []
    assert _ler(client, rota, {"Authorization": "Bearer invalido"}) == []
