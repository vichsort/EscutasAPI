from datetime import datetime, timedelta, timezone
from sqlalchemy import func, desc
from sqlalchemy.orm import joinedload
from app.extensions import db, cache
from app.models import AlbumReview, User
from app.constants import HALL_OF_FAME_MIN_REVIEWS, TRENDING_DAYS_LIMIT
from app.schemas import ReviewSummary
from app.utils import get_community_bubble

class ExploreService:

    @staticmethod
    def invalidate_public_reviews() -> None:
        """
        Limpa as leituras globais que dependem de reviews públicas. Chamar depois do commit
        quando uma review pública vira privada ou é apagada.
        """
        for leitura in (
            ExploreService.get_trending_albums,
            ExploreService.get_hall_of_fame,
            ExploreService.get_global_feed,
            ExploreService.get_top_reviewers,
        ):
            cache.delete_memoized(leitura)

    @staticmethod
    @cache.memoize(timeout=300) 
    def get_trending_albums(limit=10) -> list:
        """
        Retorna os álbuns com mais reviews públicas nos últimos X dias.
        """
        days_ago = datetime.now(timezone.utc) - timedelta(days=TRENDING_DAYS_LIMIT)

        trending_query = db.session.query(
            AlbumReview.spotify_album_id,
            AlbumReview.album_name,
            AlbumReview.artist_name,
            AlbumReview.cover_url,
            func.count(AlbumReview.id).label('review_count'),
            func.avg(AlbumReview.average_score).label('average_score')
        ).filter(
            AlbumReview.is_private == False,
            AlbumReview.created_at >= days_ago
        ).group_by(
            AlbumReview.spotify_album_id,
            AlbumReview.album_name,
            AlbumReview.artist_name,
            AlbumReview.cover_url
        ).order_by(desc('review_count')).limit(limit).all()

        return [
            {
                "spotify_album_id": row.spotify_album_id,
                "name": row.album_name,
                "artist": row.artist_name,
                "cover_url": row.cover_url,
                "review_count": row.review_count,
                "average_score": round(row.average_score, 2) if row.average_score else 0.0
            } for row in trending_query
        ]

    @staticmethod
    @cache.memoize(timeout=600)
    def get_hall_of_fame(limit=10) -> list:
        """
        Retorna os álbuns com a maior média de notas de todos os tempos.
        Exige um número mínimo de reviews para evitar que um álbum com 1 review nota 10 ganhe.
        """
        fame_query = db.session.query(
            AlbumReview.spotify_album_id,
            AlbumReview.album_name,
            AlbumReview.artist_name,
            AlbumReview.cover_url,
            func.count(AlbumReview.id).label('review_count'),
            func.avg(AlbumReview.average_score).label('average_score')
        ).filter(
            AlbumReview.is_private == False
        ).group_by(
            AlbumReview.spotify_album_id,
            AlbumReview.album_name,
            AlbumReview.artist_name,
            AlbumReview.cover_url
        ).having(
            func.count(AlbumReview.id) >= HALL_OF_FAME_MIN_REVIEWS
        ).order_by(desc('average_score'), desc('review_count')).limit(limit).all()

        return [
            {
                "spotify_album_id": row.spotify_album_id,
                "name": row.album_name,
                "artist": row.artist_name,
                "cover_url": row.cover_url,
                "review_count": row.review_count,
                "average_score": round(row.average_score, 2) if row.average_score else 0.0
            } for row in fame_query
        ]

    @staticmethod
    @cache.memoize(timeout=300)
    def get_global_feed(limit=20) -> list:
        """
        Retorna as reviews públicas mais recentes feitas por qualquer usuário na plataforma.
        """
        reviews = AlbumReview.query.options(joinedload(AlbumReview.user))\
            .filter_by(is_private=False)\
            .order_by(AlbumReview.created_at.desc())\
            .limit(limit).all()
        
        return [ReviewSummary.model_validate(r).model_dump(mode='json') for r in reviews]

    @staticmethod
    @cache.memoize(timeout=300)
    def get_top_reviewers(limit=5) -> list:
        """
        Retorna os usuários que mais fizeram reviews públicas nos últimos X dias.
        """
        days_ago = datetime.now(timezone.utc) - timedelta(days=TRENDING_DAYS_LIMIT)

        top_users_query = db.session.query(
            User.id,
            User.display_name,
            User.avatar_url,
            func.count(AlbumReview.id).label('review_count')
        ).join(
            AlbumReview, User.id == AlbumReview.user_id
        ).filter(
            AlbumReview.is_private == False,
            AlbumReview.created_at >= days_ago
        ).group_by(
            User.id,
            User.display_name,
            User.avatar_url
        ).order_by(desc('review_count')).limit(limit).all()

        return [
            {
                "user_id": str(row.id),
                "display_name": row.display_name,
                "avatar_url": row.avatar_url,
                "review_count": row.review_count
            } for row in top_users_query
        ]

    @staticmethod
    def get_community_bubble(user_id: str, limit: int = 5) -> list:
        """
        Álbuns aclamados pela comunidade (Tier S) que o usuário ainda não avaliou.
        """
        results = get_community_bubble(user_id, db.session, limit)

        return [
            {
                "id": row.spotify_album_id,
                "name": row.album_name,
                "artist": row.artist_name,
                "cover_url": row.cover_url,
                "reason": f"Aclamado por {row.total_votes} pessoas na comunidade"
            }
            for row in results
        ]