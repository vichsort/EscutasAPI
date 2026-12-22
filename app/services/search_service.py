from flask import current_app
from pydantic import ValidationError
from app.extensions import cache, db
from app.services.spotify_service import SpotifyService
from app.schemas import SearchResult
from app.models import AlbumReview
from app.constants import SPOTIFY_SEARCH_MAX_LIMIT
import sqlalchemy as sa

class SearchService:

    @staticmethod
    def quick_search(query: str, user_id, limit_per_type: int = 3) -> list[SearchResult]:
        """
        Realiza uma busca combinada no Spotify e retorna uma lista
        padronizada de SearchResult.
        """
        if not query or len(query) < 2:
            return []

        # Busca no Spotify (Artistas, Álbuns e Faixas de uma vez só)
        # O limit é aplicado a CADA tipo. Em Development Mode o máximo é 10 (fev/2026).
        spotify_limit = max(1, min(limit_per_type, SPOTIFY_SEARCH_MAX_LIMIT))
        try:
            search_data = SearchService._spotify_search(query, spotify_limit)
        except Exception as e:
            # Falha no Spotify: a busca segue só com o que é nosso (reviews)
            current_app.logger.warning(f"[quick_search] falha no Spotify para q={query!r}: {e!r}")
            search_data = {}

        results = []
        SearchService._collect(search_data, 'artists', SearchService._artist_result, results)
        SearchService._collect(search_data, 'albums', SearchService._album_result, results)
        SearchService._collect(search_data, 'tracks', SearchService._track_result, results)

        # também pode mencionar reviews específicas:
        try:
            reviews = db.session.execute(
               sa.select(AlbumReview).where(
                   AlbumReview.album_name.ilike(f'%{query}%'),
                   # Privada só aparece para o dono. Fica fora do cache, que é compartilhado entre usuários
                   sa.or_(AlbumReview.is_private == False, AlbumReview.user_id == user_id),
               ).limit(limit_per_type)
            ).scalars().all()
            for r in reviews:
               results.append(SearchResult(id=str(r.id), name=r.album_name, type='REVIEW', subtitle="Reviews da Comunidade"))
        except Exception as e:
            db.session.rollback()
            current_app.logger.warning(f"[quick_search] falha ao buscar reviews para q={query!r}: {e!r}")

        return results

    @staticmethod
    @cache.memoize(timeout=300)
    def _spotify_search(query: str, limit: int) -> dict:
        """
        Só a resposta bruta do Spotify vai para o cache, e só quando dá certo:
        se a chamada levantar exceção, o memoize não guarda nada e a próxima busca tenta de novo.
        """
        sp = SpotifyService.get_client(user=None)
        if not sp:
            raise RuntimeError("Cliente Spotify indisponível.")
        return sp.search(q=query, type='artist,album,track', limit=limit)

    @staticmethod
    def _collect(search_data: dict, key: str, build, results: list) -> None:
        """Monta cada item isoladamente: um item fora do formato é descartado sem levar os outros junto."""
        items = (search_data.get(key) or {}).get('items') or []
        for item in items:
            try:
                results.append(build(item))
            except (KeyError, IndexError, TypeError, ValidationError) as e:
                current_app.logger.warning(f"[quick_search] item de '{key}' ignorado (formato inesperado): {e!r}")

    @staticmethod
    def _artist_result(item: dict) -> SearchResult:
        return SearchResult(
            id=item['id'],
            name=item['name'],
            type='ARTIST',
            image_url=item['images'][0]['url'] if item['images'] else None,
            subtitle="Artista"
        )

    @staticmethod
    def _album_result(item: dict) -> SearchResult:
        return SearchResult(
            id=item['id'],
            name=item['name'],
            type='ALBUM',
            spotify_artist_id=item['artists'][0]['id'] if item['artists'] else None,
            image_url=item['images'][0]['url'] if item['images'] else None,
            subtitle=item['artists'][0]['name'] if item['artists'] else "Álbum"
        )

    @staticmethod
    def _track_result(item: dict) -> SearchResult:
        return SearchResult(
            id=item['id'],
            name=item['name'],
            type='TRACK',
            spotify_album_id=item['album']['id'],
            spotify_artist_id=item['artists'][0]['id'] if item['artists'] else None,
            image_url=item['album']['images'][0]['url'] if item['album']['images'] else None,
            subtitle=f"Música de {item['artists'][0]['name']}"
        )
