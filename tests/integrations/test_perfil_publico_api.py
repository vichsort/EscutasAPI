"""O que o perfil e as reviews mostram a quem não é o dono."""
import pytest
from flask_jwt_extended import create_access_token
from sqlalchemy import event

from app.extensions import cache, db
from app.models import AlbumReview, BlogPost, User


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
