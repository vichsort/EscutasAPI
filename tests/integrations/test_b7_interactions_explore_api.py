import uuid
from datetime import datetime, timezone

import pytest
from flask_jwt_extended import create_access_token

from app.extensions import db, cache
from app.models.post import BlogPost
from app.models.review import AlbumReview
from app.models.user import User


def _h(user):
    return {"Authorization": f"Bearer {create_access_token(identity=str(user.id))}"}


def _user(name):
    u = User(spotify_id=name, display_name=name, access_token="a", refresh_token="b")
    db.session.add(u)
    db.session.commit()
    return u


def _review(user, album="alb1", score=8.0, private=False):
    r = AlbumReview(
        user_id=user.id, spotify_album_id=album, album_name=f"Album {album}",
        artist_name="Banda", cover_url="http://c/x.jpg", is_private=private,
        average_score=score, created_at=datetime.now(timezone.utc),
    )
    db.session.add(r)
    db.session.commit()
    return r


def _post(user, status="PUBLISHED"):
    p = BlogPost(user_id=user.id, title="T", slug=f"t-{uuid.uuid4()}", content="c", status=status)
    db.session.add(p)
    db.session.commit()
    return p


@pytest.fixture(autouse=True)
def _clear_cache(app):
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def users(test_db):
    return _user("dono"), _user("outro")


# ---------------- explore ----------------

def test_explore_rotas_retornam_200_com_dados(client, users):
    dono, outro = users
    for i, u in enumerate([dono, outro, _user("terceiro")]):
        _review(u, "albX", score=8.0 + i)
    _review(dono, "albPriv", score=10, private=True)

    r = client.get('/api/explore/trending')
    assert r.status_code == 200
    data = r.get_json()['data']
    assert len(data) == 1
    assert data[0]['spotify_album_id'] == "albX"
    assert data[0]['review_count'] == 3
    assert data[0]['average_score'] == 9.0

    r = client.get('/api/explore/hall-of-fame')
    assert r.status_code == 200
    data = r.get_json()['data']
    assert [d['spotify_album_id'] for d in data] == ["albX"]
    assert data[0]['average_score'] == 9.0

    r = client.get('/api/explore/feed')
    assert r.status_code == 200
    assert len(r.get_json()['data']) == 3

    r = client.get('/api/explore/top-reviewers')
    assert r.status_code == 200
    assert len(r.get_json()['data']) == 3

    r = client.get('/api/explore/bubble', headers=_h(dono))
    assert r.status_code == 200
    assert isinstance(r.get_json()['data'], list)


# ---------------- GET comments ----------------

def test_get_comments_sem_comentarios(client, users):
    dono, _ = users
    rev = _review(dono)
    r = client.get(f'/api/interactions/review/{rev.id}/comments')
    assert r.status_code == 200
    body = r.get_json()
    assert body['data'] == []
    assert body['meta']['total_items'] == 0


def test_get_comments_com_comentarios(client, users):
    dono, outro = users
    rev = _review(dono)
    r = client.post('/api/interactions/comment', headers=_h(outro),
                    json={"target_id": str(rev.id), "target_type": "REVIEW", "content": "Bom"})
    assert r.status_code == 201
    r = client.get(f'/api/interactions/review/{rev.id}/comments')
    assert r.status_code == 200
    body = r.get_json()
    assert len(body['data']) == 1
    assert body['data'][0]['content'] == "Bom"
    assert body['meta']['total_items'] == 1
    assert body['meta']['has_next'] is False


# ---------------- visibilidade ----------------

def _comment(client, user, target, ttype):
    return client.post('/api/interactions/comment', headers=_h(user),
                       json={"target_id": str(target.id), "target_type": ttype, "content": "oi"})


def _vote(client, user, target, ttype):
    return client.post('/api/interactions/vote', headers=_h(user),
                       json={"target_id": str(target.id), "target_type": ttype, "value": 1})


def test_review_privada_negada_a_outro_usuario(client, users):
    dono, outro = users
    rev = _review(dono, private=True)
    assert _comment(client, outro, rev, "REVIEW").status_code == 404
    assert _vote(client, outro, rev, "REVIEW").status_code == 404
    assert client.get(f'/api/interactions/review/{rev.id}/comments').status_code == 404
    assert client.get(f'/api/interactions/review/{rev.id}/comments', headers=_h(outro)).status_code == 404
    assert client.get(f'/api/interactions/review/{rev.id}/votes').status_code == 404


def test_review_privada_permitida_ao_dono(client, users):
    dono, _ = users
    rev = _review(dono, private=True)
    assert _comment(client, dono, rev, "REVIEW").status_code == 201
    assert _vote(client, dono, rev, "REVIEW").status_code == 200
    r = client.get(f'/api/interactions/review/{rev.id}/comments', headers=_h(dono))
    assert r.status_code == 200 and len(r.get_json()['data']) == 1
    assert client.get(f'/api/interactions/review/{rev.id}/votes', headers=_h(dono)).status_code == 200


def test_post_rascunho_negado_a_outro_usuario(client, users):
    dono, outro = users
    post = _post(dono, status="DRAFT")
    assert _comment(client, outro, post, "POST").status_code == 404
    assert _vote(client, outro, post, "POST").status_code == 404
    assert client.get(f'/api/interactions/post/{post.id}/comments').status_code == 404
    assert client.get(f'/api/interactions/post/{post.id}/votes').status_code == 404


def test_post_rascunho_permitido_ao_dono(client, users):
    dono, _ = users
    post = _post(dono, status="DRAFT")
    assert _comment(client, dono, post, "POST").status_code == 201
    assert _vote(client, dono, post, "POST").status_code == 200
    assert client.get(f'/api/interactions/post/{post.id}/comments', headers=_h(dono)).status_code == 200


def test_post_publicado_e_review_publica_continuam_abertos(client, users):
    dono, outro = users
    post = _post(dono)
    rev = _review(dono)
    assert _comment(client, outro, post, "POST").status_code == 201
    assert _vote(client, outro, rev, "REVIEW").status_code == 200
    assert client.get(f'/api/interactions/post/{post.id}/comments').status_code == 200
    assert client.get(f'/api/interactions/review/{rev.id}/votes').status_code == 200


def test_votar_em_comentario_de_review_privada_negado(client, users):
    dono, outro = users
    rev = _review(dono, private=True)
    c = _comment(client, dono, rev, "REVIEW").get_json()['data']
    cm = type("C", (), {"id": c['id']})
    assert _vote(client, outro, cm, "COMMENT").status_code == 404
    assert _vote(client, dono, cm, "COMMENT").status_code == 200
