"""A lista pública de posts (/blog) e o status na lista do próprio usuário (/blog/my-posts)."""
import uuid
from datetime import datetime

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import BlogPost, User


def _post(user, i, status="PUBLISHED", **extra):
    return BlogPost(user_id=user.id, title=f"Post {i}", slug=f"post-{i}", content="<p>oi</p>", status=status, **extra)


def _salvar(test_db, *posts):
    test_db.session.add_all(posts)
    test_db.session.commit()


def _pagina(client, n=1, per_page=10):
    resposta = client.get("/api/blog", query_string={"page": n, "per_page": per_page})
    assert resposta.status_code == 200, resposta.get_json()
    dados = resposta.get_json()["data"]
    return [p["title"] for p in dados["items"]], dados["total"], dados["pages"]


def test_ordem_e_a_de_publicacao(client, test_db, user_mock):
    # Criado primeiro, publicado por último
    _salvar(test_db, *[
        _post(user_mock, i, created_at=datetime(2026, 1, 1 + i), published_at=datetime(2026, 2, 10 - i))
        for i in range(3)
    ])

    assert _pagina(client, 1, per_page=2) == (["Post 0", "Post 1"], 3, 2)
    assert _pagina(client, 2, per_page=2) == (["Post 2"], 3, 2)


def test_post_sem_data_de_publicacao_vai_para_o_fim(client, test_db, user_mock):
    _salvar(
        test_db,
        _post(user_mock, 1, created_at=datetime(2026, 3, 1)),
        _post(user_mock, 2, created_at=datetime(2026, 1, 1), published_at=datetime(2026, 1, 1)),
    )

    assert _pagina(client)[0] == ["Post 2", "Post 1"]


def test_posts_da_mesma_hora_desempatam_pelo_id(client, test_db, user_mock):
    # Gravados do maior id para o menor: sem o desempate, sairiam nesta ordem
    hora = datetime(2026, 1, 1)
    _salvar(test_db, *[
        _post(user_mock, i, id=uuid.UUID(int=i, version=4), created_at=hora, published_at=hora) for i in range(5, 0, -1)
    ])

    titulos = [titulo for n in (1, 2, 3) for titulo in _pagina(client, n, per_page=2)[0]]

    assert titulos == [f"Post {i}" for i in range(1, 6)]


@pytest.mark.parametrize("como_dono", [True, False])
def test_so_os_publicados_entram_na_lista_e_no_total(client, auth_client, test_db, user_mock, como_dono):
    # published_at preenchido: já foram publicados um dia
    _salvar(
        test_db,
        _post(user_mock, 1, published_at=datetime(2026, 1, 1)),
        _post(user_mock, 2, "DRAFT", published_at=datetime(2026, 1, 2)),
        _post(user_mock, 3, "ARCHIVED", published_at=datetime(2026, 1, 3)),
    )
    if not como_dono:
        client.environ_base.pop("HTTP_AUTHORIZATION")

    assert _pagina(client) == (["Post 1"], 1, 1)


def test_lista_busca_os_autores_junto_com_os_posts(client, test_db):
    usuarios = [User(spotify_id=f"u{i}", display_name=f"Pessoa {i}") for i in range(4)]
    test_db.session.add_all(usuarios)
    test_db.session.flush()
    _salvar(test_db, *[_post(u, i) for i, u in enumerate(usuarios)])
    test_db.session.expunge_all()

    consultas = []

    def anotar(conn, cursor, statement, *args):
        consultas.append(statement)

    event.listen(db.engine, "before_cursor_execute", anotar)
    try:
        itens = client.get("/api/blog").get_json()["data"]["items"]
    finally:
        event.remove(db.engine, "before_cursor_execute", anotar)

    assert {p["author"]["display_name"] for p in itens} == {f"Pessoa {i}" for i in range(4)}
    # Uma da página, já com os autores, e a do total
    assert len(consultas) == 2


def test_post_que_voltou_a_ser_rascunho_aparece_como_rascunho_para_o_dono(auth_client):
    post = auth_client.post("/api/blog", json={"title": "Vai e volta", "content": "<p>oi</p>"}).get_json()["data"]
    for status in ("PUBLISHED", "DRAFT"):
        assert auth_client.put(f"/api/blog/{post['id']}", json={"status": status}).status_code == 200

    item, = auth_client.get("/api/blog/my-posts").get_json()["data"]["items"]

    # A data continua lá: é pelo status que o front separa os rascunhos
    assert item["published_at"] is not None
    assert item["status"] == "DRAFT"
