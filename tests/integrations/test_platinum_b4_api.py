"""Testes HTTP do lote B4: lista de platinas e página do artista com falha do Spotify."""
from datetime import datetime, timezone
from unittest.mock import MagicMock

from app.exceptions import SpotifyRateLimitError
from app.models.album import Album
from app.models.artist import Artist
from app.models.platinum import UserPlatinum
from app.models.review import AlbumReview

ARTIST_ID = 'artist_plat'


def _seed_platina(test_db, user_id):
    test_db.session.add(Artist(spotify_artist_id=ARTIST_ID, name='Banda Platinada',
                               image_url='https://img.test/banda.jpg',
                               last_synced_at=datetime.now(timezone.utc)))
    test_db.session.flush()
    test_db.session.add(Album(spotify_album_id='plat_alb_1', name='Único', clean_name='Único',
                              artist_name='Banda Platinada', artist_spotify_id=ARTIST_ID,
                              release_date='1999-01-01', is_canonical=True))
    test_db.session.add(AlbumReview(user_id=user_id, spotify_album_id='plat_alb_1',
                                    album_name='Único', artist_name='Banda Platinada'))
    plat = UserPlatinum(user_id=user_id, spotify_artist_id=ARTIST_ID,
                        artist_name='Banda Platinada', artist_image_url='https://img.test/banda.jpg')
    test_db.session.add(plat)
    test_db.session.commit()
    return plat


def test_platinas_por_uuid_com_platina_real(auth_client, user_mock, test_db):
    plat = _seed_platina(test_db, user_mock.id)

    response = auth_client.get(f'/api/users/{user_mock.id}/platinums')

    assert response.status_code == 200
    data = response.get_json()['data']
    assert len(data) == 1
    item = data[0]
    # Exatamente os campos que o PlatinumArtistCard.vue lê
    assert set(item) == {
        'id', 'spotify_artist_id', 'artist_name', 'artist_image_url', 'achieved_at',
        'is_platinum', 'total_required', 'completed_count', 'percentage',
    }
    assert item['id'] == str(plat.id)
    assert item['spotify_artist_id'] == ARTIST_ID
    assert item['artist_name'] == 'Banda Platinada'
    assert item['artist_image_url'] == 'https://img.test/banda.jpg'
    assert item['is_platinum'] is True
    assert item['total_required'] == 1
    assert item['completed_count'] == 1
    assert item['percentage'] == 100
    datetime.fromisoformat(item['achieved_at'])


def test_platinas_via_me(auth_client, user_mock, test_db):
    _seed_platina(test_db, user_mock.id)

    response = auth_client.get('/api/users/me/platinums')

    assert response.status_code == 200
    assert response.get_json()['data'][0]['artist_name'] == 'Banda Platinada'


def test_platinas_vazio(auth_client, user_mock, test_db):
    response = auth_client.get(f'/api/users/{user_mock.id}/platinums')

    assert response.status_code == 200
    assert response.get_json()['data'] == []


def test_pagina_do_artista_com_cota_estourada_da_503_e_nao_platina(auth_client, user_mock, test_db, mock_spotify):
    """Sync falha no meio: 503 + retry_after, nada marcado, nenhuma medalha concedida."""
    user_mock.token_expires_at = 4102444800  # 01/01/2100: a rota não tenta renovar
    test_db.session.add(Artist(spotify_artist_id='artist_429', name='Banda 429',
                               last_synced_at=datetime.now(timezone.utc)))
    test_db.session.flush()
    test_db.session.add(Album(spotify_album_id='a429_1', name='Aberto', clean_name='Aberto',
                              artist_name='Banda 429', artist_spotify_id='artist_429',
                              release_date='2010-01-01', is_canonical=True,
                              last_synced_at=datetime.now(timezone.utc)))
    test_db.session.add(AlbumReview(user_id=user_mock.id, spotify_album_id='a429_1',
                                    album_name='Aberto', artist_name='Banda 429'))
    test_db.session.commit()

    sp = MagicMock()
    sp.artist_albums.return_value = {
        'items': [{'id': 'a429_1', 'album_type': 'album'}, {'id': 'a429_2', 'album_type': 'album'}],
        'next': None,
    }
    sp.albums.side_effect = SpotifyRateLimitError(quota_exceeded=True, retry_after=90)
    mock_spotify.return_value = sp

    response = auth_client.get('/api/artists/artist_429/discography')

    assert response.status_code == 503
    assert response.get_json()['retry_after'] == 90
    test_db.session.expire_all()
    assert Artist.query.filter_by(spotify_artist_id='artist_429').first().discography_synced_at is None
    assert UserPlatinum.query.filter_by(user_id=user_mock.id).count() == 0
