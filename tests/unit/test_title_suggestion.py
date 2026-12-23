"""Título do mês sem gênero, que é como o Spotify responde hoje, e sorteio sem repetir."""
import pytest

from app.constants import MONTH_TITLE_ARTIST_PRESETS, MONTH_TITLE_DEFAULTS, MONTH_TITLE_MAX_LENGTH
from app.utils.title_builder import generate_monthly_title


def _sorteados(genres=(), **extra):
    return {generate_monthly_title(genres, defaults=MONTH_TITLE_DEFAULTS, **extra) for _ in range(400)}


def test_sem_genero_usa_o_artista_mais_ouvido():
    titulos = _sorteados(artists=["Björk", "Outro", "Björk"])

    assert titulos == {modelo.format(artist="Björk") for modelo in MONTH_TITLE_ARTIST_PRESETS}


def test_empate_sorteia_entre_os_mais_ouvidos():
    titulos = _sorteados(artists=["Björk", "Outro"])

    assert any("Björk" in t for t in titulos) and any("Outro" in t for t in titulos)


def test_genero_tem_preferencia_sobre_o_artista():
    assert all("Rock" in t for t in _sorteados(["rock"], artists=["Björk"]))


def test_so_modelos_em_que_o_artista_cabe():
    nome = "A" * 24
    titulos = _sorteados(artists=[nome])

    assert titulos and all(nome in t and len(t) <= MONTH_TITLE_MAX_LENGTH for t in titulos)


@pytest.mark.parametrize("artistas", [["A" * 40], [], [None, " "]])
def test_sem_nada_que_caiba_varia_entre_os_titulos_padrao(artistas):
    assert _sorteados(artists=artistas) == set(MONTH_TITLE_DEFAULTS)


def test_nao_repete_o_titulo_anterior():
    for fonte in ({"genres": ["rock"]}, {"artists": ["Björk"]}, {}):
        anterior = None
        for _ in range(100):
            novo = generate_monthly_title(fonte.get("genres"), artists=fonte.get("artists", ()),
                                          previous=anterior, defaults=MONTH_TITLE_DEFAULTS)
            assert novo != anterior
            anterior = novo


def test_unica_opcao_do_genero_da_lugar_ao_artista_em_vez_de_repetir():
    genero = "A" + "a" * 26  # 27 letras: só "Só {genre}" cabe
    unico = generate_monthly_title([genero])

    assert generate_monthly_title([genero], artists=["Björk"], previous=unico) != unico
    # Sem outra opção, repete
    assert generate_monthly_title([], previous="Mês de Descobertas") == "Mês de Descobertas"


def test_modelos_e_padroes_cabem_na_coluna():
    assert len(set(MONTH_TITLE_DEFAULTS)) == len(MONTH_TITLE_DEFAULTS) > 1
    assert all(len(t) <= MONTH_TITLE_MAX_LENGTH for t in MONTH_TITLE_DEFAULTS)
    assert all(m.count("{artist}") == 1 for m in MONTH_TITLE_ARTIST_PRESETS)
