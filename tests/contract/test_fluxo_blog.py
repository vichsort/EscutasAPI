"""Escrever, publicar, listar e ler posts, e o rascunho gerado pelo wrapped."""
import re

import pytest
from spotipy.exceptions import SpotifyException

from app.services.blog_service import RESERVED_SLUGS
from tests.contract.conftest import ALBUM_COMPLETO
from tests.contract.contrato import (
    assert_contrato,
    assert_iso_datetime,
    assert_iso_datetime_ou_nulo,
    dados_da,
)

# BlogPostItem.vue; o rascunho não tem published_at e mostra created_at
POST_NA_LISTA = {
    "id": str,
    "title": str,
    "slug": str,
    "summary": lambda valor: None,  # opcional, mas o campo precisa existir
    "cover_image_url": str,
    "status": str,  # decide se é rascunho: published_at continua preenchido em post que saiu do ar
    "published_at": assert_iso_datetime_ou_nulo,
    "created_at": assert_iso_datetime,
}

# Na comunidade, o card mostra o autor (AuthorLink.vue)
POST_DA_COMUNIDADE = {**POST_NA_LISTA, "author": {"id": str, "display_name": str}}

# PostView.vue, useBlogPost.js e useBlogEditor.js
POST_COMPLETO = {
    "id": str,
    "title": str,
    "slug": str,
    "content": str,
    "cover_image_url": str,
    "status": str,
    "created_at": assert_iso_datetime,
    "author": {"id": str, "display_name": str},
    "mentions": [{"target_type": str, "target_id": str, "target_name": str}],
}


@pytest.fixture
def criar_post(api):
    """Mesmo payload de useBlogEditor.js (buildPayload)."""

    def _criar(publicar=False, **extra):
        payload = {
            "title": "Meu primeiro post",
            "content": "<p>Olá</p>",
            "cover_image_url": "https://img/post.jpg",
            "mentions": [{"target_type": "ARTIST", "target_id": "art1", "target_name": "Banda"}],
            **extra,
        }
        post = dados_da(api.post("/api/blog", json=payload), status=201)
        if publicar:
            post = dados_da(api.put(f"/api/blog/{post['id']}", json={**payload, "status": "PUBLISHED"}))
        return post

    return _criar


def test_criar_rascunho(criar_post):
    assert_contrato(criar_post(), POST_COMPLETO)


def test_publicar(criar_post):
    post = criar_post(publicar=True)

    assert_contrato(post, POST_COMPLETO)
    assert post["status"] == "PUBLISHED"


@pytest.mark.parametrize("publicar", [False, True])
def test_meus_posts(api, criar_post, publicar):
    criar_post(publicar=publicar)

    dados = dados_da(api.get("/api/blog/my-posts", query_string={"page": 1, "per_page": 50}))

    # blog_store.js: total e pages controlam o "carregar mais"
    assert_contrato(dados, {"items": [POST_NA_LISTA], "total": int, "pages": int})


def test_posts_publicos(api, criar_post):
    criar_post(publicar=True)

    dados = dados_da(api.get("/api/blog", query_string={"page": 1, "per_page": 10}))

    assert_contrato(dados, {"items": [POST_DA_COMUNIDADE], "total": int, "pages": int})


def test_visitante_lista_os_posts_e_abre_um(api, criar_post):
    # blog/Index.vue e PostView.vue não exigem login
    criar_post(publicar=True)
    sem_login = {"Authorization": ""}

    dados = dados_da(api.get("/api/blog", headers=sem_login))
    assert_contrato(dados, {"items": [POST_DA_COMUNIDADE], "total": int, "pages": int})

    assert_contrato(dados_da(api.get(f"/api/blog/{dados['items'][0]['slug']}", headers=sem_login)), POST_COMPLETO)


def test_rotas_fixas_do_blog_sao_slugs_reservados(front_src):
    # /blog/<algo> do router ganha de /blog/:slug: um post com esse slug nunca abriria
    router = (front_src / "router" / "index.js").read_text(encoding="utf-8")
    fixas = set(re.findall(r"path: '/blog/([\w-]+)", router))

    assert {"write", "my-posts"} <= fixas
    assert fixas <= set(RESERVED_SLUGS)


def test_posts_de_um_usuario(api, criar_post, user_mock, como_outro):
    # UserPosts.vue, na tela /users/:id
    criar_post(publicar=True)

    dados = dados_da(api.get(
        f"/api/users/{user_mock.id}/posts", query_string={"page": 1, "per_page": 5}, headers=como_outro))

    assert_contrato(dados, {"items": [POST_NA_LISTA], "total": int, "pages": int})


def test_ler_post_publicado(api, criar_post):
    post = criar_post(publicar=True)

    assert_contrato(dados_da(api.get(f"/api/blog/{post['slug']}")), POST_COMPLETO)


def test_autor_abre_o_proprio_rascunho(api, criar_post):
    # blog/Index.vue lista os rascunhos e o clique leva para /blog/<slug>
    post = criar_post()

    assert dados_da(api.get(f"/api/blog/{post['slug']}"))["id"] == post["id"]


def test_rascunho_nao_aparece_para_outro_usuario(api, criar_post, como_outro):
    post = criar_post()

    assert api.get(f"/api/blog/{post['slug']}", headers=como_outro).status_code == 404


def test_excluir_post(api, criar_post):
    post = criar_post()

    dados_da(api.delete(f"/api/blog/{post['id']}"))

    assert dados_da(api.get("/api/blog/my-posts"))["items"] == []


def test_mencao_de_faixa_devolve_o_album(criar_post):
    # link_constants.js: MENTION_ROUTES.TRACK abre o álbum pelo spotify_album_id
    post = criar_post(mentions=[{
        "target_type": "TRACK",
        "target_id": "t1",
        "target_name": "Faixa 1",
        "spotify_album_id": "alb1",
    }])

    assert post["mentions"][0].get("spotify_album_id") == "alb1"


@pytest.mark.parametrize("perigoso, proibido", [
    ("<script>alert(1)</script>", "<script"),
    ('<img src="x" onerror="alert(1)">', "onerror"),
    ('<a href="javascript:alert(1)">oi</a>', "javascript:"),
])
def test_conteudo_perigoso_e_removido(criar_post, perigoso, proibido):
    # PostView.vue exibe o conteúdo com v-html, e o token de login fica no localStorage
    post = criar_post(content=f"<p>Olá</p>{perigoso}", publicar=True)

    assert proibido not in post["content"]
    assert "<p>Olá</p>" in post["content"]


def test_titulo_sem_letras_latinas_gera_slug(api, criar_post):
    post = criar_post(title="夜に駆ける最高", publicar=True)

    assert post["slug"]
    assert dados_da(api.get(f"/api/blog/{post['slug']}"))["id"] == post["id"]


def test_blog_funciona_com_autor_sem_nome(api, criar_post, user_mock, test_db):
    # O Spotify pode devolver display_name nulo, e o login grava esse valor
    criar_post(publicar=True)
    user_mock.display_name = None
    test_db.session.commit()

    assert api.get("/api/blog").status_code == 200


@pytest.mark.parametrize("alteracao", [{"title": ""}, {"status": "QUALQUER"}])
def test_edicao_invalida_e_recusada(api, criar_post, alteracao):
    # O POST já exige título com 5 caracteres ou mais
    post = criar_post()

    assert api.put(f"/api/blog/{post['id']}", json=alteracao).status_code == 400


@pytest.fixture
def gerar_wrapped(api):
    return lambda: api.post("/api/wrapped/generate-monthly", json={"month": 4, "year": 2026})


def test_wrapped(gerar_wrapped, criar_review):
    # wrapped_store.js guarda o data como resultado
    criar_review(listened_date="15/04/2026")

    assert_contrato(dados_da(gerar_wrapped()), {"post_id": str, "post_slug": str, "playlist_url": str})


def test_rascunho_do_wrapped_e_html(gerar_wrapped, criar_review, api):
    # O front exibe com v-html e não converte Markdown
    criar_review(listened_date="15/04/2026")
    wrapped = dados_da(gerar_wrapped())

    post = dados_da(api.put(f"/api/blog/{wrapped['post_id']}", json={"status": "PUBLISHED"}))

    markdown = re.findall(r"^#+ |\*\*|\]\(http", post["content"], re.M)
    assert not markdown, f"Markdown no conteúdo: {markdown}"


def test_wrapped_mostra_a_nota_na_escala_de_0_a_10(gerar_wrapped, criar_review, api):
    criar_review(nota=10.0, listened_date="15/04/2026")
    wrapped = dados_da(gerar_wrapped())

    post = dados_da(api.put(f"/api/blog/{wrapped['post_id']}", json={"status": "PUBLISHED"}))

    assert "/ 5.0" not in post["content"]


def test_wrapped_com_album_customizado(gerar_wrapped, criar_review, spotify):
    def album_do_spotify(album_id, *args, **kwargs):
        if album_id.startswith("custom:"):
            raise SpotifyException(400, -1, "Invalid base62 id")
        return ALBUM_COMPLETO

    spotify.album.side_effect = album_do_spotify
    criar_review(album_id="custom:123e4567-e89b-12d3-a456-426614174000", nota=10.0, listened_date="15/04/2026")
    criar_review(album_id="alb1", nota=8.0, listened_date="16/04/2026")

    assert gerar_wrapped().status_code == 200


# WrappedView.vue: a mesma forma antes e depois de gerar
WRAPPED = {
    "month": int,
    "year": int,
    "is_generating": bool,
    "generated_at": assert_iso_datetime,
    "post_id": str,
    "post_slug": str,
    "post_status": str,
    "playlist_url": str,
    "playlist_status": str,
}


def test_tela_do_wrapped(gerar_wrapped, criar_review, api):
    criar_review(listened_date="15/04/2026")
    mes = {"month": 4, "year": 2026}

    antes = dados_da(api.get("/api/wrapped/monthly", query_string=mes))
    assert_contrato(antes, {**dict.fromkeys(WRAPPED, lambda valor: None), **dict(month=int, year=int, is_generating=bool)})
    assert antes["generated_at"] is None

    gerado = dados_da(gerar_wrapped())
    assert_contrato(gerado, {**WRAPPED, "post_action": str})
    assert_contrato(dados_da(api.get("/api/wrapped/monthly", query_string=mes)), WRAPPED)

    # O botão abre o editor pelo id
    assert_contrato(dados_da(api.get(f"/api/blog/my-posts/{gerado['post_id']}")), POST_COMPLETO)


def test_valores_que_a_tela_do_wrapped_trata(front_src):
    # Situação nova na API sem texto na tela ficaria sem explicação
    from app.models.monthly_wrapped import PLAYLIST_STATUSES
    from app.services.wrapped_service import POST_ACTIONS

    codigo = (front_src / "constants" / "wrapped_constants.js").read_text(encoding="utf-8")

    assert not [valor for valor in (*PLAYLIST_STATUSES, *POST_ACTIONS) if not re.search(rf"\b{valor}\b", codigo)]
