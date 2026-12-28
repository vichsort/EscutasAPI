import random
from app.constants import DUEL_MAX_ROUNDS
from app.schemas import ScoreDuelRound
from app.services.compatibility_service import CompatibilityService

class DuelService:

    @staticmethod
    def get_score_rounds(user_id, other_id) -> list[ScoreDuelRound]:
        """Uma partida do x1 de notas: álbuns sorteados entre os que os dois avaliaram."""
        pairs = CompatibilityService.common_reviews(user_id, other_id)
        # Com uma casa, como aparecem na tela: 8.01 e 8.0 são notas iguais
        return [
            ScoreDuelRound(
                album_name=mine.album_name,
                artist_name=mine.artist_name,
                cover_url=mine.cover_url,
                my_score=round(mine.average_score, 1),
                their_score=round(theirs.average_score, 1)
            )
            for mine, theirs in random.sample(pairs, min(len(pairs), DUEL_MAX_ROUNDS))
        ]
