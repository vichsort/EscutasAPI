"""O trecho do texto (excerpt) que aparece nos cards do blog."""
import pytest

from app.utils import html_to_excerpt


@pytest.mark.parametrize("html, esperado", [
    ("<h2>Título</h2><p>Primeiro.</p><p>Segundo<br>fim</p>", "Título Primeiro. Segundo fim"),
    ("<ul><li><p>um</p></li><li><p>dois</p></li></ul>", "um dois"),
    ("<p>pa<strong>lav</strong>ra</p>", "palavra"),
    ("<p>R&amp;B &lt;3 &nbsp; fim</p>", "R&B <3 fim"),
    ('<p><span data-label="a > b" class="mention-chip">@a &gt; b</span> é bom</p>', "@a > b é bom"),
    ("texto antigo, sem tags", "texto antigo, sem tags"),
    ("<p></p>", ""),
    ("", ""),
])
def test_tira_o_html(html, esperado):
    assert html_to_excerpt(html) == esperado


def test_corta_entre_palavras():
    trecho = html_to_excerpt(f"<p>{'palavra ' * 100}</p>", max_length=20)

    assert trecho == "palavra palavra…"


def test_corta_palavra_maior_que_o_limite():
    assert html_to_excerpt("a" * 50, max_length=10) == "a" * 9 + "…"


@pytest.mark.parametrize("summary, esperado", [(None, "Um texto"), ("", "Um texto"), ("O resumo", "O resumo")])
def test_lista_usa_o_resumo_ou_o_comeco_do_texto(auth_client, summary, esperado):
    criado = auth_client.post("/api/blog", json={
        "title": "Um título", "content": "<p>Um <em>texto</em></p>", "summary": summary})
    assert criado.status_code == 201

    item, = auth_client.get("/api/blog/my-posts").get_json()["data"]["items"]

    assert item["excerpt"] == esperado
    assert "content" not in item
