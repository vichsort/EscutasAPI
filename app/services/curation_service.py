from sqlalchemy.dialects.postgresql import insert
from app.extensions import db
from app.models import AlbumCurationVote
from app.constants import CURATION_THRESHOLD

class CurationService:

    @staticmethod
    def register_vote(user_id, spotify_album_id: str, is_canonical: bool):
        """
        Registra ou atualiza o voto de um usuário.
        """
        # Num comando só: dois cliques seguidos não esbarram na regra de um voto por pessoa
        db.session.execute(
            insert(AlbumCurationVote)
            .values(user_id=user_id, spotify_album_id=spotify_album_id, is_canonical=is_canonical)
            .on_conflict_do_update(constraint='uix_user_album_vote', set_={'is_canonical': is_canonical})
        )
        db.session.commit()

    @staticmethod
    def remove_vote(user_id, spotify_album_id: str):
        """Retira o voto do usuário, se houver."""
        AlbumCurationVote.query.filter_by(user_id=user_id, spotify_album_id=spotify_album_id).delete()
        db.session.commit()

    @staticmethod
    def get_votes(user_id, spotify_album_id: str) -> dict:
        """Voto do usuário (None se não votou) e o total de cada lado."""
        votes = AlbumCurationVote.query.filter_by(spotify_album_id=spotify_album_id).all()
        votes_for = sum(vote.is_canonical for vote in votes)
        return {
            "my_vote": next((vote.is_canonical for vote in votes if str(vote.user_id) == str(user_id)), None),
            "votes_for": votes_for,
            "votes_against": len(votes) - votes_for
        }

    @staticmethod
    def get_community_overrides(spotify_ids: list) -> dict:
        """
        Recebe uma lista de IDs do Spotify.
        Retorna um dicionário com a decisão da comunidade caso o threshold tenha sido atingido.
        Ex: {'id_do_album': False} -> A comunidade votou que NÃO é canônico.
        """
        if not spotify_ids:
            return {}

        # Busca todos os votos para esses álbuns
        votes = AlbumCurationVote.query.filter(
            AlbumCurationVote.spotify_album_id.in_(spotify_ids)
        ).all()

        # Conta os votos: True = +1 (A favor), False = -1 (Contra)
        vote_counts = {}
        for v in votes:
            if v.spotify_album_id not in vote_counts:
                vote_counts[v.spotify_album_id] = 0
            
            vote_counts[v.spotify_album_id] += 1 if v.is_canonical else -1

        # Verifica quem atingiu o Threshold
        overrides = {}
        for album_id, net_votes in vote_counts.items():
            if net_votes >= CURATION_THRESHOLD:
                overrides[album_id] = True  # Comunidade decidiu FORÇAR como Platina
            elif net_votes <= -CURATION_THRESHOLD:
                overrides[album_id] = False # Comunidade decidiu REMOVER da Platina
                
        return overrides