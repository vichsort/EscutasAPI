"""Comentários e votos como a tela usa: autor, "Carregar Mais", voto de quem pede e exclusões."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from flask_jwt_extended import create_access_token
from sqlalchemy import event, text

from app.extensions import cache, db
from app.models import AlbumReview, BlogPost, Comment, User, Vote

INICIO = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def sem_cache(app):
    cache.clear()
    yield
    cache.clear()


def _salvar(*objetos):
    db.session.add_all(objetos)
    db.session.commit()
    return objetos[0]


def _pessoa(nome, **extra):
    return _salvar(User(spotify_id=nome, display_name=nome, access_token="a", refresh_token="b", **extra))


def _h(user):
    return {"Authorization": f"Bearer {create_access_token(identity=str(user.id))}"}


def _review(user, album="alb1", **extra):
    return _salvar(AlbumReview(user_id=user.id, spotify_album_id=album, album_name="Disco", artist_name="Banda", **extra))


def _post(user, slug="post-1", status="PUBLISHED"):
    return _salvar(BlogPost(user_id=user.id, title="Post", slug=slug, content="<p>oi</p>", status=status))


def _comentario(user, alvo, texto="oi", quando=INICIO, tipo="REVIEW", **extra):
    return Comment(user_id=user.id, target_id=alvo.id, target_type=tipo, content=texto, created_at=quando, **extra)


def _listar(client, alvo, headers=None, **query):
    return client.get(f"/api/interactions/REVIEW/{alvo.id}/comments", query_string=query, headers=headers)


def _votar(client, user, alvo, value=1, tipo="REVIEW"):
    return client.post("/api/interactions/vote", headers=_h(user),
                       json={"target_id": str(alvo.id), "target_type": tipo, "value": value})


def _textos(resposta):
    assert resposta.status_code == 200, resposta.get_json()
    return [c["content"] for c in resposta.get_json()["data"]]


@pytest.fixture
def dono(test_db):
    return _pessoa("dono", avatar_url="https://img/dono.jpg")


@pytest.fixture
def outro(test_db):
    return _pessoa("outro")


@pytest.fixture
def review(dono):
    return _review(dono)


# ---------------- autor ----------------

def test_comentario_traz_o_autor_ao_criar_e_ao_listar(client, dono, review):
    autor = {"id": str(dono.id), "display_name": "dono", "avatar_url": "https://img/dono.jpg"}

    criado = client.post("/api/interactions/comment", headers=_h(dono), json={
        "target_id": str(review.id), "target_type": "REVIEW", "content": "linha 1\nlinha 2"}).get_json()["data"]
    listado, = _listar(client, review).get_json()["data"]

    assert criado == listado
    assert criado["author"] == autor
    assert criado["content"] == "linha 1\nlinha 2"


def test_autores_dos_comentarios_vem_numa_consulta_so(client, review):
    pessoas = [_pessoa(f"Pessoa {i}") for i in range(4)]
    _salvar(*[_comentario(p, review) for p in pessoas])
    url = f"/api/interactions/REVIEW/{review.id}/comments"
    db.session.expunge_all()
    consultas = []

    def anotar(conn, cursor, statement, *args):
        consultas.append(statement)

    event.listen(db.engine, "before_cursor_execute", anotar)
    try:
        itens = client.get(url).get_json()["data"]
    finally:
        event.remove(db.engine, "before_cursor_execute", anotar)

    assert {c["author"]["display_name"] for c in itens} == {f"Pessoa {i}" for i in range(4)}
    # A da review, a dos comentários, já com os autores, a do total e a dos votos da página
    assert len(consultas) == 4, consultas


# ---------------- ordem e "Carregar Mais" ----------------

def test_id_desempata_comentarios_do_mesmo_instante(client, dono, review):
    ids = [uuid.UUID(int=i, version=4) for i in range(1, 7)]
    # Ordem de gravação diferente da do id, para o acaso não passar no teste
    _salvar(*[_comentario(dono, review, id=ids[i]) for i in (3, 0, 5, 1, 4, 2)])

    paginas = [_listar(client, review, page=p, per_page=2).get_json()["data"] for p in (1, 2, 3)]

    assert [c["id"] for pagina in paginas for c in pagina] == [str(i) for i in reversed(ids)]


def test_pagina_alem_da_ultima_vem_vazia(client, dono, review):
    _salvar(_comentario(dono, review))

    assert _textos(_listar(client, review, page=5)) == []


def _comentar_em_serie(user, review, quantos):
    _salvar(*[_comentario(user, review, f"c{i}", INICIO + timedelta(minutes=i)) for i in range(quantos)])


def test_cursor_percorre_todos_os_comentarios_uma_vez(client, dono, review):
    # Pares no mesmo instante: o corte entre páginas cai no meio de um empate
    _salvar(*[_comentario(dono, review, f"c{i}", INICIO + timedelta(minutes=i // 2)) for i in range(7)])

    vistos, cursor = [], None
    for _ in range(10):
        resposta = _listar(client, review, per_page=3, **({"cursor": cursor} if cursor else {}))
        vistos.append(_textos(resposta))
        meta = resposta.get_json()["meta"]
        assert meta["total_items"] == 7
        assert meta["has_next"] is (meta["next_cursor"] is not None)
        cursor = meta["next_cursor"]
        if not cursor:
            break

    assert [len(p) for p in vistos] == [3, 3, 1]
    assert sorted(t for p in vistos for t in p) == [f"c{i}" for i in range(7)]


def test_cursor_nao_repete_quando_alguem_comenta_no_meio(client, dono, review):
    _comentar_em_serie(dono, review, 4)
    cursor = _listar(client, review, per_page=2).get_json()["meta"]["next_cursor"]

    _salvar(_comentario(dono, review, "novo", INICIO + timedelta(hours=1)))

    assert _textos(_listar(client, review, per_page=2, cursor=cursor)) == ["c1", "c0"]


def test_cursor_nao_pula_quando_apagam_o_que_ja_foi_visto(client, dono, review):
    _comentar_em_serie(dono, review, 4)
    primeira = _listar(client, review, per_page=2).get_json()

    # Inclusive o último da página, que é a referência do cursor
    for comentario in primeira["data"]:
        assert client.delete(f"/api/interactions/comment/{comentario['id']}", headers=_h(dono)).status_code == 200

    resposta = _listar(client, review, per_page=2, cursor=primeira["meta"]["next_cursor"])
    assert _textos(resposta) == ["c1", "c0"]
    assert resposta.get_json()["meta"]["total_items"] == 2
    assert resposta.get_json()["meta"]["next_cursor"] is None


@pytest.mark.parametrize("cursor", ["lixo", "2026-05-01T12:00:00+00:00", "2026-05-01T12:00:00+00:00|x", f"x|{uuid.uuid4()}"])
def test_cursor_invalido_da_400(client, review, cursor):
    assert _listar(client, review, cursor=cursor).status_code == 400


def test_cursor_nao_abre_comentarios_de_review_privada(client, dono, outro):
    privada = _review(dono, is_private=True)
    _comentar_em_serie(dono, privada, 3)
    cursor = _listar(client, privada, _h(dono), per_page=1).get_json()["meta"]["next_cursor"]

    assert _listar(client, privada, cursor=cursor).status_code == 404
    assert _listar(client, privada, _h(outro), cursor=cursor).status_code == 404


# ---------------- voto de quem pede ----------------

def test_votos_dizem_qual_foi_o_do_proprio_usuario(client, dono, outro, review):
    url = f"/api/interactions/REVIEW/{review.id}/votes"
    _votar(client, dono, review, 1)
    _votar(client, outro, review, -1)

    totais = {"upvotes": 1, "downvotes": 1, "score": 0}
    assert client.get(url, headers=_h(dono)).get_json()["data"] == {**totais, "user_vote": 1}
    assert client.get(url, headers=_h(outro)).get_json()["data"] == {**totais, "user_vote": -1}
    assert client.get(url, headers=_h(_pessoa("terceiro"))).get_json()["data"] == {**totais, "user_vote": None}
    assert client.get(url).get_json()["data"] == {**totais, "user_vote": None}


def test_resposta_do_voto_traz_o_voto_que_ficou(client, dono, review):
    respostas = [_votar(client, dono, review, v).get_json()["data"] for v in (1, -1, -1)]

    assert [(r["action"], r["counts"]["user_vote"]) for r in respostas] == [
        ("added", 1), ("updated", -1), ("removed", None)]


@pytest.mark.parametrize("primeiro, segundo", [(1, 1), (1, -1)])
def test_voto_simultaneo_nao_da_erro(client, dono, review, primeiro, segundo):
    """Outra requisição grava o voto depois da leitura e antes do INSERT desta."""
    dados = {"id": uuid.uuid4(), "user": dono.id, "alvo": review.id, "valor": primeiro}
    pendente = [True]

    def concorrente(conn, cursor, statement, *args):
        if statement.startswith("INSERT INTO votes") and pendente:
            pendente.clear()
            with db.engine.begin() as outra_conexao:
                outra_conexao.execute(text(
                    "INSERT INTO votes (id, user_id, target_id, target_type, value) "
                    "VALUES (:id, :user, :alvo, 'REVIEW', :valor)"), dados)

    event.listen(db.engine, "before_cursor_execute", concorrente)
    try:
        resposta = _votar(client, dono, review, segundo)
    finally:
        event.remove(db.engine, "before_cursor_execute", concorrente)

    assert not pendente
    assert resposta.status_code == 200
    assert resposta.get_json()["data"]["counts"]["user_vote"] == segundo
    assert Vote.query.count() == 1


# ---------------- votos na lista de comentários ----------------

SEM_VOTOS = {"upvotes": 0, "downvotes": 0, "score": 0, "user_vote": None}


def test_lista_traz_os_votos_de_cada_comentario_e_o_de_quem_ve(client, dono, outro, review):
    _comentar_em_serie(dono, review, 2)
    votado = Comment.query.filter_by(content="c1").one()
    _votar(client, dono, votado, 1, tipo="COMMENT")
    _votar(client, outro, votado, -1, tipo="COMMENT")

    def votos(headers=None):
        return {c["content"]: c["votes"] for c in _listar(client, review, headers).get_json()["data"]}

    totais = {"upvotes": 1, "downvotes": 1, "score": 0}
    assert votos(_h(dono)) == {"c1": {**totais, "user_vote": 1}, "c0": SEM_VOTOS}
    assert votos(_h(outro))["c1"] == {**totais, "user_vote": -1}
    assert votos() == {"c1": {**totais, "user_vote": None}, "c0": SEM_VOTOS}


def test_comentario_novo_ja_vem_sem_votos(client, dono, review):
    resposta = client.post("/api/interactions/comment", headers=_h(dono), json={
        "target_id": str(review.id), "target_type": "REVIEW", "content": "oi"})

    assert resposta.get_json()["data"]["votes"] == SEM_VOTOS


def test_votos_da_lista_saem_em_uma_consulta_so(client, dono, review):
    _comentar_em_serie(dono, review, 5)
    consultas = []

    def anotar(conn, cursor, statement, *args):
        if "FROM votes" in statement:
            consultas.append(statement)

    event.listen(db.engine, "before_cursor_execute", anotar)
    try:
        assert len(_listar(client, review, _h(dono)).get_json()["data"]) == 5
    finally:
        event.remove(db.engine, "before_cursor_execute", anotar)

    assert len(consultas) == 1


# ---------------- exclusões ----------------

def _com_interacoes(client, alvo, tipo, user):
    comentario = _salvar(_comentario(user, alvo, tipo=tipo))
    assert _votar(client, user, alvo, tipo=tipo).status_code == 200
    assert _votar(client, user, comentario, tipo="COMMENT").status_code == 200
    return comentario


def _restantes():
    db.session.expire_all()
    return {c.target_id for c in Comment.query}, {v.target_id for v in Vote.query}


def test_apagar_review_leva_comentarios_e_votos_dela(client, dono, outro, review):
    fica = _review(dono, "alb2")
    comentario_que_fica = _com_interacoes(client, fica, "REVIEW", outro)
    _com_interacoes(client, review, "REVIEW", outro)

    assert client.delete(f"/api/reviews/{review.id}", headers=_h(dono)).status_code == 200

    assert _restantes() == ({fica.id}, {fica.id, comentario_que_fica.id})


def test_apagar_post_leva_comentarios_e_votos_dele(client, dono, outro):
    post, fica = _post(dono), _post(dono, "post-2")
    comentario_que_fica = _com_interacoes(client, fica, "POST", outro)
    _com_interacoes(client, post, "POST", outro)

    assert client.delete(f"/api/blog/{post.id}", headers=_h(dono)).status_code == 200

    assert _restantes() == ({fica.id}, {fica.id, comentario_que_fica.id})


def test_apagar_comentario_leva_os_votos_dele(client, dono, outro, review):
    comentario = _com_interacoes(client, review, "REVIEW", outro)

    assert client.delete(f"/api/interactions/comment/{comentario.id}", headers=_h(outro)).status_code == 200

    assert _restantes() == (set(), {review.id})


def test_so_o_autor_apaga_o_comentario(client, dono, outro, review):
    comentario = _salvar(_comentario(outro, review))
    url = f"/api/interactions/comment/{comentario.id}"

    # Nem o dono da review apaga o comentário dos outros
    recusado = client.delete(url, headers=_h(dono))

    assert recusado.status_code == 404
    assert recusado.get_json()["message"] == "Comentário não encontrado(a)."
    assert client.delete(url).status_code == 401
    assert _textos(_listar(client, review)) == ["oi"]


# ---------------- mensagens e limites do texto ----------------

@pytest.mark.parametrize("tipo, nome", [("REVIEW", "Review"), ("POST", "Post"), ("COMMENT", "Comentário")])
def test_alvo_inexistente_tem_mensagem_legivel(client, dono, tipo, nome):
    resposta = client.get(f"/api/interactions/{tipo}/{uuid.uuid4()}/votes")

    assert resposta.status_code == 404
    assert resposta.get_json()["message"] == f"{nome} não encontrado(a)."


@pytest.mark.parametrize("texto, status", [("a" * 1000, 201), ("a" * 1001, 400), ("  \n ", 400), ("", 400)])
def test_tamanho_do_comentario(client, dono, review, texto, status):
    resposta = client.post("/api/interactions/comment", headers=_h(dono), json={
        "target_id": str(review.id), "target_type": "REVIEW", "content": texto})

    assert resposta.status_code == status
