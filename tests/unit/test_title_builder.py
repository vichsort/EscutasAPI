from app.utils.title_builder import generate_monthly_title

GENERO_LONGO = "new wave of british heavy metal"  # 31 caracteres


def _sorteados(generos):
    return {generate_monthly_title(generos) for _ in range(300)}


def test_so_sorteia_modelos_em_que_o_genero_cabe():
    titulos = _sorteados(["progressive metalcore"])  # 21 caracteres: cabe só em parte dos modelos

    assert all(len(t) <= 30 and "Progressive Metalcore" in t for t in titulos), titulos


def test_genero_que_nao_cabe_da_lugar_ao_proximo_mais_ouvido():
    titulos = _sorteados([GENERO_LONGO, GENERO_LONGO, "rock"])

    assert all("Rock" in t and len(t) <= 30 for t in titulos), titulos


def test_sem_genero_que_caiba_usa_o_titulo_generico():
    assert generate_monthly_title([GENERO_LONGO]) == "Mês de Descobertas"
