import uuid
from datetime import timedelta, timezone
from flask import current_app
from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload
from app.schemas import AlbumSummary, ReviewSummary
from app.extensions import db, cache
from app.models import AlbumReview, AlbumTrack, Artist, TrackReview
from app.models.album import single_artist
from app.exceptions import BusinessRuleError, ResourceNotFoundError
from app.services.spotify_service import SpotifyService
from app.services.spotify_sync_service import SpotifySyncService
from app.services.stats_service import StatsService
from app.services.album_service import AlbumService
from app.services.artist_service import ArtistService
from app.services.explore_service import ExploreService
from app.services.interaction_service import InteractionService
from app.utils.cache_util import get_user_cache_version, bump_user_cache_version
from app.utils import community_average
from app.utils.date_util import in_brasilia_days, in_brasilia_month, to_brasilia

# Namespace da versão de cache das leituras que mudam quando o usuário escreve uma review
REVIEWS_CACHE = 'reviews'

class ReviewService:
    @staticmethod
    def create_review(user, payload):
        """Cria uma review de álbum (Os dados já chegaram mastigados e validados pelo Pydantic!)."""
        album_data = payload.get('album', {})
        tracks_data = payload.get('tracks', [])
        
        # Pydantic já transformou isso num objeto datetime UTC!
        final_created_at = ReviewService._free_instant(user.id, payload.get('listened_date'))

        spotify_id = album_data.get('id')
        final_album_name = album_data.get('name')
        final_artist_name = album_data.get('artist')
        final_cover_url = album_data.get('cover_url')

        final_album_id = spotify_id if spotify_id else f"custom:{uuid.uuid4()}"
        is_custom = final_album_id.startswith('custom:')

        # Antes de abrir a review na sessão: o sync faz rollback quando falha
        artist_spotify_id, final_genres = None, []
        artist_id = album_data.get('artist_id')
        if artist_id and not is_custom:
            artist_spotify_id, final_genres = ReviewService._resolve_artist(user, artist_id)

        # Criando o registro pai
        review = AlbumReview(
            user_id=user.id,
            spotify_album_id=final_album_id,
            album_name=final_album_name,
            artist_name=final_artist_name,
            cover_url=final_cover_url,
            review_text=payload.get('review_text'),
            created_at=final_created_at,
            is_private=payload.get('is_private', False),
            rating_mode=payload.get('rating_mode', 'numeric'),
            artist_genres=final_genres,
            artist_spotify_id=artist_spotify_id
        )
        
        db.session.add(review)
        db.session.flush()

        disc_numbers = ReviewService._disc_numbers(final_album_id)

        # O Pydantic já validou que as notas são floats válidos e que pelo menos 1 faixa foi avaliada!
        for track in tracks_data:
            track_review = TrackReview(
                album_review_id=review.id,
                spotify_track_id=track.get('id'),
                track_name=track.get('name'),
                disc_number=1 if is_custom else disc_numbers.get(track.get('id')),
                track_number=track.get('track_number'),
                score=track.get('userScore'), # Se for ignorada, será None automaticamente
                is_ignored=track.get('is_ignored', False)
            )
            db.session.add(track_review)

        review.update_stats()
        db.session.commit()
        bump_user_cache_version(user.id, REVIEWS_CACHE)
        if not review.is_private:
            ExploreService.invalidate_public_reviews()

        StatsService.calculate_and_update_streak(user.id)
        ReviewService._refresh_medal(user, final_album_id)

        return review

    @staticmethod
    def _free_instant(user_id, instant):
        """
        O instante em UTC, como o banco grava, ou o primeiro segundo livre depois dele. Os dias
        escolhidos sem horário são gravados ao meio-dia: sem isto, as reviews de um mesmo dia
        empatariam e sairiam em qualquer ordem.
        """
        instant = instant.astimezone(timezone.utc).replace(tzinfo=None)
        taken = {created_at for created_at, in db.session.query(AlbumReview.created_at).filter(
            AlbumReview.user_id == user_id,
            AlbumReview.created_at >= instant,
            AlbumReview.created_at < instant + timedelta(hours=1)
        )}
        while instant in taken:
            instant += timedelta(seconds=1)
        return instant

    @staticmethod
    def _disc_numbers(album_id):
        """{id da faixa no Spotify: disco}, pelo álbum sincronizado: o front não precisa mandar o disco."""
        rows = db.session.query(AlbumTrack.spotify_track_id, AlbumTrack.disc_number)\
            .filter(AlbumTrack.album_spotify_id == album_id)
        return {track_id: disc_number for track_id, disc_number in rows}

    @staticmethod
    def _refresh_medal(user, album_id):
        """A medalha é complementar: a review já foi salva ou apagada, e uma falha aqui só vai para o log."""
        try:
            ArtistService.refresh_platinum_medal(user, album_id)
        except Exception as e:
            db.session.rollback()
            current_app.logger.warning(f"[review_medal] falha ao reavaliar a platina de {album_id}: {e!r}")

    @staticmethod
    def _resolve_artist(user, artist_id):
        """
        Devolve (id para a FK artist_spotify_id, gêneros), com no máximo uma chamada ao Spotify.
        O artista é complementar: nenhuma falha aqui impede a review. Sem linha em artists, o id é None.
        """
        artist = Artist.query.filter_by(spotify_artist_id=artist_id).first()
        if artist and (artist.genres or not artist.needs_sync()):
            return artist_id, artist.genres or []

        genres = []
        try:
            data = SpotifyService.get_client(user).artist(artist_id)
            genres = data.get('genres') or []
            SpotifySyncService.sync_artist(artist_id, data=data)
            return artist_id, genres
        except Exception as e:
            db.session.rollback()
            current_app.logger.warning(f"[review_artist] falha ao sincronizar {artist_id}: {e!r}")

        exists = Artist.query.filter_by(spotify_artist_id=artist_id).first() is not None
        return (artist_id if exists else None), genres

    @staticmethod
    def update_review(user, review_id, payload):
        """
        Atualiza uma review existente.
        Espera-se que o 'payload' já tenha sido validado por um schema (ex: ReviewUpdate).
        """
        review = AlbumReview.query.filter_by(id=review_id, user_id=user.id).first()
        if not review:
            raise ResourceNotFoundError("Review não encontrada ou você não tem permissão para alterá-la.")

        # Confere todas as faixas antes de alterar qualquer campo
        tracks_data = payload.get('tracks') or []
        tracks_by_id = {str(track.id): track for track in review.tracks}
        if any(track_data['id'] not in tracks_by_id for track_data in tracks_data):
            raise BusinessRuleError("Uma das faixas enviadas não pertence a esta review.")

        was_public = not review.is_private

        # No mesmo dia nada muda, e o horário original continua
        new_date = payload.get('listened_date')
        is_new_day = bool(new_date) and to_brasilia(new_date).date() != to_brasilia(review.created_at).date()
        if is_new_day:
            review.created_at = ReviewService._free_instant(user.id, new_date)

        # Atualiza campos básicos
        if 'review_text' in payload:
            review.review_text = payload['review_text']
            
        if 'is_private' in payload:
            review.is_private = payload['is_private']

        if 'rating_mode' in payload:
            review.rating_mode = payload['rating_mode']

        # Atualiza as faixas se foram enviadas
        if tracks_data:
            for track_data in tracks_data:
                track_review = tracks_by_id[track_data['id']]
                track_review.is_ignored = track_data.get('is_ignored', track_review.is_ignored)

                # O dict.get mantém a nota antiga se o usuário não enviou
                if not track_review.is_ignored:
                    track_review.score = track_data.get('userScore', track_review.score)
                else:
                    track_review.score = None # Se ignorou agora, a nota evapora

            rated_tracks = [track for track in review.tracks if not track.is_ignored]

            if not rated_tracks:
                db.session.rollback()
                raise BusinessRuleError("Você não pode ignorar todas as faixas do álbum. Pelo menos uma deve ser avaliada.")

            if any(track.score is None for track in rated_tracks):
                db.session.rollback()
                raise BusinessRuleError("Toda faixa que não foi ignorada precisa de uma nota.")

            # Recalcula a nota média e o tier do álbum baseado nas novas notas
            review.update_stats()

        db.session.commit()
        bump_user_cache_version(user.id, REVIEWS_CACHE)
        if was_public or not review.is_private:
            ExploreService.invalidate_public_reviews()
        if is_new_day:
            StatsService.calculate_and_update_streak(user.id)

        return review

    @staticmethod
    def delete_review(user, review_id):
        """
        Deleta uma review do usuário e recalcula as estatísticas.
        """
        review = AlbumReview.query.filter_by(id=review_id, user_id=user.id).first()
        if not review:
            raise ResourceNotFoundError("Review não encontrada ou você não tem permissão para apagá-la.")

        was_public = not review.is_private
        album_id = review.spotify_album_id

        InteractionService.delete_for_target('REVIEW', review.id)
        db.session.delete(review)
        db.session.commit()
        bump_user_cache_version(user.id, REVIEWS_CACHE)
        if was_public:
            ExploreService.invalidate_public_reviews()

        StatsService.calculate_and_update_streak(user.id)
        ReviewService._refresh_medal(user, album_id)

        return True

    @staticmethod
    def get_calendar_data(user_id, month, year, request_user_id=None):
        """Retorna reviews agrupadas por dia (de Brasília) para o calendário (Já formatadas para JSON)."""
        version = get_user_cache_version(user_id, REVIEWS_CACHE)
        return ReviewService._get_calendar_cached(user_id, month, year, request_user_id, version)

    @staticmethod
    @cache.memoize(timeout=120)
    def _get_calendar_cached(user_id, month, year, request_user_id, version):
        # Constrói a Base da Busca
        query = AlbumReview.query.filter(
            AlbumReview.user_id == user_id,
            in_brasilia_month(AlbumReview.created_at, month, year)
        )

        # Aplica o Filtro de Privacidade se for um visitante
        if str(request_user_id) != str(user_id):
            query = query.filter(AlbumReview.is_private == False)
        
        # Executa a busca
        reviews = query.order_by(AlbumReview.created_at, AlbumReview.id).all()
        
        calendar = {}
        for review in reviews:
            day = str(to_brasilia(review.created_at).day)
            if day not in calendar:
                calendar[day] = []
            
            calendar[day].append(ReviewSummary.model_validate(review).model_dump(mode='json'))
            
        return calendar

    @staticmethod
    def get_reviews(user_id, page=1, per_page=10, filters=None, request_user_id=None):
        """Retorna reviews paginadas para o histórico com filtros opcionais (Já formatadas)."""
        filters_tuple = tuple(sorted(filters.items())) if filters else None
        version = get_user_cache_version(user_id, REVIEWS_CACHE)
        return ReviewService._get_reviews_cached(user_id, page, per_page, filters_tuple, request_user_id, version)

    @staticmethod
    @cache.memoize(timeout=120)
    def _get_reviews_cached(user_id, page, per_page, filters_tuple, request_user_id, version):
        filters = dict(filters_tuple) if filters_tuple else {}

        query = AlbumReview.query.filter_by(user_id=user_id)

        if str(request_user_id) != str(user_id):
            query = query.filter_by(is_private=False)
        elif filters.get('is_private') is not None:
            query = query.filter_by(is_private=filters['is_private'])

        query = query.filter(
            in_brasilia_days(AlbumReview.created_at, filters.get('start_date'), filters.get('end_date'))
        )

        if filters.get('tier'):
            query = query.filter(AlbumReview.tier == filters['tier'])
        if filters.get('search'):
            # autoescape: '%' e '_' digitados são texto, e não curingas
            query = query.filter(
                AlbumReview.album_name.icontains(filters['search'], autoescape=True) |
                AlbumReview.artist_name.icontains(filters['search'], autoescape=True)
            )

        sort_column = {
            'created_at': AlbumReview.created_at,
            'average_score': AlbumReview.average_score,
        }[filters.get('sort_by', 'created_at')]
        sort = sort_column.asc() if filters.get('sort_order') == 'asc' else sort_column.desc()

        # Desempate até o id, para a paginação não repetir nem pular item
        pagination = query.order_by(sort, AlbumReview.created_at.desc(), AlbumReview.id)\
            .paginate(page=page, per_page=per_page, error_out=False)

        return {
            "items": [ReviewSummary.model_validate(item).model_dump(mode='json') for item in pagination.items],
            "page": pagination.page,
            "per_page": pagination.per_page,
            "total": pagination.total,
            "pages": pagination.pages,
            "has_next": pagination.has_next,
            "has_prev": pagination.has_prev
        }

    @staticmethod
    def get_album_reviews(album_id, page=1, per_page=20, viewer_id=None):
        """
        Reviews de um álbum para a página dele: as públicas e, antes delas, as do próprio usuário,
        inclusive as privadas. Devolve (paginação, meta com o resumo do álbum e a média da comunidade).
        Sem cache: a review que vira privada some na hora.
        """
        is_visible = AlbumReview.is_private == False
        order = [AlbumReview.created_at.desc(), AlbumReview.id]
        if viewer_id:
            is_own = AlbumReview.user_id == viewer_id
            is_visible = or_(is_visible, is_own)
            order.insert(0, is_own.desc())

        visible = AlbumReview.query.filter(AlbumReview.spotify_album_id == album_id, is_visible)
        album = AlbumService.get_album_summary(album_id) or ReviewService._album_from_review(visible)
        # Do Spotify pode ser um álbum que ninguém avaliou; o customizado só existe aqui
        if not album and album_id.startswith('custom:'):
            raise ResourceNotFoundError("Álbum customizado")

        pagination = visible.options(joinedload(AlbumReview.user)).order_by(*order)\
            .paginate(page=page, per_page=per_page, error_out=False)

        return {
            "items": [ReviewSummary.model_validate(item).model_dump(mode='json') for item in pagination.items],
            "page": pagination.page,
            "per_page": pagination.per_page,
            "total": pagination.total,
            "pages": pagination.pages,
            "has_next": pagination.has_next,
            "has_prev": pagination.has_prev
        }, {
            "album": album.model_dump(mode='json') if album else None,
            "community": ReviewService._community_score(album_id)
        }

    @staticmethod
    def _album_from_review(visible_reviews):
        """Resumo do álbum que não está no banco, pela review mais antiga que o usuário pode ver."""
        review = visible_reviews.order_by(AlbumReview.created_at, AlbumReview.id).first()
        return review and AlbumSummary(
            id=review.spotify_album_id,
            name=review.album_name,
            artist=review.artist_name,
            cover_url=review.cover_url,
            spotify_artist_id=review.artist_spotify_id,
            artists=single_artist(review.artist_spotify_id, review.artist_name)
        )

    @staticmethod
    def _community_score(album_id):
        """Só as reviews públicas, para todos verem a mesma média. Sem nenhuma, a média é None."""
        average, count = db.session.query(community_average(), func.count(AlbumReview.id))\
            .filter(AlbumReview.spotify_album_id == album_id, AlbumReview.is_private == False).one()
        return {"average_score": None if average is None else float(average), "review_count": count}
