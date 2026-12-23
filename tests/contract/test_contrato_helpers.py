"""Os testes de contrato dependem destes helpers: eles precisam reprovar o que está errado."""
import pytest

from tests.contract.contrato import assert_contrato, assert_iso_datetime


@pytest.mark.parametrize("valor", ["2026-12-23T02:30:00+00:00", "2026-12-23T02:30:00.123456Z", "2026-12-22T23:30:00-03:00"])
def test_data_iso_com_fuso_e_aceita(valor):
    assert_iso_datetime(valor)


@pytest.mark.parametrize("valor", [
    "Wed, 23 Dec 2026 02:30:00 GMT",  # formato HTTP, o padrão do jsonify
    "2026-12-23T02:30:00",  # sem fuso
    "2026-12-23",
    "",
    None,
])
def test_data_fora_do_padrao_e_reprovada(valor):
    with pytest.raises(AssertionError):
        assert_iso_datetime(valor)


def test_contrato_aceita_dados_corretos_e_ignora_campos_extras():
    assert_contrato({"id": "1", "faixas": [{"n": 1}], "extra": None}, {"id": str, "faixas": [{"n": int}]})


@pytest.mark.parametrize("dados", [
    {},
    {"faixas": None},
    {"faixas": []},
    {"faixas": [{}]},
    {"faixas": [{"n": "1"}]},
    {"faixas": [{"n": True}]},
])
def test_contrato_reprova_campo_ausente_tipo_errado_e_lista_vazia(dados):
    with pytest.raises(AssertionError):
        assert_contrato(dados, {"faixas": [{"n": int}]})


def test_contrato_lista_todas_as_violacoes():
    with pytest.raises(AssertionError) as erro:
        assert_contrato({"a": 1}, {"a": str, "b": str})
    assert "data.a" in str(erro.value) and "data.b" in str(erro.value)
