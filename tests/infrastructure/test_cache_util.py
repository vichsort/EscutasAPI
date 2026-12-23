import pytest
from app.extensions import cache
from app.utils.cache_util import get_user_cache_version, bump_user_cache_version


@pytest.fixture(autouse=True)
def cache_limpo(app):
    cache.clear()
    yield
    cache.clear()


def test_versao_comeca_em_zero():
    assert get_user_cache_version("u1", "reviews") == 0


def test_bump_sempre_aumenta_a_versao():
    versoes = [get_user_cache_version("u1", "reviews")]
    for _ in range(3):
        bump_user_cache_version("u1", "reviews")
        versoes.append(get_user_cache_version("u1", "reviews"))
    assert versoes == sorted(set(versoes))


def test_bump_nao_afeta_outro_usuario_nem_outro_namespace():
    bump_user_cache_version("u1", "reviews")
    assert get_user_cache_version("u2", "reviews") == 0
    assert get_user_cache_version("u1", "outro") == 0


def test_versao_nao_se_repete_se_o_cache_descartar_a_chave():
    """Se a versão voltasse a 1 depois de um descarte, leituras antigas da versão 1 reapareceriam."""
    bump_user_cache_version("u1", "reviews")
    antiga = get_user_cache_version("u1", "reviews")
    cache.delete("ver:reviews:u1")
    bump_user_cache_version("u1", "reviews")
    assert get_user_cache_version("u1", "reviews") > antiga
