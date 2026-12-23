import pytest
from unittest.mock import MagicMock
from flask_jwt_extended import create_access_token
from app.extensions import cache
from app.models.review import AlbumReview
from app.models.user import User
from app.services.spotify_service import SpotifyService


def _make_user(db, spotify_id, display_name):
    user = User(spotify_id=spotify_id, display_name=display_name,
                access_token="t", refresh_token="r")
    db.session.add(user)
    db.session.commit()
    return user


def test_get_me_retorna_perfil(auth_client, user_mock, monkeypatch):
    monkeypatch.setattr(SpotifyService, 'maybe_refresh_token', lambda user: None)
    resp = auth_client.get('/api/me')
    assert resp.status_code == 200
    data = resp.get_json()['data']
    assert data['id'] == str(user_mock.id)
    assert data['spotify_id'] == "tracie_test"
    assert data['display_name'] == "Tracie Tester"
    assert data['joined_at'] is not None
    for field in ('review_count', 'platinum_count', 'blog_post_count',
                  'comment_count', 'vote_count', 'current_streak', 'ranks'):
        assert field in data


@pytest.fixture
def real_cache(app):
    """Garante um cache real (não Null) e limpo; sem editar conftest/config."""
    assert app.config['CACHE_TYPE'] != 'NullCache'
    cache.clear()
    yield cache
    cache.clear()


@pytest.mark.parametrize("name", ["Mesmo Nome", None])
def test_cache_nao_vaza_entre_usuarios_com_mesmo_display_name(test_db, mock_spotify, real_cache, name):
    u1 = _make_user(test_db, "sp_a", name)
    u2 = _make_user(test_db, "sp_b", name)

    def client_for(user_id):
        sp = MagicMock()
        sp.current_user_playing_track.return_value = {
            'is_playing': True, 'currently_playing_type': 'track',
            'item': {'name': f'faixa-{user_id}', 'album': {
                'id': 'alb', 'name': 'Alb', 'artists': [{'name': 'A'}],
                'images': [], 'release_date': '2020'}}}
        sp.current_user_top_artists.return_value = {'items': [{'name': f'top-{user_id}'}]}
        sp.artist.return_value = {'genres': [f'genre-{user_id}']}
        sp.current_user_recently_played.return_value = {'items': []}
        return sp

    mock_spotify.side_effect = lambda user=None: client_for(user.id)

    np1 = SpotifyService.get_now_playing(u1)
    np2 = SpotifyService.get_now_playing(u2)
    assert np1.track_name == f'faixa-{u1.id}'
    assert np2.track_name == f'faixa-{u2.id}'

    assert SpotifyService.get_user_top_artists(u1)[0]['name'] == f'top-{u1.id}'
    assert SpotifyService.get_user_top_artists(u2)[0]['name'] == f'top-{u2.id}'

    assert SpotifyService.get_artist_genres(u1, 'x') == [f'genre-{u1.id}']
    assert SpotifyService.get_artist_genres(u2, 'x') == [f'genre-{u2.id}']

    # o cache continua funcionando para o mesmo usuário
    calls = mock_spotify.call_count
    SpotifyService.get_now_playing(u1)
    assert mock_spotify.call_count == calls


def test_cache_suggestions_separado_por_usuario(test_db, mock_spotify, real_cache):
    u1 = _make_user(test_db, "sp_c", "Igual")
    u2 = _make_user(test_db, "sp_d", "Igual")

    def history(album_id):
        item = {'context': {'type': 'album'}, 'track': {
            'album': {'id': album_id, 'name': album_id, 'album_type': 'album',
                      'artists': [{'name': 'A'}], 'images': [], 'release_date': '2020'}}}
        return {'items': [item] * 3}

    def client_for(user):
        sp = MagicMock()
        sp.current_user_recently_played.return_value = history(f'alb-{user.id}')
        return sp

    mock_spotify.side_effect = lambda user=None: client_for(user)

    s1 = SpotifyService.get_suggestions(u1)
    s2 = SpotifyService.get_suggestions(u2)
    assert [s.id for s in s1] == [f'alb-{u1.id}']
    assert [s.id for s in s2] == [f'alb-{u2.id}']


def test_sugestoes_acompanham_as_reviews_sem_voltar_ao_spotify(auth_client, user_mock, test_db, mock_spotify, real_cache):
    user_mock.token_expires_at = 4102444800  # 01/01/2100: a rota não tenta renovar
    outro = _make_user(test_db, "sp_outro", "Outro")
    test_db.session.add(AlbumReview(user_id=outro.id, spotify_album_id="alb2", album_name="alb2", artist_name="A"))
    test_db.session.commit()

    def ouvida(album_id):
        return {'context': {'type': 'album'}, 'track': {
            'album': {'id': album_id, 'name': album_id, 'album_type': 'album',
                      'artists': [{'name': 'A'}], 'images': [], 'release_date': '2020'}}}

    sp = mock_spotify.return_value
    sp.current_user_recently_played.return_value = {'items': [ouvida('alb1'), ouvida('alb2')] * 3}

    def sugeridos():
        resposta = auth_client.get('/api/me/suggestions')
        assert resposta.status_code == 200
        return [s['id'] for s in resposta.get_json()['data']]

    # A review de outro usuário não tira o álbum
    assert sugeridos() == ['alb1', 'alb2']

    review = AlbumReview(user_id=user_mock.id, spotify_album_id="alb1", album_name="alb1", artist_name="A")
    test_db.session.add(review)
    test_db.session.commit()
    assert sugeridos() == ['alb2']

    test_db.session.delete(review)
    test_db.session.commit()
    assert sugeridos() == ['alb1', 'alb2']

    sp.current_user_recently_played.assert_called_once()
