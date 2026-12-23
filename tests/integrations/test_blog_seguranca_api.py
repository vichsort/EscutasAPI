"""Limpeza do HTML, visibilidade dos rascunhos e casos de borda do blog."""
import uuid
from datetime import timedelta

import pytest
from flask_jwt_extended import create_access_token

from app.models import BlogPost, User

# Saída do editor (tiptap 3: StarterKit + Link + Mention)
HTML_DO_EDITOR = (
    '<h2>Título</h2><p>Um <strong>a</strong> <em>b</em> <s>c</s> <u>d</u> <code>e</code><br>f &amp; g</p>'
    '<blockquote><p>citação</p></blockquote><ul><li><p>1</p></li></ul>'
    '<ol start="3" type="a"><li><p>2</p></li></ol><pre><code class="language-js">x &lt; 1</code></pre><hr>'
    '<p><a target="_blank" rel="noopener noreferrer nofollow" class="text-primary underline cursor-pointer" href="https://exemplo.com">link</a> '
    '<a href="mailto:a@b.com">email</a></p>'
)
SPAN_DE_MENCAO = (
    '<span class="mention-chip" data-type="mention" data-id="t1" data-label="Faixa 1" '
    'data-mention-suggestion-char="@" data-target-type="TRACK" data-target-id="t1" '
    'data-spotify-album-id="alb1" data-spotify-artist-id="art1">@Faixa 1</span>'
)


@pytest.fixture
def criar(auth_client):
    def _criar(**extra):
        payload = {"title": "Meu primeiro post", "content": "<p>Olá</p>", **extra}
        resposta = auth_client.post("/api/blog", json=payload)
        assert resposta.status_code == 201, resposta.get_json()
        return resposta.get_json()["data"]

    return _criar


@pytest.fixture
def editar(auth_client):
    return lambda post, **dados: auth_client.put(f"/api/blog/{post['id']}", json=dados)


@pytest.fixture
def como_outro(test_db):
    outro = User(spotify_id="outro", display_name="Outro", access_token="a", refresh_token="b")
    test_db.session.add(outro)
    test_db.session.commit()
    return {"Authorization": f"Bearer {create_access_token(identity=str(outro.id))}"}


def _headers_sem_login(tipo, user):
    if tipo == "vencido":
        token = create_access_token(identity=str(user.id), expires_delta=timedelta(seconds=-10))
        return {"Authorization": f"Bearer {token}"}
    return {"anonimo": {"Authorization": ""}, "invalido": {"Authorization": "Bearer lixo"}}[tipo]


# --- HTML ---

def test_html_do_editor_e_preservado(criar, editar):
    post = criar(content=HTML_DO_EDITOR)
    assert post["content"] == HTML_DO_EDITOR

    # O autosave regrava o mesmo conteúdo: limpar de novo não pode alterar nada
    assert editar(post, content=post["content"]).get_json()["data"]["content"] == HTML_DO_EDITOR


def test_span_de_mencao_e_preservado(criar):
    assert SPAN_DE_MENCAO in criar(content=f"<p>{SPAN_DE_MENCAO}</p>")["content"]


@pytest.mark.parametrize("perigoso, proibido", [
    ("<script>alert(1)</script>", "<script"),
    ('<span data-type="mention" onclick="alert(1)">oi</span>', "onclick"),
    ('<a href="java&#10;script:alert(1)">oi</a>', "script:"),
    ('<a href="data:text/html,oi">oi</a>', "data:"),
    ('<svg onload="alert(1)"></svg>', "svg"),
    ("<!-- segredo -->", "segredo"),
    ('<p style="position:fixed">oi</p>', "style"),
])
def test_html_perigoso_e_removido_ao_editar(criar, editar, test_db, perigoso, proibido):
    post = criar()

    editado = editar(post, content=f"<p>Olá</p>{perigoso}").get_json()["data"]

    assert proibido not in editado["content"]
    assert "<p>Olá</p>" in editado["content"]
    assert proibido not in test_db.session.get(BlogPost, post["id"]).content


@pytest.mark.parametrize("enviado, esperado", [
    ('<a class="fixed inset-0 z-50" href="https://exemplo.com">oi</a>', '<a href="https://exemplo.com">oi</a>'),
    ('<a class="fixed underline inset-0" href="https://exemplo.com">oi</a>',
     '<a class="underline" href="https://exemplo.com">oi</a>'),
    ('<span class="mention-chip fixed" data-type="mention">oi</span>',
     '<span class="mention-chip" data-type="mention">oi</span>'),
    ('<code class="language-js fixed">oi</code>', '<code class="language-js">oi</code>'),
    # A classe só vale na tag em que o editor a usa
    ('<span class="language-js underline">oi</span>', '<span>oi</span>'),
])
def test_so_ficam_as_classes_do_editor(criar, enviado, esperado):
    assert criar(content=f"<p>{enviado}</p>")["content"] == f"<p>{esperado}</p>"


# --- Rascunho ---

@pytest.mark.parametrize("tipo", ["anonimo", "vencido", "invalido"])
def test_sem_login_valido_so_le_publicado(client, criar, editar, user_mock, tipo):
    headers = _headers_sem_login(tipo, user_mock)
    post = criar()
    assert client.get(f"/api/blog/{post['slug']}", headers=headers).status_code == 404

    editar(post, status="PUBLISHED")
    assert client.get(f"/api/blog/{post['slug']}", headers=headers).status_code == 200


# --- GET /api/blog/my-posts/<id> ---

@pytest.mark.parametrize("status", ["DRAFT", "PUBLISHED"])
def test_autor_abre_o_proprio_post_pelo_id(auth_client, criar, editar, status):
    post = editar(criar(), status=status).get_json()["data"]

    resposta = auth_client.get(f"/api/blog/my-posts/{post['id']}")

    assert resposta.status_code == 200
    assert resposta.get_json()["data"] == post


def test_post_de_outra_pessoa_pelo_id_devolve_404(client, criar, editar, como_outro):
    post = criar()
    editar(post, status="PUBLISHED")

    assert client.get(f"/api/blog/my-posts/{post['id']}", headers=como_outro).status_code == 404


def test_post_inexistente_pelo_id_devolve_404(auth_client):
    assert auth_client.get(f"/api/blog/my-posts/{uuid.uuid4()}").status_code == 404


def test_post_pelo_id_exige_login(client, criar):
    post = criar()

    resposta = client.get(f"/api/blog/my-posts/{post['id']}", headers={"Authorization": ""})

    assert resposta.status_code == 401


# --- Menções ---

def test_reenviar_mencao_antiga_preenche_o_album(criar, editar):
    faixa = {"target_type": "TRACK", "target_id": "t1", "target_name": "Faixa 1"}
    post = criar(mentions=[faixa])
    assert post["mentions"][0]["spotify_album_id"] is None

    editado = editar(post, mentions=[{**faixa, "spotify_album_id": "alb1"}]).get_json()["data"]

    assert [m["spotify_album_id"] for m in editado["mentions"]] == ["alb1"]


# --- Slug ---

def test_slugs_sem_letras_latinas_sao_unicos(criar):
    slugs = [criar(title=titulo)["slug"] for titulo in ("夜に駆ける最高", "Привет мир", "?!?!?!")]

    assert all(slugs)
    assert len(set(slugs)) == 3


@pytest.mark.parametrize("extra", [{"title": "My posts"}, {"slug": "my-posts"}])
def test_slug_nao_colide_com_a_rota_my_posts(auth_client, criar, extra):
    post = criar(**extra)

    assert auth_client.get(f"/api/blog/{post['slug']}").get_json()["data"]["id"] == post["id"]


def test_slug_nao_colide_com_o_editor_do_front(auth_client, criar):
    # /blog/write é o editor (router/index.js)
    post = criar(title="Write")

    assert post["slug"] != "write"
    assert auth_client.get(f"/api/blog/{post['slug']}").get_json()["data"]["id"] == post["id"]


# --- Edição e autor ---

@pytest.mark.parametrize("alteracao", [
    {"title": "abcd"}, {"title": "a" * 256}, {"title": None}, {"summary": "a" * 501},
    {"content": None}, {"status": "ARCHIVED"}, {"status": None},
])
def test_edicao_invalida_e_recusada(criar, editar, alteracao):
    assert editar(criar(), **alteracao).status_code == 400


def test_payload_do_editor_continua_aceito(criar, editar):
    # useBlogEditor.js (buildPayload) e useBlogPost.js (handleTogglePublish)
    payload = {"title": "Novo título", "content": "<p></p>", "cover_image_url": None, "mentions": []}
    post = criar()

    assert editar(post, **payload).status_code == 200
    assert editar(post, **payload, status="PUBLISHED").status_code == 200
    assert editar(post, status="DRAFT").status_code == 200


def test_autor_sem_nome_volta_nulo(client, criar, editar, user_mock, test_db):
    editar(criar(), status="PUBLISHED")
    user_mock.display_name = None
    test_db.session.commit()

    itens = client.get("/api/blog").get_json()["data"]["items"]

    assert [item["author"]["display_name"] for item in itens] == [None]
