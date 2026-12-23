"""
Parâmetros que a biblioteca manda (useLibrary.js e LibraryFilters.vue) precisam ter efeito.

`genre` fica de fora: existe no estado do useLibrary.js, mas nenhuma tela o preenche,
e filtros nulos são removidos antes da requisição.
"""
import re

import pytest

# O que o front manda sempre, antes de o usuário mexer em qualquer filtro
PADRAO = {"page": 1, "per_page": 20, "sort_by": "created_at", "sort_order": "desc"}

# Notas e datas em ordens diferentes, para nenhuma ordenação coincidir com outra
REVIEWS = [
    {"nome": "Alfa", "nota": 8.0, "listened_date": "01/04/2026"},  # tier A
    {"nome": "Beta", "nota": 10.0, "listened_date": "02/04/2026"},  # tier S
    {"nome": "Gama", "nota": 5.0, "listened_date": "03/04/2026", "is_private": True},  # tier C
    {"nome": "Delta", "nota": 6.5, "listened_date": "04/04/2026"},  # tier B
    {"nome": "Epsilon", "nota": 3.0, "listened_date": "05/04/2026"},  # tier D
    {"nome": "Zeta", "nota": 1.0, "listened_date": "31/03/2026"},  # tier E
]

ORDENACOES = {
    "created_at-desc": ["Epsilon", "Delta", "Gama", "Beta", "Alfa", "Zeta"],
    "created_at-asc": ["Zeta", "Alfa", "Beta", "Gama", "Delta", "Epsilon"],
    "average_score-desc": ["Beta", "Alfa", "Delta", "Gama", "Epsilon", "Zeta"],
    "average_score-asc": ["Zeta", "Epsilon", "Gama", "Delta", "Alfa", "Beta"],
}

TIERS = {"S": ["Beta"], "A": ["Alfa"], "B": ["Delta"], "C": ["Gama"], "D": ["Epsilon"], "E": ["Zeta"]}


@pytest.fixture
def listar(api, criar_review):
    for i, review in enumerate(REVIEWS):
        criar_review(album_id=f"alb{i}", **review)

    def _listar(**filtros):
        resposta = api.get("/api/users/me/reviews", query_string={**PADRAO, **filtros})
        assert resposta.status_code == 200, resposta.get_json()
        return [review["album_name"] for review in resposta.get_json()["data"]]

    return _listar


@pytest.mark.parametrize("opcao", ORDENACOES)
def test_ordenacao(listar, opcao):
    sort_by, sort_order = opcao.split("-")

    assert listar(sort_by=sort_by, sort_order=sort_order) == ORDENACOES[opcao]


@pytest.mark.parametrize("tier", TIERS)
def test_filtro_de_tier(listar, tier):
    assert listar(tier=tier) == TIERS[tier]


def test_filtro_apenas_privadas(listar):
    # O axios serializa o booleano como "true"
    assert listar(is_private="true") == ["Gama"]


def test_busca_por_texto(listar):
    assert listar(search="alf") == ["Alfa"]


def test_busca_trata_curinga_como_texto(listar, criar_review):
    criar_review(album_id="pct", nome="100% Gama", nota=7.0, listened_date="01/02/2026")
    criar_review(album_id="sub", nome="nota_dez", nota=7.0, listened_date="01/02/2026")

    assert listar(search="%") == ["100% Gama"]
    assert listar(search="_") == ["nota_dez"]


def test_filtros_combinados(listar):
    assert listar(search="gam", tier="C", is_private="true") == ["Gama"]
    assert listar(search="gam", tier="S", is_private="true") == []


def test_tierlist_busca_todas_as_paginas(listar):
    # O front pede no máximo 100 por página (MAX_PER_PAGE, em useLibrary.js), sem tier nem ordem
    assert len(listar(per_page=100)) == len(REVIEWS)


def test_tierlist_tem_os_campos_que_usa(api, criar_review):
    criar_review(album_id="alb", nome="Alfa", nota=8.0)

    review = api.get("/api/users/me/reviews", query_string={"page": 1, "per_page": 100}).get_json()["data"][0]

    usados = {"id", "spotify_album_id", "album_name", "artist_name", "cover_url", "average_score", "tier",
              "created_at", "is_private"}
    assert usados <= set(review)


def test_carregar_mais(listar):
    assert listar(per_page=3, page=2) == ["Beta", "Alfa", "Zeta"]


def test_opcoes_oferecidas_pelo_front_estao_cobertas(front_src):
    codigo = (front_src / "constants" / "filter_constants.js").read_text(encoding="utf-8")
    opcoes = set(re.findall(r"value:\s*'([^']+)'", codigo))

    assert opcoes == set(ORDENACOES) | set(TIERS)


@pytest.mark.parametrize("rota, parametros", [
    ("/api/users/me/reviews", {}),
    ("/api/users/me/calendar", {"month": 4, "year": 2026}),
])
def test_parametro_desconhecido_e_recusado(api, rota, parametros):
    resposta = api.get(rota, query_string={**parametros, "parametro_inexistente": "x"})

    assert resposta.status_code == 400
