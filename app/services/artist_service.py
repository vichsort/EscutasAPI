from typing import Optional
from sqlalchemy.dialects.postgresql import insert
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

        # Tudo é lido do banco a cada chamada, como em refresh_platinum_medal: com uma lista de
        # álbuns antiga, uma apagaria a medalha que a outra acabou de dar.
        discography = ArtistService._get_discography(str(user.id), artist_id)
        result = ArtistService._build_platinum_progress(user, discography)

        ArtistService._handle_platinum_medal(user, artist_id, result)

        return result

    @staticmethod
    def get_full_discography(user, artist_id: str) -> dict:
        """
        Tudo o que o artista lançou (álbuns, singles, EPs, ao vivo e coletâneas), do mais novo para o
        mais antigo. Cada edição é um item. É canônico exatamente o que conta na página do artista.
        """
        user_id = str(user.id)
        discography = ArtistService._get_discography(user_id, artist_id)
        required = ArtistService._required_albums(
            discography["albums"],
            CurationService.get_community_overrides([a["id"] for a in discography["albums"]])
        )
        canonical_ids = {vid for data in required.values() for vid in data["versions"]}

        releases = {r["id"]: r for r in ArtistService._fetch_releases_cached(user_id, artist_id)}
        # Um canônico que o Spotify deixou de listar continua na página do artista, então fica aqui também
        for album in discography["albums"]:
            if album["id"] in canonical_ids:
                releases.setdefault(album["id"], album)

        reviewed_ids = ArtistService._reviewed_album_ids(user.id, list(releases))
        return {
            "artist": discography["artist"],
            "discography": [
                {
                    "spotify_album_id": release["id"],
                    "name": release["name"],
                    "cover_url": release["cover_url"],
                    "is_canonical": release["id"] in canonical_ids,
                    "is_completed": release["id"] in reviewed_ids
                }
                for release in sorted(releases.values(), key=lambda r: r["release_date"] or "", reverse=True)
            ]
        }

    @staticmethod
    @cache.memoize(timeout=3600)
    def _fetch_releases_cached(user_id: str, artist_id: str) -> list:
        """Só o catálogo do Spotify: reviews e votos ficam fora do cache para valerem na hora."""
        sp = SpotifyService.get_client_by_user_id(user_id)
        try:
            items = SpotifySyncService.fetch_artist_albums(artist_id, sp, 'album,single,compilation')
        except SpotifyException as e:
            raise SpotifyAPIError(f"Erro ao buscar discografia no Spotify: {e.msg}")
        return [
            {
                "id": item["id"],
                "name": item["name"],
                "cover_url": item["images"][0]["url"] if item.get("images") else None,
                "release_date": item.get("release_date")
            }
            for item in items
        ]

    @staticmethod
    def _get_discography(user_id: str, artist_id: str) -> dict:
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
            "name": album.name,
            "clean_name": album.clean_name or clean_album_title(album.name),
            "cover_url": album.cover_url,
            "release_date": album.release_date,
            "is_canonical": album.is_canonical
        }

    @staticmethod
    def _required_albums(albums: list, community_overrides: dict) -> dict:
        """
        Agrupa as edições canônicas pelo clean_name: são os discos que contam para a platina.
        Um single ou ao vivo de mesmo nome fica de fora, e avaliá-lo não conclui o disco.
        """
        required = {}

        for album in albums:
            if not community_overrides.get(album["id"], album["is_canonical"]):
                continue
            clean_name = album["clean_name"]
            if clean_name not in required:
                required[clean_name] = {
                    "clean_name": clean_name,
                    "cover_url": album["cover_url"],
                    "release_date": album["release_date"],
                    "versions": []
                }
            required[clean_name]["versions"].append(album["id"])

        return required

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
        """Avaliar qualquer edição canônica completa o disco."""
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
    def _required_per_artist(artist_ids: list) -> dict:
        """Os discos que contam para a platina de cada artista, em lote. Artista sem álbum no banco fica fora."""
        albums_per_artist = {}
        for album in Album.query.filter(Album.artist_spotify_id.in_(artist_ids)).all():
            albums_per_artist.setdefault(album.artist_spotify_id, []).append(ArtistService._album_data(album))

        community_overrides = CurationService.get_community_overrides(
            [a["id"] for albums in albums_per_artist.values() for a in albums]
        )
        return {
            artist_id: ArtistService._required_albums(albums, community_overrides)
            for artist_id, albums in albums_per_artist.items()
        }

    @staticmethod
    def get_required_album_ids(artist_ids: list) -> dict:
        """IDs de todas as edições que contam para a platina de cada artista."""
        return {
            artist_id: {vid for data in required.values() for vid in data["versions"]}
            for artist_id, required in ArtistService._required_per_artist(artist_ids).items()
        }

    @staticmethod
    def get_progress_stats(user_id, artist_ids: list) -> dict:
        """
        Progresso do usuário em vários artistas, em lote e só com dados do banco (sem Spotify).
        Mesma regra da página do artista. Artista sem álbum no banco fica fora do resultado.
        """
        required_per_artist = ArtistService._required_per_artist(artist_ids)
        reviewed_ids = ArtistService._reviewed_album_ids(user_id, [
            vid for required in required_per_artist.values() for data in required.values() for vid in data["versions"]
        ])

        return {
            artist_id: ArtistService._progress_stats(required, reviewed_ids)
            for artist_id, required in required_per_artist.items()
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
    def _required_from_db(artist_id: str) -> dict:
        """Os discos que contam para a platina do artista, com os votos de agora."""
        albums = [ArtistService._album_data(a) for a in Album.query.filter_by(artist_spotify_id=artist_id)]
        return ArtistService._required_albums(
            albums, CurationService.get_community_overrides([a["id"] for a in albums])
        )

    @staticmethod
    def counts_for_platinum(album) -> bool:
        """Se o disco conta para a platina do artista, por esta edição ou por outra."""
        if not album.artist_spotify_id:
            return False
        required = ArtistService._required_from_db(album.artist_spotify_id)
        return ArtistService._album_data(album)["clean_name"] in required

    @staticmethod
    def refresh_artist_medals(spotify_album_id: str):
        """
        Reavalia as medalhas de todos no artista do álbum, depois que um voto muda o que conta.
        Em lote e só com o banco, com a mesma regra de refresh_platinum_medal. Quem continua
        platinado não é tocado, e a data da conquista fica.
        """
        # A trava põe em fila os votos simultâneos no mesmo artista: o último lê os votos de todos
        artist = Artist.query.join(Album, Album.artist_spotify_id == Artist.spotify_artist_id)\
            .filter(Album.spotify_album_id == spotify_album_id)\
            .with_for_update(key_share=True, of=Artist).first()
        if not artist or not artist.discography_synced_at:
            db.session.commit()  # solta a trava
            return

        artist_id = artist.spotify_artist_id
        required = ArtistService._required_from_db(artist_id)
        reviewed_per_user = {}
        rows = db.session.query(AlbumReview.user_id, AlbumReview.spotify_album_id).filter(
            AlbumReview.spotify_album_id.in_([vid for data in required.values() for vid in data["versions"]])
        ).distinct()
        for user_id, album_id in rows:
            reviewed_per_user.setdefault(user_id, set()).add(album_id)

        deserving = {
            user_id for user_id, reviewed_ids in reviewed_per_user.items()
            if ArtistService._progress_stats(required, reviewed_ids)["is_platinum"]
        }
        holders = {
            user_id for (user_id,) in
            db.session.query(UserPlatinum.user_id).filter(UserPlatinum.spotify_artist_id == artist_id)
        }

        if lost := holders - deserving:
            UserPlatinum.query.filter(
                UserPlatinum.spotify_artist_id == artist_id, UserPlatinum.user_id.in_(lost)
            ).delete(synchronize_session=False)
        if earned := deserving - holders:
            # Sem erro se a pessoa ganhar a medalha neste instante, ao publicar uma review
            db.session.execute(insert(UserPlatinum).on_conflict_do_nothing().values([
                {
                    "user_id": user_id, "spotify_artist_id": artist_id,
                    "artist_name": artist.name, "artist_image_url": artist.image_url
                } for user_id in earned
            ]))
        db.session.commit()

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