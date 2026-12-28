from datetime import datetime, timezone
from flask import current_app
from spotipy.exceptions import SpotifyException
from app.extensions import db
from app.services.spotify_service import SpotifyService
from app.models import Artist, Album, AlbumTrack
from app.utils import is_canonical_album, clean_album_title
from app.exceptions import SpotifyAPIError, EscutasError, ResourceNotFoundError

# GET /albums?ids= aceita no máximo 20 IDs por chamada
ALBUMS_BATCH_SIZE = 20
# Página do GET /artists/{id}/albums. 10 é aceito tanto no limite antigo (50) quanto
# nos limites reduzidos do Development Mode de fev/2026.
ARTIST_ALBUMS_PAGE_LIMIT = 10

def artist_refs(data: dict) -> list:
    """Os artistas de um objeto de álbum do Spotify, como ficam em Album.artists."""
    return [{"id": a['id'], "name": a['name']} for a in data['artists'] if a.get('id')]

class SpotifySyncService:

    @staticmethod
    def sync_artist(spotify_artist_id: str, sp=None, data: dict = None) -> Artist:
        """
        Busca ou cria um Artist no banco.
        Só vai ao Spotify se não existir ou se needs_sync() for True.
        Quem já buscou o artista passa a resposta em `data`, e nada é buscado de novo.
        """
        try: 
            artist = Artist.query.filter_by(spotify_artist_id=spotify_artist_id).first()

            if artist and not artist.needs_sync():
                return artist

            if data is None:
                sp = sp or SpotifyService.get_client()
                data = sp.artist(spotify_artist_id)

            if not artist:
                artist = Artist(spotify_artist_id=spotify_artist_id)
                db.session.add(artist)

            artist.name = data['name']
            artist.image_url = data['images'][0]['url'] if data['images'] else None
            artist.genres = data.get('genres', []) or []
            artist.genres_synced_at = datetime.now(timezone.utc)
            artist.last_synced_at = datetime.now(timezone.utc)

            db.session.flush()
            return artist
        except EscutasError:
            # Erros do app (ex: SpotifyRateLimitError, ou o de um sync interno) sobem como estão
            db.session.rollback()
            raise
        except Exception as e:
            db.session.rollback()
            raise SpotifyAPIError(f"Erro ao sincronizar artista {spotify_artist_id}: {str(e)}")

    @staticmethod
    def sync_album(spotify_album_id: str, sp=None) -> Album:
        """
        Busca ou cria um Album no banco com suas tracks.
        Só vai ao Spotify se não existir ou se needs_sync() for True.
        """
        try:
            album = Album.query.filter_by(spotify_album_id=spotify_album_id).first()

            if album and not album.needs_sync():
                if album.needs_artists():
                    SpotifySyncService._fill_artists(album, sp)
                return album

            if not sp:
                sp = SpotifyService.get_client()

            data = sp.album(spotify_album_id)
            album = SpotifySyncService._upsert_album(data, sp, album)

            return album

        except EscutasError:
            # Erros do app (ex: SpotifyRateLimitError, ou o de um sync interno) sobem como estão
            db.session.rollback()
            raise
        except Exception as e:
            db.session.rollback()
            # 400 é id malformado: para quem abriu o link, dá no mesmo que não existir
            if isinstance(e, SpotifyException) and e.http_status in (400, 404):
                raise ResourceNotFoundError("Álbum") from e
            raise SpotifyAPIError(f"Erro ao sincronizar álbum {spotify_album_id}: {str(e)}")
            
    @staticmethod
    def _fill_artists(album: Album, sp=None) -> None:
        """
        Completa os artistas de um álbum em dia, sem mexer em mais nada dele. Se o Spotify falhar,
        o álbum abre com o que já tinha, e a próxima leitura tenta de novo.
        """
        try:
            sp = sp or SpotifyService.get_client()
            album.artists = artist_refs(sp.album(album.spotify_album_id))
        except Exception as e:
            current_app.logger.warning(f"[spotify_sync] artistas de {album.spotify_album_id} não buscados: {e!r}")

    @staticmethod
    def _upsert_album(data: dict, sp, album: Album = None) -> Album:
        """
        Grava (cria ou atualiza) um Album e suas tracks a partir do objeto completo
        de álbum do Spotify (o de GET /albums/{id} ou de cada item de GET /albums?ids=).
        Só faz flush; quem chama decide o commit.
        """
        spotify_album_id = data['id']
        if album is None:
            album = Album.query.filter_by(spotify_album_id=spotify_album_id).first()

        raw_name = data['name']
        artist_spotify_id = data['artists'][0]['id'] if data['artists'] else None

        # Artista precisa existir antes do Album por causa do FK
        genres = []
        if artist_spotify_id:
            artist = SpotifySyncService.sync_artist(artist_spotify_id, sp)
            if artist and artist.genres:
                genres = artist.genres

        if not album:
            album = Album(spotify_album_id=spotify_album_id)
            db.session.add(album)

        album.name = raw_name
        album.clean_name = clean_album_title(raw_name)
        album.artist_name = ", ".join([a['name'] for a in data['artists']])
        album.artist_spotify_id = artist_spotify_id
        album.artists = artist_refs(data)
        album.cover_url = data['images'][0]['url'] if data['images'] else None
        album.release_date = data['release_date']
        album.total_tracks = data['total_tracks']
        # Single, EP e coletânea não contam para a platina, mesmo com título "limpo"
        album.is_canonical = is_canonical_album(raw_name) and data.get('album_type', 'album') == 'album'
        album.genres = genres or None
        album.last_synced_at = datetime.now(timezone.utc)

        db.session.flush()
        SpotifySyncService._sync_tracks(album, data['tracks'], sp)
        return album

    @staticmethod
    def _sync_tracks(album: Album, tracks_data: dict, sp) -> None:
        """
        Deleta as tracks antigas e reinsere as atuais.
        """
        AlbumTrack.query.filter_by(album_spotify_id=album.spotify_album_id).delete()

        while True:
            for track in tracks_data['items']:
                db.session.add(AlbumTrack(
                    spotify_track_id=track['id'],
                    album_spotify_id=album.spotify_album_id,
                    name=track['name'],
                    disc_number=track.get('disc_number'),
                    track_number=track['track_number'],
                    duration_ms=track['duration_ms'],
                    preview_url=track.get('preview_url'),
                    suggested_ignore=False
                ))

            if not tracks_data['next']:
                break

            tracks_data = sp.next(tracks_data)

    @staticmethod
    def sync_artist_discography(spotify_artist_id: str, sp=None) -> Artist:
        """
        Sincroniza o artista e a discografia de estúdio completa (include_groups=album).

        - Só vai ao Spotify se artist.needs_discography_sync() (TTL de Artist.DISCOGRAPHY_SYNC_DAYS).
        - Lista os álbuns com artist_albums paginado e busca os detalhes em lote com
          sp.albums(), de ALBUMS_BATCH_SIZE em ALBUMS_BATCH_SIZE, só para os que
          faltam no banco ou estão vencidos (Album.needs_sync).
        - Álbuns do artista no banco que não estão nessa lista (singles, EPs, coletâneas
          abertos por alguém) deixam de ser canônicos, para não contarem na platina.
        - Tudo ou nada: o discography_synced_at é gravado no mesmo commit dos álbuns.
          Se qualquer chamada falhar (inclusive 429/QUOTA_EXCEEDED), faz rollback, não
          marca nada e o erro sobe; a platina não é calculada sobre discografia incompleta.
        """
        try:
            artist = SpotifySyncService.sync_artist(spotify_artist_id, sp)

            if not artist.needs_discography_sync():
                # Persiste um eventual refresh dos dados do artista feito acima
                db.session.commit()
                return artist

            if not sp:
                sp = SpotifyService.get_client()

            studio_ids = SpotifySyncService._fetch_studio_album_ids(spotify_artist_id, sp)

            existing = {
                a.spotify_album_id: a
                for a in Album.query.filter(Album.spotify_album_id.in_(studio_ids)).all()
            } if studio_ids else {}

            to_fetch = []
            for album_id in studio_ids:
                album = existing.get(album_id)
                if album is None or album.needs_sync():
                    to_fetch.append(album_id)
                elif album.artist_spotify_id == spotify_artist_id:
                    # Está na lista de estúdio do Spotify: volta a ser canônico se tinha sido rebaixado
                    album.is_canonical = is_canonical_album(album.name)

            for i in range(0, len(to_fetch), ALBUMS_BATCH_SIZE):
                chunk = to_fetch[i:i + ALBUMS_BATCH_SIZE]
                for data in SpotifySyncService._fetch_albums_batch(chunk, sp):
                    SpotifySyncService._upsert_album(data, sp, existing.get(data['id']))

            outside = Album.query.filter(
                Album.artist_spotify_id == spotify_artist_id,
                Album.is_canonical == True,
            )
            if studio_ids:
                outside = outside.filter(Album.spotify_album_id.notin_(studio_ids))
            outside.update({Album.is_canonical: False}, synchronize_session='fetch')

            artist.discography_synced_at = datetime.now(timezone.utc)
            db.session.commit()
            return artist
        except EscutasError:
            # Erros do app (ex: SpotifyRateLimitError, ou o de um sync interno) sobem como estão
            db.session.rollback()
            raise
        except Exception as e:
            db.session.rollback()
            raise SpotifyAPIError(f"Erro ao sincronizar discografia {spotify_artist_id}: {str(e)}")

    @staticmethod
    def _fetch_studio_album_ids(spotify_artist_id: str, sp) -> list:
        """IDs dos álbuns de estúdio do artista (artist_albums com include_groups=album, todas as páginas)."""
        return [
            item['id'] for item in SpotifySyncService.fetch_artist_albums(spotify_artist_id, sp, 'album')
            if item.get('album_type', 'album') == 'album'
        ]

    @staticmethod
    def fetch_artist_albums(spotify_artist_id: str, sp, include_groups: str) -> list:
        """Lançamentos do artista nos grupos pedidos, resumidos e sem repetir (todas as páginas)."""
        results = sp.artist_albums(spotify_artist_id, include_groups=include_groups, limit=ARTIST_ALBUMS_PAGE_LIMIT)
        by_id = {}
        while True:
            for item in results['items']:
                by_id.setdefault(item['id'], item)
            if not results.get('next'):
                break
            results = sp.next(results)
        return list(by_id.values())

    @staticmethod
    def _fetch_albums_batch(album_ids: list, sp) -> list:
        """
        Detalhes de até 20 álbuns numa chamada (GET /albums?ids=).
        Se o endpoint em lote não estiver disponível para o app (403/404), cai para
        uma chamada por álbum. 429 não cai aqui: vira SpotifyRateLimitError e sobe.
        """
        try:
            response = sp.albums(album_ids)
        except SpotifyException as e:
            if e.http_status not in (403, 404):
                raise
            current_app.logger.warning(
                f"[spotify_sync] GET /albums em lote indisponível ({e.http_status}); "
                f"buscando {len(album_ids)} álbuns um a um"
            )
            return [sp.album(album_id) for album_id in album_ids]
        return [album for album in response.get('albums', []) if album]
