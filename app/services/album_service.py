from typing import List, Optional
from app.extensions import cache, db
from flask import current_app
from app.schemas import AlbumBase, AlbumCuration, AlbumFull, AlbumSummary, TrackBase
from spotipy.exceptions import SpotifyException
from app.services.artist_service import ArtistService
from app.services.curation_service import CurationService
from app.services.spotify_service import SpotifyService
from app.services.spotify_sync_service import SpotifySyncService, artist_refs
from app.models import Album, AlbumReview, AlbumTrack, CustomAlbum
from app.exceptions import BusinessRuleError, SpotifyAPIError, ResourceNotFoundError
from app.utils import is_canonical_album, is_track_skippable, clean_album_title

class AlbumService:

    @staticmethod
    def search_albums(user, query: str) -> List[AlbumBase]:
        """
        Busca álbuns, aplica o Regex de limpeza e verifica o veredito da comunidade.
        """
        albums = AlbumService._search_albums_cached(str(user.id), query)
        return AlbumService._apply_community_verdict(albums)

    @staticmethod
    def _apply_community_verdict(albums: list) -> list:
        """
        Aplica os votos da curadoria sobre o is_canonical de catálogo.
        Fica fora das funções cacheadas para um voto valer na hora.
        """
        overrides = CurationService.get_community_overrides([album.id for album in albums])
        return [
            album.model_copy(update={'is_canonical': overrides.get(album.id, album.is_canonical)})
            for album in albums
        ]

    @staticmethod
    @cache.memoize(timeout=3600)
    def _search_albums_cached(user_id: str, query: str) -> List[AlbumBase]:
        sp = SpotifyService.get_client_by_user_id(user_id)
        try:
            results = sp.search(q=query, type='album', limit=10)

            albums_list = []
            for item in results['albums']['items']:
                if item.get('album_type') == 'compilation':
                    continue

                raw_name = item['name']
                albums_list.append(AlbumBase(
                    id=item['id'],
                    name=raw_name,
                    clean_name=clean_album_title(raw_name),
                    artist=", ".join([artist['name'] for artist in item['artists']]),
                    cover_url=item['images'][0]['url'] if item['images'] else None,
                    spotify_artist_id=item['artists'][0]['id'] if item.get('artists') else None,
                    artists=artist_refs(item),
                    release_date=item['release_date'],
                    is_canonical=is_canonical_album(raw_name)
                ))

            return albums_list

        except SpotifyException as e:
            raise SpotifyAPIError(f"Erro na busca de álbuns: {e.msg}")

    @staticmethod
    def get_album_details(user, album_id: str) -> Optional[AlbumFull]:
        """
        Busca detalhes de um album e sugere quais faixas devem ser ignoradas.
        """
        if album_id.startswith('custom:'):
            from app.services.custom_album_service import CustomAlbumService
            return CustomAlbumService.get_custom_album(album_id)

        album = AlbumService._get_album_details_cached(str(user.id), album_id)
        curation = AlbumService.get_curation(user.id, album_id)
        if not curation:
            return AlbumService._apply_community_verdict([album])[0]
        return album.model_copy(update={'is_canonical': curation.is_canonical, 'curation': curation})

    @staticmethod
    def get_curation(user_id, album_id: str) -> Optional[AlbumCuration]:
        """Situação do álbum na platina do artista e o voto do usuário. None se o álbum não está no banco."""
        album = Album.query.filter_by(spotify_album_id=album_id).first()
        if not album:
            return None

        override = CurationService.get_community_overrides([album_id]).get(album_id)
        return AlbumCuration(
            is_canonical=bool(album.is_canonical) if override is None else override,
            counts_for_platinum=ArtistService.counts_for_platinum(album),
            **CurationService.get_votes(user_id, album_id)
        )

    @staticmethod
    def curate(user, album_id: str, is_canonical: Optional[bool]) -> AlbumCuration:
        """
        Registra, troca ou (com None) retira o voto do usuário e reavalia as medalhas de todos
        que o artista do álbum afeta.
        """
        if album_id.startswith('custom:'):
            raise BusinessRuleError("Álbum que não está no Spotify não conta para a platina, então não tem votação.")
        if not Album.query.filter_by(spotify_album_id=album_id).first():
            raise ResourceNotFoundError("Álbum")

        if is_canonical is None:
            CurationService.remove_vote(user.id, album_id)
        else:
            CurationService.register_vote(user.id, album_id, is_canonical)

        # O voto já foi salvo: uma falha daqui para a frente só vai para o log
        try:
            ArtistService.refresh_artist_medals(album_id)
        except Exception as e:
            db.session.rollback()
            current_app.logger.warning(f"[curation_medals] falha ao reavaliar as platinas de {album_id}: {e!r}")

        return AlbumService.get_curation(user.id, album_id)

    @staticmethod
    def get_album_summary(album_id: str) -> Optional[AlbumSummary]:
        """
        Resumo do álbum só com o que está no banco: serve também para quem não fez login.
        None se o álbum não estiver nele.
        """
        if album_id.startswith('custom:'):
            from app.services.custom_album_service import CustomAlbumService
            try:
                album = CustomAlbumService.get_custom_album(album_id)
            except ResourceNotFoundError:
                return None
            return AlbumSummary(id=album.id, name=album.name, artist=album.artist, cover_url=album.cover_url)

        album = Album.query.filter_by(spotify_album_id=album_id).first()
        if not album:
            return None
        return AlbumSummary(
            id=album.spotify_album_id,
            name=album.name,
            artist=album.artist_name,
            cover_url=album.cover_url,
            spotify_artist_id=album.artist_spotify_id,
            artists=album.artist_list,
            release_date=album.release_date
        )

    @staticmethod
    def get_public_summaries(album_ids: list) -> dict:
        """
        {id: AlbumSummary} para as listas da comunidade, com os mesmos dados que a página do álbum
        mostra ao visitante: o cadastro ou, sem ele, a review pública mais antiga.
        """
        catalog = Album.query.filter(Album.spotify_album_id.in_(album_ids)).all()
        custom = CustomAlbum.query.filter(
            db.func.concat('custom:', CustomAlbum.id).in_(album_ids)
        ).all() if any(album_id.startswith('custom:') for album_id in album_ids) else []
        summaries = {
            album.spotify_album_id: AlbumSummary(
                id=album.spotify_album_id, name=album.name, artist=album.artist_name, cover_url=album.cover_url
            ) for album in [*catalog, *custom]
        }

        missing = [album_id for album_id in album_ids if album_id not in summaries]
        reviews = AlbumReview.query.filter(
            AlbumReview.spotify_album_id.in_(missing), AlbumReview.is_private == False
        ).distinct(AlbumReview.spotify_album_id).order_by(
            AlbumReview.spotify_album_id, AlbumReview.created_at, AlbumReview.id
        ).all() if missing else []
        for review in reviews:
            summaries[review.spotify_album_id] = AlbumSummary(
                id=review.spotify_album_id, name=review.album_name,
                artist=review.artist_name, cover_url=review.cover_url
            )

        return summaries

    @staticmethod
    # Enquanto faltarem os artistas, não guarda: a próxima leitura tenta buscá-los de novo
    @cache.memoize(timeout=604800, response_filter=lambda album: album.artists or not album.spotify_artist_id)
    def _get_album_details_cached(user_id: str, album_id: str) -> AlbumFull:
        sp = SpotifyService.get_client_by_user_id(user_id)
        try:
            # Lê do banco; só vai ao Spotify se o álbum faltar ou estiver desatualizado
            album = SpotifySyncService.sync_album(album_id, sp)
            db.session.commit()

            tracks_db = AlbumTrack.query.filter_by(
                album_spotify_id=album_id
            ).order_by(AlbumTrack.disc_number, AlbumTrack.track_number).all()

            return AlbumFull(
                id=album.spotify_album_id,
                name=album.name,
                clean_name=album.clean_name,
                artist=album.artist_name,
                cover_url=album.cover_url,
                spotify_artist_id=album.artist_spotify_id,
                artists=album.artist_list,
                release_date=album.release_date,
                total_tracks=album.total_tracks,
                is_canonical=album.is_canonical,
                tracks=[
                    TrackBase(
                        id=t.spotify_track_id,
                        name=t.name,
                        disc_number=t.disc_number,
                        track_number=t.track_number,
                        duration_ms=t.duration_ms,
                        preview_url=t.preview_url,
                        suggested_ignore=is_track_skippable(t.name)
                    ) for t in tracks_db
                ]
            )

        except SpotifyException as e:
            if e.http_status == 404:
                raise ResourceNotFoundError("Álbum")
            raise SpotifyAPIError(f"Erro ao detalhar álbum {album_id}: {e.msg}")
