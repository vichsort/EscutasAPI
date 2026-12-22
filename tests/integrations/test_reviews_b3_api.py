import pytest
from unittest.mock import patch
from flask_jwt_extended import create_access_token
from app.models.user import User
from app.models.album import Album
from app.models.artist import Artist


def _payload(**album_extra):
    album = {"id": "alb1", "name": "Album", "artist": "Banda"}
    album.update(album_extra)
    return {
        "album": album,
        "tracks": [{"id": "t1", "name": "Faixa", "track_number": 1, "userScore": 8}],
    }


def _headers(app, user):
    return {"Authorization": f"Bearer {create_access_token(identity=str(user.id))}"}


@pytest.fixture
def outro_usuario(test_db):
    u = User(spotify_id="outro", display_name="Outro", access_token="a", refresh_token="b")
    test_db.session.add(u)
    test_db.session.commit()
    return u


def test_review_salva_capa_e_generos(auth_client):
    artist = Artist(spotify_artist_id="art1", name="Banda", genres=["rock", "mpb"])
    from app.extensions import db
    db.session.add(artist)
    db.session.commit()

    payload = _payload(cover_url="https://img/capa.jpg", artist_id="art1")
    r = auth_client.post('/api/reviews', json=payload)
    assert r.status_code == 201
    data = r.get_json()['data']
    assert data['cover_url'] == "https://img/capa.jpg"
    assert data['artist_genres'] == ["rock", "mpb"]


def test_review_aceita_alias_cover_legado(auth_client):
    r = auth_client.post('/api/reviews', json=_payload(cover="https://img/old.jpg"))
    assert r.status_code == 201
    assert r.get_json()['data']['cover_url'] == "https://img/old.jpg"


def test_album_details_expoe_artist_id(auth_client, test_db, user_mock):
    user_mock.token_expires_at = 4102444800
    test_db.session.commit()
    from datetime import datetime, timezone
    test_db.session.add(Artist(spotify_artist_id="art9", name="Banda"))
    test_db.session.flush()
    album = Album(spotify_album_id="alb9", name="Album", artist_name="Banda",
                  artist_spotify_id="art9", total_tracks=0)
    test_db.session.add(album)
    test_db.session.commit()
    with patch.object(Album, 'needs_sync', return_value=False):
        r = auth_client.get('/api/albums/alb9')
    assert r.status_code == 200
    assert r.get_json()['data']['spotify_artist_id'] == "art9"


def _criar(auth_client, private):
    p = _payload()
    p['is_private'] = private
    r = auth_client.post('/api/reviews', json=p)
    assert r.status_code == 201
    return r.get_json()['data']['id']


def test_get_review_publica_anonimo_e_outro_usuario(auth_client, client, app, outro_usuario):
    rid = _criar(auth_client, False)
    anon = app.test_client()
    assert anon.get(f'/api/reviews/{rid}').status_code == 200
    r = anon.get(f'/api/reviews/{rid}', headers=_headers(app, outro_usuario))
    assert r.status_code == 200


def test_get_review_privada(auth_client, app, outro_usuario, user_mock):
    rid = _criar(auth_client, True)
    anon = app.test_client()
    # dono
    r = anon.get(f'/api/reviews/{rid}', headers=_headers(app, user_mock))
    assert r.status_code == 200
    assert r.get_json()['data']['is_private'] is True
    # outro usuario
    r = anon.get(f'/api/reviews/{rid}', headers=_headers(app, outro_usuario))
    assert r.status_code == 403
    assert "privada" in r.get_json()['message'].lower()
    # anonimo
    assert anon.get(f'/api/reviews/{rid}').status_code == 403


def test_get_review_inexistente_404(app, test_db):
    r = app.test_client().get('/api/reviews/00000000-0000-4000-8000-000000000000')
    assert r.status_code == 404
