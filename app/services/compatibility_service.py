from math import fsum
from typing import Optional
from app.constants import COMPATIBILITY_CLOSE_DIFF, COMPATIBILITY_ZERO_DIFF
from app.extensions import db
from app.models import Album, AlbumReview
from app.schemas import ClosestAlbum, CompatibilityOutput
from app.utils import clean_album_title

class CompatibilityService:

    @staticmethod
    def get_compatibility(user_id, other_id) -> Optional[CompatibilityOutput]:
        """O quanto as notas de duas pessoas se parecem, ou None se não há álbum em comum."""
        pairs = CompatibilityService.common_reviews(user_id, other_id)
        if not pairs:
            return None

        # fsum não depende da ordem dos álbuns, que é outra para cada um dos dois
        average_diff = fsum(CompatibilityService._diff(pair) for pair in pairs) / len(pairs)
        return CompatibilityOutput(
            percentage=round(max(0, 1 - average_diff / COMPATIBILITY_ZERO_DIFF) * 100),
            common_albums=len(pairs),
            closest=CompatibilityService._closest(pairs)
        )

    @staticmethod
    def common_reviews(user_id, other_id) -> list:
        """
        Pares (review de user_id, review de other_id) dos álbuns que os dois avaliaram. Só as
        públicas, para os dois verem o mesmo resultado, e a mais recente de cada um por álbum.
        """
        mine = CompatibilityService._latest_reviews(user_id)
        theirs = CompatibilityService._latest_reviews(other_id)
        return [(review, theirs[key]) for key, review in mine.items() if key in theirs]

    @staticmethod
    def _latest_reviews(user_id) -> dict:
        rows = db.session.query(AlbumReview, Album)\
            .outerjoin(Album, Album.spotify_album_id == AlbumReview.spotify_album_id)\
            .filter(
                AlbumReview.user_id == user_id,
                AlbumReview.is_private == False,
                AlbumReview.average_score.isnot(None)
            ).order_by(AlbumReview.created_at.desc(), AlbumReview.id)

        latest = {}
        for review, album in rows:
            latest.setdefault(CompatibilityService._album_key(review, album), review)
        return latest

    @staticmethod
    def _album_key(review, album):
        """
        As edições de um álbum de estúdio são o mesmo álbum, como na platina. Ao vivo, single e
        coletânea só são iguais pelo id: o título limpo de "X (Live)" também é "X".
        """
        if album and album.is_canonical and album.artist_spotify_id:
            return album.artist_spotify_id, album.clean_name or clean_album_title(album.name)
        return review.spotify_album_id

    @staticmethod
    def _diff(pair) -> float:
        """Com uma casa, como as notas: 9.2 - 8.2 passaria de 1 em ponto flutuante."""
        mine, theirs = pair
        return round(abs(mine.average_score - theirs.average_score), 1)

    @staticmethod
    def _closest(pairs: list) -> Optional[ClosestAlbum]:
        """O que une os dois: a menor diferença e, no empate, o álbum de que os dois mais gostaram."""
        pair = min(pairs, key=lambda pair: (
            CompatibilityService._diff(pair),
            -round(pair[0].average_score + pair[1].average_score, 1),
            -pair[1].created_at.timestamp()
        ))
        if CompatibilityService._diff(pair) > COMPATIBILITY_CLOSE_DIFF:
            return None

        mine, theirs = pair
        return ClosestAlbum(
            review_id=theirs.id,
            album_name=theirs.album_name,
            cover_url=theirs.cover_url,
            my_score=mine.average_score,
            their_score=theirs.average_score
        )
