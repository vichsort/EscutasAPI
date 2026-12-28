from datetime import datetime, timezone
from flask import current_app
from sqlalchemy.orm import selectinload
from app.extensions import db
from app.exceptions import AuthenticationError, BusinessRuleError
from app.models import (
    AlbumCurationVote, AlbumReview, BlogPost, BlogPostMention, Comment, CustomAlbum, CustomAlbumTrack,
    MonthlyMeta, MonthlyWrapped, TierPlaylist, TrackReview, User, UserPlatinum, Vote
)
from app.schemas import AccountOutput, UserSettings
from app.serialization import iso_utc
from app.services.artist_service import ArtistService
from app.services.explore_service import ExploreService
from app.services.interaction_service import InteractionService
from app.services.review_service import REVIEWS_CACHE
from app.utils.cache_util import bump_user_cache_version

class AccountService:

    @staticmethod
    def update_display_name(user: User, name) -> AccountOutput:
        """Nome já limpo por AccountUpdate; None volta ao do Spotify."""
        user.custom_display_name = name
        db.session.commit()
        AccountService._clear_caches(user.id)
        return AccountOutput.model_validate(user)

    @staticmethod
    def _clear_caches(user_id):
        """As listas de reviews e o explorar guardam o nome do autor."""
        bump_user_cache_version(user_id, REVIEWS_CACHE)
        ExploreService.invalidate_public_reviews()

    # - - - Exportar - - -

    @staticmethod
    def export_data(user: User) -> dict:
        """
        Tudo o que o usuário guardou, inclusive o privado e os rascunhos. Os campos são escolhidos
        um a um: coluna nova não entra sozinha, e os tokens nunca entram.
        """
        def own(model, *order):
            return model.query.filter_by(user_id=user.id).order_by(*order)

        return {
            "exported_at": iso_utc(datetime.now(timezone.utc)),
            "profile": {
                **_fields(user, 'id', 'spotify_id', 'display_name', 'custom_display_name', 'spotify_display_name',
                          'avatar_url', 'created_at', 'longest_streak'),
                "current_streak": user.live_streak,
            },
            "settings": UserSettings.model_validate(user).model_dump(mode='json'),
            "reviews": [
                {
                    **_fields(review, 'id', 'spotify_album_id', 'album_name', 'artist_name', 'cover_url',
                              'artist_genres', 'review_text', 'average_score', 'tier', 'rating_mode',
                              'is_private', 'created_at'),
                    "tracks": [
                        _fields(track, 'spotify_track_id', 'track_name', 'disc_number', 'track_number',
                                'score', 'is_ignored')
                        for track in review.tracks
                    ],
                }
                for review in own(AlbumReview, AlbumReview.created_at).options(selectinload(AlbumReview.tracks))
            ],
            "posts": [
                {
                    **_fields(post, 'id', 'title', 'slug', 'summary', 'content', 'cover_image_url', 'status',
                              'created_at', 'updated_at', 'published_at'),
                    "mentions": [
                        _fields(mention, 'target_type', 'target_id', 'target_name', 'spotify_album_id')
                        for mention in post.mentions
                    ],
                }
                for post in own(BlogPost, BlogPost.created_at).options(selectinload(BlogPost.mentions))
            ],
            "comments": [
                _fields(comment, 'id', 'target_type', 'target_id', 'content', 'created_at')
                for comment in own(Comment, Comment.created_at)
            ],
            "votes": [
                _fields(vote, 'target_type', 'target_id', 'value', 'created_at')
                for vote in own(Vote, Vote.created_at)
            ],
            "curation_votes": [
                _fields(vote, 'spotify_album_id', 'is_canonical', 'created_at')
                for vote in own(AlbumCurationVote, AlbumCurationVote.created_at)
            ],
            "platinums": [
                _fields(medal, 'spotify_artist_id', 'artist_name', 'achieved_at')
                for medal in own(UserPlatinum, UserPlatinum.achieved_at)
            ],
            "monthly_titles": [
                _fields(meta, 'year', 'month', 'title')
                for meta in own(MonthlyMeta, MonthlyMeta.year, MonthlyMeta.month)
            ],
            "wrappeds": [
                _fields(wrapped, 'year', 'month', 'playlist_url', 'generated_at')
                for wrapped in own(MonthlyWrapped, MonthlyWrapped.year, MonthlyWrapped.month)
            ],
            "tier_playlists": [
                _fields(playlist, 'tier', 'period', 'name', 'playlist_url', 'generated_at')
                for playlist in own(TierPlaylist, TierPlaylist.period, TierPlaylist.tier)
            ],
            "custom_albums": [
                {
                    **_fields(album, 'spotify_album_id', 'name', 'artist_name', 'cover_url', 'created_at'),
                    "tracks": [
                        _fields(track, 'name', 'track_number', 'duration_ms')
                        for track in sorted(album.tracks, key=lambda track: track.track_number)
                    ],
                }
                for album in own(CustomAlbum, CustomAlbum.created_at).options(selectinload(CustomAlbum.tracks))
            ],
        }

    # - - - Excluir - - -

    @staticmethod
    def delete_account(user: User, confirmation: str):
        """
        Apaga a conta e tudo o que é dela em uma transação só. As playlists criadas ficam no
        Spotify. Review de outra pessoa sobre um álbum customizado dela continua: guarda os próprios
        dados do álbum e não tem chave para ele.
        """
        user_id = user.id
        # Trava a conta: uma review ou um post que chegue agora espera e falha pela chave estrangeira
        user = User.query.filter_by(id=user_id).with_for_update().populate_existing().first()
        if not user:
            raise AuthenticationError("Esta conta já foi excluída.")
        if ' '.join(confirmation.split()) != user.delete_confirmation:
            db.session.rollback()
            raise BusinessRuleError("O nome digitado não confere. Nada foi apagado.")

        def ids(model):
            return db.select(model.id).where(model.user_id == user_id)

        def delete(model, condition):
            db.session.execute(db.delete(model).where(condition).execution_options(synchronize_session=False))

        voted_albums = db.session.scalars(
            db.select(AlbumCurationVote.spotify_album_id).where(AlbumCurationVote.user_id == user_id)
        ).all()

        # Comentários e votos não têm chave para o conteúdo: saem antes dele
        InteractionService.delete_for_targets('REVIEW', ids(AlbumReview))
        InteractionService.delete_for_targets('POST', ids(BlogPost))
        InteractionService.delete_for_targets('COMMENT', ids(Comment))

        delete(TrackReview, TrackReview.album_review_id.in_(ids(AlbumReview)))
        delete(BlogPostMention, BlogPostMention.post_id.in_(ids(BlogPost)))
        delete(CustomAlbumTrack, CustomAlbumTrack.custom_album_id.in_(ids(CustomAlbum)))
        for model in (Vote, Comment, AlbumReview, BlogPost, AlbumCurationVote, UserPlatinum,
                      MonthlyMeta, MonthlyWrapped, TierPlaylist, CustomAlbum):
            delete(model, model.user_id == user_id)
        delete(User, User.id == user_id)

        db.session.commit()
        AccountService._clear_caches(user_id)

        # Sem os votos de curadoria dela, muda o que conta para a platina dos outros
        for album_id in voted_albums:
            try:
                ArtistService.refresh_artist_medals(album_id)
            except Exception as e:
                db.session.rollback()
                current_app.logger.warning(f"[delete_account] falha ao reavaliar as platinas de {album_id}: {e!r}")


def _fields(obj, *names) -> dict:
    """Só os campos pedidos, prontos para o JSON."""
    def ready(value):
        if isinstance(value, datetime):
            return iso_utc(value)
        return value

    return {name: ready(getattr(obj, name)) for name in names}
