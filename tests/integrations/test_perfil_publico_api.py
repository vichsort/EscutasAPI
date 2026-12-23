"""O que o perfil e as reviews mostram a quem não é o dono."""
from datetime import datetime

import pytest
from flask_jwt_extended import create_access_token
from sqlalchemy import event

from app.constants import USER_RANKS
from app.extensions import cache, db
from app.models import AlbumReview, BlogPost, Comment, User, Vote


@pytest.fixture(autouse=True)
def cache_limpo(app):
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def como_outro(test_db):
    outro = User(spotify_id="outro", display_name="Outro")
    test_db.session.add(outro)
    test_db.session.commit()
    return {"Authorization": f"Bearer {create_access_token(identity=str(outro.id))}"}


def _review(user, i, is_private=False):
    return AlbumReview(user_id=user.id, spotify_album_id=f"alb{i}", album_name=f"Disco {i}",
                       artist_name="Banda", average_score=8.0, tier="A", is_private=is_private)


def _post(user, i, status):
    return BlogPost(user_id=user.id, title=f"Post {i}", slug=f"post-{i}", content="<p>oi</p>", status=status)


@pytest.fixture
def perfil_com_conteudo_privado(test_db, user_mock):
    """11 reviews (1 privada), no limite do rank de 11, e 1 post, só em rascunho."""
    test_db.session.add_all([_review(user_mock, i, is_private=i == 0) for i in range(11)])
    test_db.session.add(_post(user_mock, 0, "DRAFT"))
    test_db.session.commit()
    return f"/api/users/{user_mock.id}"


def test_perfil_de_outro_conta_so_o_que_e_publico(auth_client, perfil_com_conteudo_privado, como_outro):
    dados = auth_client.get(perfil_com_conteudo_privado, headers=como_outro).get_json()["data"]

    assert dados["review_count"] == 10
    assert dados["blog_post_count"] == 0
    # Os ranks saem das mesmas contagens: não podem denunciar o que está escondido
    assert dados["ranks"]["review"] == "Ouvinte Casual"
    assert "post" not in dados["ranks"]


@pytest.mark.parametrize("por_me", [True, False])
def test_dono_continua_vendo_tudo(auth_client, perfil_com_conteudo_privado, por_me):
    rota = "/api/users/me" if por_me else perfil_com_conteudo_privado

    dados = auth_client.get(rota).get_json()["data"]

    assert (dados["review_count"], dados["blog_post_count"]) == (11, 1)
    assert dados["ranks"]["review"] == "Explorador Musical"
    assert dados["ranks"]["post"] == "Colunista"


def test_post_publicado_conta_para_os_outros(auth_client, test_db, user_mock, como_outro):
    test_db.session.add_all([_post(user_mock, 1, "PUBLISHED"), _post(user_mock, 2, "DRAFT")])
    test_db.session.commit()

    dados = auth_client.get(f"/api/users/{user_mock.id}", headers=como_outro).get_json()["data"]

    assert dados["blog_post_count"] == 1
    assert dados["ranks"]["post"] == "Colunista"


@pytest.fixture
def interacoes_em_conteudo_privado(test_db, user_mock):
    """
    O usuário comentou e votou em quatro alvos: review pública, review privada, post publicado e
    rascunho. Também votou em um comentário de cada alvo.
    """
    dono = User(spotify_id="dono", display_name="Dono")
    test_db.session.add(dono)
    test_db.session.flush()
    alvos = [("REVIEW", _review(dono, 1)), ("REVIEW", _review(dono, 2, is_private=True)),
             ("POST", _post(dono, 1, "PUBLISHED")), ("POST", _post(dono, 2, "DRAFT"))]
    test_db.session.add_all([alvo for _, alvo in alvos])
    test_db.session.flush()

    for tipo, alvo in alvos:
        comentario = Comment(user_id=user_mock.id, target_type=tipo, target_id=alvo.id, content="oi")
        test_db.session.add(comentario)
        test_db.session.flush()
        test_db.session.add_all([
            Vote(user_id=user_mock.id, target_type=tipo, target_id=alvo.id, value=1),
            Vote(user_id=user_mock.id, target_type="COMMENT", target_id=comentario.id, value=1),
        ])
    test_db.session.commit()
    return f"/api/users/{user_mock.id}"


def test_perfil_de_outro_nao_conta_interacoes_em_conteudo_privado(
        auth_client, interacoes_em_conteudo_privado, como_outro, monkeypatch):
    # Níveis no limite exato: o rank também não pode denunciar o que está escondido
    monkeypatch.setitem(USER_RANKS, "COMMENT", {"LEVEL_1": {"min": 3, "title": "Comentarista"}})
    monkeypatch.setitem(USER_RANKS, "VOTE", {"LEVEL_1": {"min": 5, "title": "Votante"}})

    de_fora = auth_client.get(interacoes_em_conteudo_privado, headers=como_outro).get_json()["data"]
    do_dono = auth_client.get(interacoes_em_conteudo_privado).get_json()["data"]

    assert (de_fora["comment_count"], de_fora["vote_count"]) == (2, 4)
    assert not {"comment", "vote"} & set(de_fora["ranks"])
    assert (do_dono["comment_count"], do_dono["vote_count"]) == (4, 8)
    assert (do_dono["ranks"]["comment"], do_dono["ranks"]["vote"]) == ("Comentarista", "Votante")


def test_visitante_abre_review_publica_e_ve_o_autor(client, test_db, user_mock):
    review = _review(user_mock, 1)
    test_db.session.add(review)
    test_db.session.commit()

    resposta = client.get(f"/api/reviews/{review.id}")

    assert resposta.status_code == 200
    assert resposta.get_json()["data"]["author"] == {
        "id": str(user_mock.id), "display_name": "Tracie Tester", "avatar_url": None,
    }


def test_feed_busca_os_autores_junto_com_as_reviews(client, test_db):
    usuarios = [User(spotify_id=f"u{i}", display_name=f"Pessoa {i}") for i in range(4)]
    test_db.session.add_all(usuarios)
    test_db.session.flush()
    test_db.session.add_all([_review(u, i) for i, u in enumerate(usuarios)])
    test_db.session.commit()
    test_db.session.expunge_all()

    consultas = []

    def anotar(conn, cursor, statement, *args):
        consultas.append(statement)

    event.listen(db.engine, "before_cursor_execute", anotar)
    try:
        feed = client.get("/api/explore/feed").get_json()["data"]
    finally:
        event.remove(db.engine, "before_cursor_execute", anotar)

    assert {r["author"]["display_name"] for r in feed} == {f"Pessoa {i}" for i in range(4)}
    assert len(consultas) == 1


def test_posts_de_outro_usuario_so_os_publicados(auth_client, test_db, user_mock, como_outro):
    arquivado = _post(user_mock, 3, "ARCHIVED")
    test_db.session.add_all([_post(user_mock, 1, "PUBLISHED"), _post(user_mock, 2, "DRAFT"), arquivado])
    test_db.session.commit()

    dados = auth_client.get(f"/api/users/{user_mock.id}/posts", headers=como_outro).get_json()["data"]

    assert [p["title"] for p in dados["items"]] == ["Post 1"]
    assert (dados["total"], dados["pages"]) == (1, 1)


def test_rascunho_nao_sai_na_lista_do_perfil_nem_para_o_dono(auth_client, test_db, user_mock):
    # Os rascunhos do dono ficam em /api/blog/my-posts
    test_db.session.add(_post(user_mock, 1, "DRAFT"))
    test_db.session.commit()

    assert auth_client.get("/api/users/me/posts").get_json()["data"]["items"] == []


def test_posts_do_usuario_nao_misturam_autores(auth_client, test_db, user_mock):
    outro = User(spotify_id="blogueiro", display_name="Blogueiro")
    test_db.session.add(outro)
    test_db.session.flush()
    test_db.session.add_all([_post(user_mock, 1, "PUBLISHED"), _post(outro, 2, "PUBLISHED")])
    test_db.session.commit()

    dados = auth_client.get(f"/api/users/{outro.id}/posts").get_json()["data"]

    assert [p["title"] for p in dados["items"]] == ["Post 2"]


def test_posts_do_usuario_em_ordem_de_publicacao_e_paginados(auth_client, test_db, user_mock):
    # Criado primeiro, publicado por último
    posts = [_post(user_mock, i, "PUBLISHED") for i in range(3)]
    for i, post in enumerate(posts):
        post.created_at = datetime(2026, 1, 1 + i)
        post.published_at = datetime(2026, 2, 10 - i)
    test_db.session.add_all(posts)
    test_db.session.commit()

    def pagina(n):
        rota = f"/api/users/{user_mock.id}/posts?page={n}&per_page=2"
        dados = auth_client.get(rota).get_json()["data"]
        return [p["title"] for p in dados["items"]], dados["total"], dados["pages"]

    assert pagina(1) == (["Post 0", "Post 1"], 3, 2)
    assert pagina(2) == (["Post 2"], 3, 2)


def test_posts_do_usuario_exigem_login(client, user_mock):
    assert client.get(f"/api/users/{user_mock.id}/posts").status_code == 401


@pytest.mark.parametrize("termo", ["%%", "__", "   "])
def test_busca_de_usuarios_nao_lista_todos_com_curinga(auth_client, termo):
    resposta = auth_client.get("/api/users/search", query_string={"q": termo})

    assert not resposta.get_json().get("data")


def test_busca_de_usuarios_em_ordem_alfabetica(auth_client, test_db):
    test_db.session.add_all([User(spotify_id=f"s{n}", display_name=f"{n} Souza") for n in ("Caio", "Ana", "Bia")])
    test_db.session.commit()

    dados = auth_client.get("/api/users/search", query_string={"q": "souza"}).get_json()["data"]

    assert [u["display_name"] for u in dados] == ["Ana Souza", "Bia Souza", "Caio Souza"]
