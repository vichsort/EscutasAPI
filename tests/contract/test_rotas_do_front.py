"""Toda rota chamada em Escutas/src precisa existir na API (método e caminho)."""
import re
import uuid

import pytest
from werkzeug.exceptions import HTTPException

from tests.contract.conftest import FRONT_SRC

CHAMADA = re.compile(r"\bapi\.(get|post|put|patch|delete)\(")
CHAMADA_COM_URL = re.compile(CHAMADA.pattern + r"\s*(['\"`])(.*?)\2", re.S)
INTERPOLACAO = re.compile(r"\$\{[^}]*\}")


def _codigo_do_front():
    arquivos = [a for a in sorted(FRONT_SRC.rglob("*")) if a.suffix in (".js", ".vue")]
    return {a.relative_to(FRONT_SRC): a.read_text(encoding="utf-8") for a in arquivos}


def _rotas_chamadas():
    """Pares (método, caminho), com as interpolações mantidas: ('GET', '/api/reviews/${reviewId}')."""
    return sorted({
        (metodo.upper(), "/api" + url.split("?")[0])
        for codigo in _codigo_do_front().values()
        for metodo, _, url in CHAMADA_COM_URL.findall(codigo)
    })


def problema_da_rota(app, metodo, caminho):
    """Devolve None se a rota existe, ou o motivo de ela não servir."""
    # Um UUID serve para qualquer conversor usado nas rotas (string e uuid)
    concreto = INTERPOLACAO.sub(str(uuid.uuid4()), caminho)
    try:
        regra, _ = app.url_map.bind("").match(concreto, method=metodo, return_rule=True)
    except HTTPException as erro:
        return f"a API responde {erro.code}"

    # Sem isto, /blog/rota-inexistente passaria por casar com /blog/<slug>
    for parte_front, parte_api in zip(caminho.split("/"), regra.rule.split("/")):
        if parte_api.startswith("<") and not INTERPOLACAO.search(parte_front):
            return f"'{parte_front}' só casa com o parâmetro {parte_api} de {regra.rule}"
    return None


@pytest.mark.parametrize("metodo, caminho", _rotas_chamadas())
def test_rota_chamada_pelo_front_existe(app, front_src, metodo, caminho):
    problema = problema_da_rota(app, metodo, caminho)

    assert problema is None, f"{metodo} {caminho}: {problema}"


def test_todas_as_chamadas_do_front_foram_extraidas(front_src):
    """Uma chamada com a URL numa variável escaparia do teste acima sem aviso."""
    codigos = _codigo_do_front()
    fora = [
        str(arquivo) for arquivo, codigo in codigos.items()
        if len(CHAMADA.findall(codigo)) != len(CHAMADA_COM_URL.findall(codigo))
    ]

    assert _rotas_chamadas(), "nenhuma chamada à API encontrada no front"
    assert not fora, f"chamadas sem URL literal em: {fora}"


@pytest.mark.parametrize("metodo, caminho", [
    ("GET", "/api/search/quick"),  # o bug que motivou este teste
    ("GET", "/api/blog/rota/inexistente"),
    ("GET", "/api/albums/rota-inexistente"),  # casaria com /albums/<spotify_id>
    ("DELETE", "/api/me"),
])
def test_rota_inexistente_e_detectada(app, metodo, caminho):
    assert problema_da_rota(app, metodo, caminho) is not None
