"""
Ferramentas dos testes de contrato entre o front (Escutas) e a API.

Um contrato é um dicionário {campo: checagem} só com os campos que o front lê.
A checagem pode ser um tipo, uma função de asserção (ex.: assert_iso_datetime),
outro contrato (objeto aninhado) ou uma lista com um contrato (lista de objetos).
"""
from datetime import datetime


def assert_iso_datetime(valor):
    """Data em ISO 8601 com hora e fuso, ex.: 2026-12-23T02:30:00+00:00."""
    assert isinstance(valor, str), f"esperava data em texto, veio {valor!r}"
    try:
        data = datetime.fromisoformat(valor)
    except ValueError:
        raise AssertionError(f"data fora do formato ISO 8601: {valor!r}") from None
    assert "T" in valor, f"data sem hora: {valor!r}"
    assert data.tzinfo is not None, f"data sem fuso: {valor!r}"


def assert_iso_datetime_ou_nulo(valor):
    if valor is not None:
        assert_iso_datetime(valor)


def assert_numero(valor):
    assert type(valor) in (int, float), f"esperava número, veio {valor!r}"


def assert_inteiro_ou_nulo(valor):
    assert valor is None or type(valor) is int, f"esperava inteiro ou nulo, veio {valor!r}"


def assert_objeto_de_textos(valor):
    assert isinstance(valor, dict) and valor, f"esperava objeto preenchido, veio {valor!r}"
    assert all(isinstance(v, str) for v in valor.values()), f"esperava só textos, veio {valor!r}"


def _violacoes(dados, contrato, caminho):
    if isinstance(contrato, list):
        if not isinstance(dados, list):
            return [f"{caminho}: esperava lista, veio {dados!r}"]
        if not dados:
            return [f"{caminho}: lista vazia, nada foi conferido"]
        return [v for i, item in enumerate(dados) for v in _violacoes(item, contrato[0], f"{caminho}[{i}]")]

    if isinstance(contrato, dict):
        if not isinstance(dados, dict):
            return [f"{caminho}: esperava objeto, veio {dados!r}"]
        erros = []
        for campo, checagem in contrato.items():
            destino = f"{caminho}.{campo}"
            if campo not in dados:
                erros.append(f"{destino}: campo ausente")
            else:
                erros += _violacoes(dados[campo], checagem, destino)
        return erros

    if isinstance(contrato, type):
        # Comparação exata: isinstance(True, int) é verdadeiro em Python
        if type(dados) is not contrato:
            return [f"{caminho}: esperava {contrato.__name__}, veio {dados!r}"]
        return []

    try:
        contrato(dados)
    except AssertionError as erro:
        return [f"{caminho}: {erro}"]
    return []


def assert_contrato(dados, contrato):
    """Confere todos os campos e lista todas as violações de uma vez."""
    erros = _violacoes(dados, contrato, "data")
    assert not erros, "contrato quebrado:\n  " + "\n  ".join(erros)


def dados_da(resposta, status=200):
    """Confere o status e o envelope padrão e devolve o `data`."""
    assert resposta.status_code == status, resposta.get_json()
    corpo = resposta.get_json()
    assert corpo["status"] == "success"
    return corpo["data"]
