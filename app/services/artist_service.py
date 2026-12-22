from typing import Optional
from app.extensions import cache, db
from app.services.curation_service import CurationService
from app.services.spotify_service import SpotifyService
from app.services.spotify_sync_service import SpotifySyncService
from app.models import AlbumReview, UserPlatinum, Artist, Album
from app.utils import clean_album_title
from app.exceptions import SpotifyAPIError, ResourceNotFoundError
from app.constants import SPOTIFY_SEARCH_MAX_LIMIT
from spotipy.exceptions import SpotifyException

class ArtistService:

    @staticmethod
    def search_artists(user, query: str, limit=10) -> list:
        """
        Busca artistas no Spotify.
        """
        limit = max(1, min(limit, SPOTIFY_SEARCH_MAX_LIMIT))
        user_id = str(user.id) if user else None
        return ArtistService._search_artists_cached(user_id, query, limit)

    @staticmethod
    @cache.memoize(timeout=3600)
    def _search_artists_cached(user_id: Optional[str], query: str, limit: int) -> list:
        sp = SpotifyService.get_client_by_user_id(user_id)
        try:
            results = sp.search(q=query, type='artist', limit=limit)
            artists = []

            for item in results['artists']['items']:
                # Salva artista no banco (aproveita gêneros enquanto API retorna)
                existing = Artist.query.filter_by(spotify_artist_id=item['id']).first()
                if not existing:
                    new_artist = Artist(
                        spotify_artist_id=item['id'],
                        name=item['name'],
                        image_url=item['images'][0]['url'] if item['images'] else None,
                        genres=item.get('genres', []) or []
                    )
                    db.session.add(new_artist)

                artists.append({
                    "id": item['id'],
                    "name": item['name'],
                    "image_url": item['images'][0]['url'] if item['images'] else None,
                    "genres": item.get('genres', [])
                })

            db.session.commit()
            return artists

        except SpotifyException as e:
            raise SpotifyAPIError(f"Erro na busca de artistas: {e.msg}")

    @staticmethod
    def get_platinum_progress(user, artist_id: str):
        """
        Calcula o progresso de Platina de um usuário para um artista específico.
        Também é usado pra construir a página do artista com todas as informações de discografia e progresso.
        """
        if not artist_id:
            raise ResourceNotFoundError("Artista")

        # Só a discografia (catálogo) vem do cache. Votos da curadoria e reviews do usuário são
        # lidos do banco a cada chamada, então o progresso nunca fica desatualizado.
        discography = ArtistService._get_discography_cached(str(user.id), artist_id)
        result = ArtistService._build_platinum_progress(user, discography)

        ArtistService._handle_platinum_medal(user, artist_id, result)

        return result

    @staticmethod
    @cache.memoize(timeout=3600)
    def _get_discography_cached(user_id: str, artist_id: str) -> dict:
        """Artista e álbuns do banco, sincronizados com o Spotify quando necessário."""
        sp = SpotifyService.get_client_by_user_id(user_id)
        try:
            # Sincroniza artista e discografia (respeita needs_sync — só vai ao Spotify se necessário)
            artist = SpotifySyncService.sync_artist_discography(artist_id, sp)
        except SpotifyException as e:
            if e.http_status == 404:
                raise ResourceNotFoundError("Artista")
            raise SpotifyAPIError(f"Erro ao buscar artista no Spotify: {e.msg}")

        albums_db = Album.query.filter_by(artist_spotify_id=artist_id).all()
        return {
            "artist": {
                "id": artist_id,
                "name": artist.name,
                "image_url": artist.image_url,
                "genres": artist.genres or []
            },
            "albums": [ArtistService._album_data(album) for album in albums_db]
        }

    @staticmethod
    def _album_data(album) -> dict:
        return {
            "id": album.spotify_album_id,
            "clean_name": album.clean_name or clean_album_title(album.name),
            "cover_url": album.cover_url,
            "release_date": album.release_date,
            "is_canonical": album.is_canonical
        }

    @staticmethod
    def _required_albums(albums: list, community_overrides: dict) -> dict:
        """Agrupa as edições pelo clean_name e devolve só os discos que contam para a platina."""
        canonical_discography = {}

        for album in albums:
            clean_name = album["clean_name"]
            is_canonical = community_overrides.get(album["id"], album["is_canonical"])

            if clean_name not in canonical_discography:
                canonical_discography[clean_name] = {
                    "clean_name": clean_name,
                    "cover_url": album["cover_url"],
                    "release_date": album["release_date"],
                    "is_canonical": is_canonical,
                    "versions": [album["id"]]
                }
            else:
                canonical_discography[clean_name]["versions"].append(album["id"])
                if is_canonical:
                    canonical_discography[clean_name]["is_canonical"] = True

        return {
            name: data for name, data in canonical_discography.items()
            if data["is_canonical"]
        }

    @staticmethod
    def _reviewed_album_ids(user_id, album_ids: list) -> set:
        """IDs dos álbuns da lista que o usuário já avaliou."""
        rows = db.session.query(AlbumReview.spotify_album_id).filter(
            AlbumReview.user_id == user_id,
            AlbumReview.spotify_album_id.in_(album_ids)
        ).distinct()
        return {album_id for (album_id,) in rows}

    @staticmethod
    def _is_completed(data: dict, reviewed_ids: set) -> bool:
        """Avaliar qualquer edição completa o disco."""
        return any(vid in reviewed_ids for vid in data["versions"])

    @staticmethod
    def _progress_stats(required_albums: dict, reviewed_ids: set) -> dict:
        total_required = len(required_albums)
        completed_count = sum(
            ArtistService._is_completed(data, reviewed_ids) for data in required_albums.values()
        )
        return {
            "total_required": total_required,
            "completed_count": completed_count,
            "percentage": round((completed_count / total_required) * 100) if total_required > 0 else 0,
            "is_platinum": total_required > 0 and completed_count == total_required
        }

    @staticmethod
    def get_progress_stats(user_id, artist_ids: list) -> dict:
        """
        Progresso do usuário em vários artistas, em lote e só com dados do banco (sem Spotify).
        Mesma regra da página do artista. Artista sem álbum no banco fica fora do resultado.
        """
        albums_per_artist = {}
        for album in Album.query.filter(Album.artist_spotify_id.in_(artist_ids)).all():
            albums_per_artist.setdefault(album.artist_spotify_id, []).append(ArtistService._album_data(album))

        album_ids = [a["id"] for albums in albums_per_artist.values() for a in albums]
        community_overrides = CurationService.get_community_overrides(album_ids)
        reviewed_ids = ArtistService._reviewed_album_ids(user_id, album_ids)

        return {
            artist_id: ArtistService._progress_stats(
                ArtistService._required_albums(albums, community_overrides), reviewed_ids
            )
            for artist_id, albums in albums_per_artist.items()
        }

    @staticmethod
    def _build_platinum_progress(user, discography: dict) -> dict:
        """Cruza a discografia com os votos da comunidade e as reviews do usuário."""
        album_ids = [a["id"] for a in discography["albums"]]
        required_albums = ArtistService._required_albums(
            discography["albums"], CurationService.get_community_overrides(album_ids)
        )
        reviewed_ids = ArtistService._reviewed_album_ids(user.id, album_ids)

        progress_list = []

        for clean_name, data in required_albums.items():
            progress_list.append({
                "spotify_album_id": data["versions"][0],
                "clean_name": clean_name,
                "cover_url": data["cover_url"],
                "release_date": data["release_date"][:4],
                "is_completed": ArtistService._is_completed(data, reviewed_ids)
            })

        progress_list.sort(key=lambda x: x['release_date'], reverse=True)

        return {
            "artist": discography["artist"],
            "stats": ArtistService._progress_stats(required_albums, reviewed_ids),
            "discography": progress_list
        }

    @staticmethod
    def refresh_platinum_medal(user, spotify_album_id: str):
        """
        Reavalia a medalha do artista do álbum depois que uma review é criada ou apagada.
        Usa só o banco; sem a discografia completa sincronizada não dá para afirmar nada.
        """
        artist = Artist.query.join(Album, Album.artist_spotify_id == Artist.spotify_artist_id)\
            .filter(Album.spotify_album_id == spotify_album_id).first()
        if not artist or not artist.discography_synced_at:
            return

        artist_id = artist.spotify_artist_id
        ArtistService._handle_platinum_medal(user, artist_id, {
            "artist": {"name": artist.name, "image_url": artist.image_url},
            "stats": ArtistService.get_progress_stats(user.id, [artist_id])[artist_id]
        })

    @staticmethod
    def _handle_platinum_medal(user, artist_id: str, result: dict):
        is_platinum = result['stats']['is_platinum']
        artist = result['artist']

        existing_plat = UserPlatinum.query.filter_by(
            user_id=user.id,
            spotify_artist_id=artist_id
        ).first()

        if is_platinum and not existing_plat:
            db.session.add(UserPlatinum(
                user_id=user.id,
                spotify_artist_id=artist_id,
                artist_name=artist['name'],
                artist_image_url=artist['image_url']
            ))
            db.session.commit()
        elif not is_platinum and existing_plat:
            db.session.delete(existing_plat)
            db.session.commit()