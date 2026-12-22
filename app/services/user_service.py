from typing import List, Optional
from app.extensions import db
from sqlalchemy import or_
from app.models import User, UserPlatinum
from app.schemas import UserPublic, UserProfile,PlatinumTrophyOutput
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
        
        # Query Híbrida:
        # 1. display_name CONTÉM o termo (case insensitive)
        # 2. OU spotify_id É IGUAL ao termo
        users = User.query.filter(
            or_(
                User.display_name.ilike(f'%{term}%'),
                User.spotify_id == term
            )
        ).limit(20).all()

        return [UserPublic.model_validate(user) for user in users]

    @staticmethod
    def get_user_profile(user_uuid: str) -> Optional[UserProfile]:
        """
        Busca um usuário específico pelo UUID.
        Retorna um objeto Pydantic UserProfile ou None.
        """
        user = db.session.get(User, user_uuid)
        
        if not user:
            return None
            
        return UserProfile.model_validate(user)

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
