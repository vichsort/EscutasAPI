from typing import List, Optional
from app.extensions import db
from sqlalchemy import or_
from app.models import User, UserPlatinum
from app.schemas import UserPublic, UserProfile, UserSettingsOutput, UserSettingsUpdate, PlatinumTrophyOutput
from app.services.artist_service import ArtistService

class UserService:
    
    @staticmethod
    def search_users(query_str: str) -> List[UserPublic]:
        """
        Busca usuários por Nome (parcial) ou Spotify ID (exato).
        Retorna uma lista de objetos Pydantic UserPublic.
        """
        if not query_str:
            return []
            
        # Limpa espaços extras
        term = query_str.strip()
        if not term:
            return []
        
        # Query Híbrida:
        # 1. display_name CONTÉM o termo (case insensitive; % e _ são texto comum)
        # 2. OU spotify_id É IGUAL ao termo
        users = User.query.filter(
            or_(
                User.display_name.icontains(term, autoescape=True),
                User.spotify_id == term
            )
        ).order_by(User.display_name, User.id).limit(20).all()

        return [UserPublic.model_validate(user) for user in users]

    @staticmethod
    def get_user_profile(user_uuid: str, request_user_id: Optional[str] = None) -> Optional[UserProfile]:
        """
        Busca um usuário específico pelo UUID. Para quem não é o dono, as contagens e os
        ranks consideram só reviews públicas, posts publicados e o que foi comentado e votado neles.
        Retorna um objeto Pydantic UserProfile ou None.
        """
        user = db.session.get(User, user_uuid)
        
        if not user:
            return None
            
        profile = UserProfile.model_validate(user)
        if str(request_user_id) == str(user.id):
            return profile

        review_count, post_count = user.public_review_count, user.public_blog_post_count
        comment_count, vote_count = user.public_comment_count, user.public_vote_count
        return profile.model_copy(update={
            'review_count': review_count,
            'blog_post_count': post_count,
            'comment_count': comment_count,
            'vote_count': vote_count,
            'ranks': user.ranks_for(review_count, post_count, comment_count, vote_count),
        })

    @staticmethod
    def update_settings(user: User, data: UserSettingsUpdate) -> UserSettingsOutput:
        """Altera só as preferências enviadas."""
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(user, field, value)
        db.session.commit()
        return UserSettingsOutput.model_validate(user)

    @staticmethod
    def get_user_platinums(user_id) -> list:
        """
        Busca dados de platina do usuário.
        Retorna total para platina, quanto foi completo e a porcentagem expressa,
        com a mesma regra da página do artista.
        """
        trophies = UserPlatinum.query.filter_by(user_id=user_id).order_by(UserPlatinum.achieved_at.desc()).all()
        stats_per_artist = ArtistService.get_progress_stats(user_id, [t.spotify_artist_id for t in trophies])
        # Sem álbum no banco não há o que calcular: vale a medalha já conquistada
        no_albums = {'total_required': 0, 'completed_count': 0, 'percentage': 100, 'is_platinum': True}

        return [
            PlatinumTrophyOutput.model_validate(t)
            .model_copy(update=stats_per_artist.get(t.spotify_artist_id, no_albums))
            .model_dump(mode='json')
            for t in trophies
        ]
