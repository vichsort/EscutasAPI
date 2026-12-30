import random
from app.constants import DUEL_MAX_ROUNDS
from app.extensions import db
from app.models import Album, AlbumReview, Artist
from app.schemas import PlatinumDuelRound, ScoreDuelRound
from app.services.artist_service import ArtistService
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

    @staticmethod
    def get_platinum_rounds(user_id, other_id) -> list[PlatinumDuelRound]:
        """Uma partida do x1 de platinas: artistas sorteados entre os que os dois começaram a platinar."""
        artists = DuelService._common_artists(user_id, other_id)
        artists = random.sample(artists, min(len(artists), DUEL_MAX_ROUNDS))

        artist_ids = [artist.spotify_artist_id for artist in artists]
        mine = ArtistService.get_progress_stats(user_id, artist_ids)
        theirs = ArtistService.get_progress_stats(other_id, artist_ids)
        return [
            PlatinumDuelRound(
                artist_name=artist.name,
                artist_image_url=artist.image_url,
                total_required=mine[artist.spotify_artist_id]["total_required"],
                my_completed=mine[artist.spotify_artist_id]["completed_count"],
                their_completed=theirs[artist.spotify_artist_id]["completed_count"]
            )
            for artist in artists
        ]

    @staticmethod
    def _common_artists(user_id, other_id) -> list[Artist]:
        """
        Artistas em que cada um tem review pública de algum disco que conta para a platina. As privadas
        contam no progresso, mas não fazem o artista entrar. Sem a discografia sincronizada, o total
        de discos pode estar incompleto, e o artista fica de fora.
        """
        rows = db.session.query(AlbumReview.user_id, AlbumReview.spotify_album_id, Album.artist_spotify_id)\
            .join(Album, Album.spotify_album_id == AlbumReview.spotify_album_id)\
            .join(Artist, Artist.spotify_artist_id == Album.artist_spotify_id)\
            .filter(
                AlbumReview.user_id.in_([user_id, other_id]),
                AlbumReview.is_private == False,
                Artist.discography_synced_at.isnot(None)
            ).distinct()

        reviewed = {}  # artista -> pessoa -> álbuns avaliados
        for reviewer_id, album_id, artist_id in rows:
            reviewed.setdefault(artist_id, {}).setdefault(reviewer_id, set()).add(album_id)

        in_common = {artist_id: people for artist_id, people in reviewed.items() if len(people) == 2}
        required_ids = ArtistService.get_required_album_ids(list(in_common))
        common_ids = [
            artist_id for artist_id, people in in_common.items()
            if all(album_ids & required_ids[artist_id] for album_ids in people.values())
        ]
        return Artist.query.filter(Artist.spotify_artist_id.in_(common_ids)).all()
