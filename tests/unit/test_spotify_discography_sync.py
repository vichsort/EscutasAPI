"""
Testes do sync da discografia (lote B4) sem mock do próprio sync_artist_discography:
só o cliente do Spotify é falso.
"""
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from spotipy.exceptions import SpotifyException

from app.exceptions import SpotifyAPIError, SpotifyRateLimitError
from app.models.album import Album
from app.models.album_track import AlbumTrack
from app.models.artist import Artist
from app.models.platinum import UserPlatinum
from app.models.review import AlbumReview
from app.models.user import User
from app.services.artist_service import ArtistService
from app.services.spotify_sync_service import SpotifySyncService

ARTIST_ID = 'artist_b4'


def _artist_data(artist_id=ARTIST_ID, name='Banda B4'):
    return {
        'id': artist_id,
        'name': name,
        'images': [{'url': f'https://img.test/{artist_id}.jpg'}],
        'genres': ['rock'],
    }


def _simple_album(album_id, album_type='album'):
    """Item de GET /artists/{id}/albums (objeto simplificado)."""
    return {'id': album_id, 'name': f'Disco {album_id}', 'album_type': album_type}


def _full_album(album_id, artist_id=ARTIST_ID, album_type='album', name=None, tracks_next=None):
    """Objeto completo de álbum, como vem de GET /albums?ids= ou GET /albums/{id}."""
    return {
        'id': album_id,
        'name': name or f'Disco {album_id}',
        'album_type': album_type,
        'artists': [{'id': artist_id, 'name': 'Banda B4'}],
        'images': [{'url': f'https://img.test/{album_id}.jpg'}],
        'release_date': '2001-05-01',
        'total_tracks': 1,
        'tracks': {
            'items': [{
                'id': f'{album_id}_t1', 'name': 'Faixa 1', 'track_number': 1,
                'duration_ms': 1000, 'preview_url': None,
            }],
            'next': tracks_next,
        },
    }


def _paged(items, next_url):
    return {'items': items, 'next': next_url}


def _fake_sp(album_ids, page_size=10, extra_items=None):
    """
    Spotify falso: artist_albums paginado de page_size em page_size (via sp.next) e
    sp.albums devolvendo os objetos completos dos IDs pedidos.
    """
    sp = MagicMock()
    sp.artist.return_value = _artist_data()

    items = [_simple_album(a) for a in album_ids] + list(extra_items or [])
    pages = [items[i:i + page_size] for i in range(0, len(items), page_size)] or [[]]
    paged = {}
    for idx, page in enumerate(pages):
        next_url = f'page:{idx + 1}' if idx + 1 < len(pages) else None
        paged[f'page:{idx}'] = _paged(page, next_url)

    sp.artist_albums.return_value = paged['page:0']
    sp.next.side_effect = lambda result: paged[result['next']]
    sp.albums.side_effect = lambda ids: {'albums': [_full_album(a) for a in ids]}
    return sp


def _artist_row():
    return Artist.query.filter_by(spotify_artist_id=ARTIST_ID).first()


def test_sync_discografia_pagina_e_busca_em_lotes_de_20(app, test_db):
    ids = [f'alb_{i:02d}' for i in range(25)]
    # Uma coletânea perdida na listagem não entra
    sp = _fake_sp(ids, extra_items=[_simple_album('comp_1', album_type='compilation')])

    artist = SpotifySyncService.sync_artist_discography(ARTIST_ID, sp)

    # 26 itens em páginas de 10 -> 1 chamada a artist_albums + 2 a sp.next
    sp.artist_albums.assert_called_once()
    _, kwargs = sp.artist_albums.call_args
    assert kwargs['include_groups'] == 'album'
    assert sp.next.call_count == 2

    # Detalhes em lote: 20 + 5, nunca um a um
    batches = [call.args[0] for call in sp.albums.call_args_list]
    assert [len(b) for b in batches] == [20, 5]
    assert batches[0] + batches[1] == ids
    sp.album.assert_not_called()

    assert artist.discography_synced_at is not None
    albums = Album.query.filter_by(artist_spotify_id=ARTIST_ID).all()
    assert sorted(a.spotify_album_id for a in albums) == ids
    assert all(a.is_canonical for a in albums)
    assert AlbumTrack.query.filter_by(album_spotify_id='alb_00').count() == 1


def test_sync_discografia_fresca_nao_vai_ao_spotify(app, test_db):
    sp = _fake_sp(['alb_1', 'alb_2'])
    SpotifySyncService.sync_artist_discography(ARTIST_ID, sp)
    assert sp.artist_albums.call_count == 1

    SpotifySyncService.sync_artist_discography(ARTIST_ID, sp)

    assert sp.artist_albums.call_count == 1
    assert sp.albums.call_count == 1


def test_sync_discografia_vencida_busca_so_albuns_novos(app, test_db):
    sp = _fake_sp(['alb_1', 'alb_2'])
    SpotifySyncService.sync_artist_discography(ARTIST_ID, sp)

    # Passou o TTL da discografia, mas os álbuns ainda estão frescos (30 dias)
    artist = _artist_row()
    artist.discography_synced_at = datetime.now(timezone.utc) - timedelta(days=Artist.DISCOGRAPHY_SYNC_DAYS + 1)
    test_db.session.commit()

    sp2 = _fake_sp(['alb_1', 'alb_2', 'alb_3'])
    SpotifySyncService.sync_artist_discography(ARTIST_ID, sp2)

    sp2.artist_albums.assert_called_once()
    assert [call.args[0] for call in sp2.albums.call_args_list] == [['alb_3']]
    assert Album.query.filter_by(artist_spotify_id=ARTIST_ID).count() == 3


def test_sync_discografia_paginacao_das_faixas_usa_next(app, test_db):
    sp = _fake_sp(['alb_1'])
    big = _full_album('alb_1', tracks_next='tracks:2')
    sp.albums.side_effect = lambda ids: {'albums': [big]}
    page_next = sp.next.side_effect
    sp.next.side_effect = lambda result: (
        {'items': [{'id': 'alb_1_t2', 'name': 'Faixa 2', 'track_number': 2, 'duration_ms': 1000}], 'next': None}
        if result['next'] == 'tracks:2' else page_next(result)
    )

    SpotifySyncService.sync_artist_discography(ARTIST_ID, sp)

    assert AlbumTrack.query.filter_by(album_spotify_id='alb_1').count() == 2


def test_single_aberto_antes_deixa_de_contar_para_a_platina(app, test_db):
    """Single/EP que alguém abriu (sync_album) e não está na lista de estúdio vira não canônico."""
    test_db.session.add(Artist(spotify_artist_id=ARTIST_ID, name='Banda B4',
                               last_synced_at=datetime.now(timezone.utc)))
    test_db.session.flush()
    test_db.session.add(Album(spotify_album_id='single_1', name='Hit', clean_name='Hit',
                              artist_name='Banda B4', artist_spotify_id=ARTIST_ID,
                              release_date='2020-01-01', is_canonical=True,
                              last_synced_at=datetime.now(timezone.utc)))
    test_db.session.commit()

    SpotifySyncService.sync_artist_discography(ARTIST_ID, _fake_sp(['alb_1']))

    test_db.session.expire_all()
    assert Album.query.filter_by(spotify_album_id='single_1').first().is_canonical is False
    assert Album.query.filter_by(spotify_album_id='alb_1').first().is_canonical is True


def test_sync_album_marca_single_como_nao_canonico(app, test_db):
    sp = MagicMock()
    sp.artist.return_value = _artist_data()
    sp.album.return_value = _full_album('single_2', album_type='single')

    album = SpotifySyncService.sync_album('single_2', sp)

    assert album.is_canonical is False


def test_lote_indisponivel_cai_para_um_por_um(app, test_db):
    sp = _fake_sp(['alb_1', 'alb_2'])
    sp.albums.side_effect = SpotifyException(403, -1, 'Forbidden')
    sp.album.side_effect = lambda album_id: _full_album(album_id)

    artist = SpotifySyncService.sync_artist_discography(ARTIST_ID, sp)

    assert [call.args[0] for call in sp.album.call_args_list] == ['alb_1', 'alb_2']
    assert artist.discography_synced_at is not None
    assert Album.query.filter_by(artist_spotify_id=ARTIST_ID).count() == 2


def test_cota_estourada_no_meio_do_sync_nao_marca_nem_grava(app, test_db):
    ids = [f'alb_{i:02d}' for i in range(25)]
    sp = _fake_sp(ids)
    calls = {'n': 0}

    def albums(batch):
        calls['n'] += 1
        if calls['n'] == 2:
            raise SpotifyRateLimitError(quota_exceeded=True, retry_after=60)
        return {'albums': [_full_album(a) for a in batch]}

    sp.albums.side_effect = albums

    with pytest.raises(SpotifyRateLimitError) as exc:
        SpotifySyncService.sync_artist_discography(ARTIST_ID, sp)

    assert exc.value.retry_after == 60
    test_db.session.expire_all()
    artist = _artist_row()
    assert artist is None or artist.discography_synced_at is None
    # O primeiro lote (20 álbuns) também foi desfeito: nada de discografia pela metade
    assert Album.query.filter_by(artist_spotify_id=ARTIST_ID).count() == 0


def test_erro_generico_no_meio_do_sync_nao_marca(app, test_db):
    # Artista já existe e está fresco: a falha acontece depois dele
    sp_ok = _fake_sp(['alb_1'])
    SpotifySyncService.sync_artist_discography(ARTIST_ID, sp_ok)
    artist = _artist_row()
    artist.discography_synced_at = None
    test_db.session.commit()

    sp = _fake_sp(['alb_1', 'alb_2'])
    sp.albums.side_effect = Exception('conexão caiu')

    with pytest.raises(SpotifyAPIError):
        SpotifySyncService.sync_artist_discography(ARTIST_ID, sp)

    test_db.session.expire_all()
    assert _artist_row().discography_synced_at is None
    assert Album.query.filter_by(spotify_album_id='alb_2').first() is None


# --- Platina passando pelo sync de verdade (só o Spotify é falso) ---

def _seed_um_album_aberto_e_avaliado(test_db, user):
    """Estado do bug: só 1 dos 3 álbuns foi aberto no app, e o usuário avaliou esse 1."""
    test_db.session.add(Artist(spotify_artist_id=ARTIST_ID, name='Banda B4',
                               last_synced_at=datetime.now(timezone.utc)))
    test_db.session.flush()
    test_db.session.add(Album(spotify_album_id='alb_1', name='Disco alb_1', clean_name='Disco alb_1',
                              artist_name='Banda B4', artist_spotify_id=ARTIST_ID,
                              release_date='2001-05-01', is_canonical=True,
                              last_synced_at=datetime.now(timezone.utc)))
    test_db.session.add(AlbumReview(user_id=user.id, spotify_album_id='alb_1',
                                    album_name='Disco alb_1', artist_name='Banda B4'))
    test_db.session.commit()


def test_platina_nao_sai_com_discografia_incompleta(app, test_db, user_mock, mock_spotify):
    user = test_db.session.get(User, user_mock.id)
    _seed_um_album_aberto_e_avaliado(test_db, user)
    sp = _fake_sp(['alb_1', 'alb_2', 'alb_3'])
    mock_spotify.return_value = sp

    result = ArtistService.get_platinum_progress(user, ARTIST_ID)

    assert result['stats']['total_required'] == 3
    assert result['stats']['completed_count'] == 1
    assert result['stats']['is_platinum'] is False
    assert UserPlatinum.query.filter_by(user_id=user.id).count() == 0


def test_platina_nao_sai_se_o_sync_falhar(app, test_db, user_mock, mock_spotify):
    user = test_db.session.get(User, user_mock.id)
    _seed_um_album_aberto_e_avaliado(test_db, user)
    sp = _fake_sp(['alb_1', 'alb_2', 'alb_3'])
    sp.albums.side_effect = SpotifyRateLimitError(quota_exceeded=True, retry_after=30)
    mock_spotify.return_value = sp

    with pytest.raises(SpotifyRateLimitError):
        ArtistService.get_platinum_progress(user, ARTIST_ID)

    test_db.session.expire_all()
    assert UserPlatinum.query.filter_by(user_id=user.id).count() == 0
    assert _artist_row().discography_synced_at is None
