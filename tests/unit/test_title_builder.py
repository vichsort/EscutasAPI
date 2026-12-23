"""Título sorteado do mês: os dados do mês decidem quais frases podem sair."""
import pytest

from app.constants import MONTH_TITLE_MAX_LENGTH, MONTH_TITLES, MONTH_TITLES_BY_MONTH
from app.utils.title_builder import generate_monthly_title

NOMES = [f"Artista {n}" for n in range(30)]
TODAS = [t for frases in (*MONTH_TITLES.values(), *MONTH_TITLES_BY_MONTH.values()) for t in frases]


def _sorteados(artists=(), nota=7, month=4, **extra):
    return {generate_monthly_title(month, artists, [nota] * len(artists), **extra) for _ in range(1500)}


def _saiu(grupo, titulos):
    return bool(set(MONTH_TITLES[grupo]) & titulos)


def test_sem_nada_que_se_destaque_so_saem_as_de_qualquer_mes_e_as_da_epoca():
    artistas = ["Björk", "Björk", *NOMES[:7]]  # 2 de 9: não marcou o mês, nem houve variedade total

    assert _sorteados(artistas) == set(MONTH_TITLES["anytime"]) | set(MONTH_TITLES_BY_MONTH[4])


def test_artista_que_se_repete_aparece_no_titulo():
    titulos = _sorteados(["Björk", "Björk", "Outro", "Mais um"])

    assert {m.format(artist="Björk") for m in MONTH_TITLES["artist"]} <= titulos
    assert not any("Outro" in t for t in titulos)
    assert "Björk e mais nada" not in titulos


def test_mes_de_um_artista_so():
    assert "Björk e mais nada" in _sorteados(["Björk"] * 3)


def test_um_disco_nao_faz_o_artista_do_mes():
    assert not any("Björk" in t for t in _sorteados(["Björk"]))


def test_empate_sorteia_entre_os_mais_ouvidos():
    titulos = _sorteados(["Björk", "Björk", "Outro", "Outro"])

    assert any("Björk" in t for t in titulos) and any("Outro" in t for t in titulos)


@pytest.mark.parametrize("nota, adorou, decepcionou", [(8.5, True, False), (7, False, False), (5.5, False, True)])
def test_notas(nota, adorou, decepcionou):
    titulos = _sorteados(NOMES[:4], nota)

    assert (_saiu("loved", titulos), _saiu("let_down", titulos)) == (adorou, decepcionou)


@pytest.mark.parametrize("total, poucos, muitos", [(3, True, False), (4, False, False), (15, False, True)])
def test_quantidade(total, poucos, muitos):
    titulos = _sorteados(NOMES[:total])

    assert (_saiu("few", titulos), _saiu("many", titulos)) == (poucos, muitos)


@pytest.mark.parametrize("total, nota, saiu", [(3, 9, True), (3, 7, False), (1, 9, False), (4, 9, False)])
def test_poucos_e_bons(total, nota, saiu):
    assert _saiu("few_and_loved", _sorteados(NOMES[:total], nota)) is saiu


@pytest.mark.parametrize("artistas, saiu", [(NOMES[:5], True), (NOMES[:4], False), (["Björk"] * 2 + NOMES[:3], False)])
def test_variedade(artistas, saiu):
    assert _saiu("varied", _sorteados(artistas)) is saiu


def test_epoca_e_a_do_mes_pedido():
    assert "antes do ano acabar" in _sorteados(month=12)
    assert "antes do ano acabar" not in _sorteados(month=6)


def test_artista_de_nome_longo_nunca_e_cortado():
    nome = "A" * 24
    titulos = _sorteados([nome] * 3)

    assert all(len(t) <= MONTH_TITLE_MAX_LENGTH for t in titulos)
    assert all(nome in t for t in titulos if "AAA" in t)
    assert f"eu e {nome}" in titulos
    assert not any("AAA" in t for t in _sorteados(["A" * 40] * 3))


def test_review_sem_nome_ou_sem_nota_nao_quebra():
    assert generate_monthly_title(4, [None, " "], [None, None])


def test_nao_repete_o_titulo_anterior():
    anterior = None
    for _ in range(500):
        novo = generate_monthly_title(4, ["Björk"] * 2, [9, 9], previous=anterior)
        assert novo != anterior
        anterior = novo


def test_frases_curtas_em_minusculas_e_dentro_do_limite():
    assert set(MONTH_TITLES_BY_MONTH) == set(range(1, 13))
    for frase in TODAS:
        sem_artista = frase.replace("{artist}", "")
        assert len(sem_artista.split()) <= 4 and len(frase) <= MONTH_TITLE_MAX_LENGTH
        assert sem_artista == sem_artista.lower()
    for grupo in ("artist", "only_artist"):
        assert all(m.count("{artist}") == 1 for m in MONTH_TITLES[grupo])
