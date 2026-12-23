from datetime import datetime, timedelta, timezone
from sqlalchemy import func, desc
from sqlalchemy.orm import joinedload
from app.extensions import db, cache
from app.models import AlbumReview, User
from app.constants import HALL_OF_FAME_MIN_REVIEWS, TRENDING_DAYS_LIMIT
from app.schemas import ReviewSummary
from app.services.album_service import AlbumService
from app.utils import community_average, get_community_bubble

class ExploreService:

    @staticmethod
    def invalidate_public_reviews() -> None:
        """
        Limpa as leituras globais que dependem de reviews públicas. Chamar depois do commit
        sempre que uma review pública é criada, muda ou deixa de ser pública: a página do álbum
        não tem cache, e a nota dele aqui precisa ser a mesma.
        """
        for leitura in (
            ExploreService.get_trending_albums,
            ExploreService.get_hall_of_fame,
            ExploreService.get_global_feed,
            ExploreService.get_top_reviewers,
        ):
            cache.delete_memoized(leitura)

    @staticmethod
    def _ranked_albums(rows) -> list:
        """
        Monta os itens a partir de (id, quantidade, média). As consultas agrupam só pelo id: nome,
        artista e capa podem mudar de uma review para outra, e o álbum sairia repetido.
        """
        albums = AlbumService.get_public_summaries([row.spotify_album_id for row in rows])
        return [
            {
                "spotify_album_id": row.spotify_album_id,
                "name": albums[row.spotify_album_id].name,
                "artist": albums[row.spotify_album_id].artist,
                "cover_url": albums[row.spotify_album_id].cover_url,
                "review_count": row.review_count,
                "average_score": float(row.average_score or 0)
            }
            # Fica de fora o álbum cuja última review pública sumiu entre as duas consultas
            for row in rows if row.spotify_album_id in albums
        ]

    @staticmethod
    @cache.memoize(timeout=300)
    def get_trending_albums(limit=10) -> list:
        """
        Retorna os álbuns com mais reviews públicas nos últimos X dias.
        A contagem é só desses dias; a média é a do álbum, de todas as reviews públicas.
        """
        days_ago = datetime.now(timezone.utc) - timedelta(days=TRENDING_DAYS_LIMIT)
        recent_count = func.count(AlbumReview.id).filter(AlbumReview.created_at >= days_ago)

        rows = db.session.query(
            AlbumReview.spotify_album_id,
            recent_count.label('review_count'),
            community_average().label('average_score')
        ).filter(AlbumReview.is_private == False)\
            .group_by(AlbumReview.spotify_album_id)\
            .having(recent_count > 0)\
            .order_by(desc('review_count'), desc('average_score'), AlbumReview.spotify_album_id)\
            .limit(limit).all()

        return ExploreService._ranked_albums(rows)

    @staticmethod
    @cache.memoize(timeout=600)
    def get_hall_of_fame(limit=10) -> list:
        """
        Retorna os álbuns com a maior média de notas de todos os tempos.
        Exige um número mínimo de reviews para evitar que um álbum com 1 review nota 10 ganhe.
        """
        rows = db.session.query(
            AlbumReview.spotify_album_id,
            func.count(AlbumReview.id).label('review_count'),
            community_average().label('average_score')
        ).filter(AlbumReview.is_private == False)\
            .group_by(AlbumReview.spotify_album_id)\
            .having(func.count(AlbumReview.id) >= HALL_OF_FAME_MIN_REVIEWS)\
            .order_by(desc('average_score'), desc('review_count'), AlbumReview.spotify_album_id)\
            .limit(limit).all()

        return ExploreService._ranked_albums(rows)

    @staticmethod
    @cache.memoize(timeout=300)
    def get_global_feed(limit=20) -> list:
        """
        Retorna as reviews públicas mais recentes feitas por qualquer usuário na plataforma.
        """
        reviews = AlbumReview.query.options(joinedload(AlbumReview.user))\
            .filter_by(is_private=False)\
            .order_by(AlbumReview.created_at.desc(), AlbumReview.id)\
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
        ).order_by(desc('review_count'), User.id).limit(limit).all()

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
        rows = get_community_bubble(user_id, db.session, limit)
        albums = AlbumService.get_public_summaries([album_id for album_id, _ in rows])

        return [
            {
                "id": album_id,
                "name": albums[album_id].name,
                "artist": albums[album_id].artist,
                "cover_url": albums[album_id].cover_url,
                "reason": f"Aclamado por {fans} {'pessoa' if fans == 1 else 'pessoas'} na comunidade"
            }
            for album_id, fans in rows if album_id in albums
        ]
