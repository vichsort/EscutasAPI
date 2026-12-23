import hashlib
import json
from datetime import datetime, timedelta, timezone
from flask import current_app
from requests.exceptions import RequestException
from sqlalchemy import or_, update
from sqlalchemy.dialects.postgresql import insert
from spotipy.exceptions import SpotifyBaseException
from app.extensions import db
from app.models import BlogPost, BlogPostMention, MonthlyWrapped, User
from app.utils import get_monthly_summary, generate_monthly_post_content, sanitize_post_html, sync_post_mentions
from app.utils.date_util import now_brasilia
from app.services.spotify_service import SpotifyService
from app.services.blog_service import BlogService
from app.schemas import PostCreate, WrappedOutput, WrappedResult
from app.exceptions import BusinessRuleError, ConflictError
from app.constants import MESES

POST_ACTIONS = ('CREATED', 'UPDATED', 'KEPT')

# Se o processo cair no meio, o mês volta a poder ser gerado depois disto
GENERATION_TIMEOUT = timedelta(minutes=5)

def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

def _post_hash(title, summary, content, cover_image_url) -> str:
    return hashlib.sha256(json.dumps([title, summary, content, cover_image_url]).encode()).hexdigest()

class WrappedService:
    """
    O Maestro. 
    Coordena a extração de dados, a API do Spotify e a criação do rascunho no Blog.
    """

    @staticmethod
    def get_wrapped(user_id, month: int, year: int) -> WrappedOutput:
        record = MonthlyWrapped.query.filter_by(user_id=user_id, month=month, year=year).first()
        if not record:
            return WrappedOutput(month=month, year=year)
        return WrappedOutput(**WrappedService._describe(record))

    @staticmethod
    def generate_wrapped(user_id, month: int, year: int) -> WrappedResult:
        user = db.session.get(User, user_id)
        if not user:
            raise BusinessRuleError("Usuário não encontrado.")

        nome_mes = f"{MESES[month]} de {year}"
        hoje = now_brasilia()
        if (year, month) > (hoje.year, hoje.month):
            raise BusinessRuleError(f"{nome_mes} ainda não começou.")

        stats = get_monthly_summary(user_id, month, year, db.session)
        problem = None
        if not stats:
            problem = f"Você não tem reviews públicas em {nome_mes}. As privadas ficam fora do Wrapped."
        elif stats['best_review'].average_score is None:
            problem = f"Nenhuma das suas reviews públicas de {nome_mes} tem nota."
        if problem:
            # A playlist de uma geração anterior é pública: o que deixou de ser público sai dela mesmo assim
            public_ids = stats['playlist_track_ids'] if stats else []
            if not WrappedService._remove_hidden_tracks(user, month, year, nome_mes, public_ids):
                problem += (" O Spotify falhou, e as faixas das que deixaram de ser públicas ainda estão na playlist."
                            " Tente de novo.")
            raise BusinessRuleError(problem)

        # Se o Spotify estiver recusando tudo, para aqui, antes de criar qualquer coisa
        best_album = WrappedService._best_album(stats['best_review'])

        started_at = WrappedService._start(user_id, month, year)
        try:
            record = MonthlyWrapped.query.filter_by(user_id=user_id, month=month, year=year)\
                .populate_existing().one()

            WrappedService._sync_playlist(user, record, nome_mes, stats['playlist_track_ids'])
            post_action = WrappedService._save_post(record, stats, best_album, (year, month) == (hoje.year, hoje.month))

            return WrappedResult(
                **{**WrappedService._describe(record), 'is_generating': False}, post_action=post_action
            )
        finally:
            WrappedService._finish(user_id, month, year, started_at)

    # - - - Uma geração por vez - - -
    # A trava é uma coluna, e não um lock do Postgres: ele teria de segurar uma transação (ou a
    # conexão, o que o PgBouncer não garante) durante as chamadas ao Spotify.

    @staticmethod
    def _start(user_id, month, year) -> datetime:
        now = _utc_now()
        db.session.execute(
            insert(MonthlyWrapped).values(user_id=user_id, month=month, year=year)
            .on_conflict_do_nothing(constraint='uix_user_month_year_wrapped')
        )
        started = db.session.execute(
            update(MonthlyWrapped).where(
                MonthlyWrapped.user_id == user_id, MonthlyWrapped.month == month, MonthlyWrapped.year == year,
                or_(MonthlyWrapped.generating_since.is_(None),
                    MonthlyWrapped.generating_since < now - GENERATION_TIMEOUT)
            ).values(generating_since=now).execution_options(synchronize_session=False)
        ).rowcount
        db.session.commit()

        if not started:
            raise ConflictError("O Wrapped deste mês já está sendo gerado. Aguarde alguns instantes.")
        return now

    @staticmethod
    def _finish(user_id, month, year, started_at):
        db.session.rollback()
        db.session.execute(
            update(MonthlyWrapped).where(
                MonthlyWrapped.user_id == user_id, MonthlyWrapped.month == month, MonthlyWrapped.year == year,
                # Se o prazo venceu e outra requisição assumiu, a trava é dela
                MonthlyWrapped.generating_since == started_at
            ).values(generating_since=None).execution_options(synchronize_session=False)
        )
        db.session.commit()

    # - - - Etapas - - -

    @staticmethod
    def _best_album(review) -> dict:
        """Dados do melhor álbum do mês: os do Spotify ou, sem eles, os gravados na review."""
        from_review = {
            'id': review.spotify_album_id,
            'name': review.album_name,
            'artist': review.artist_name,
            'cover': review.cover_url
        }
        if review.spotify_album_id.startswith('custom:'):
            return from_review

        try:
            album = SpotifyService.get_client().album(review.spotify_album_id)
        except (SpotifyBaseException, RequestException) as e:
            current_app.logger.warning(f"[wrapped] álbum {review.spotify_album_id} sem dados do Spotify: {e!r}")
            return from_review

        return {
            'id': review.spotify_album_id,
            'name': album['name'],
            'artist': album['artists'][0]['name'],
            'cover': album['images'][0]['url'] if album['images'] else None
        }

    @staticmethod
    def _sync_playlist(user, record, nome_mes: str, track_ids: list):
        """
        Deixa a playlist do mês com as faixas pedidas, criando-a se preciso. Cada passo é gravado
        logo que o Spotify confirma: depois de uma falha, a próxima tentativa continua dali.
        """
        was_complete = record.playlist_url is not None
        complete = WrappedService._apply_playlist_changes(user, record, nome_mes, track_ids)

        if not complete:
            record.playlist_status = 'OUTDATED' if was_complete and record.playlist_id else 'FAILED'
        else:
            record.playlist_status = 'READY' if track_ids else 'NO_TRACKS'
        db.session.commit()

    @staticmethod
    def _remove_hidden_tracks(user, month: int, year: int, nome_mes: str, public_ids: list) -> bool:
        """Tira da playlist do mês, se houver, as faixas fora de public_ids. False se o Spotify falhar."""
        def find_record():
            return MonthlyWrapped.query.filter_by(user_id=user.id, month=month, year=year)\
                .populate_existing().first()

        record = find_record()
        if not record or set(record.playlist_track_ids) <= set(public_ids):
            return True

        started_at = WrappedService._start(user.id, month, year)
        try:
            record = find_record()
            kept = [t for t in record.playlist_track_ids if t in public_ids]
            WrappedService._sync_playlist(user, record, nome_mes, kept)
            return record.playlist_status in ('READY', 'NO_TRACKS')
        finally:
            WrappedService._finish(user.id, month, year, started_at)

    @staticmethod
    def _apply_playlist_changes(user, record, nome_mes: str, track_ids: list) -> bool:
        if record.playlist_id and track_ids:
            exists = SpotifyService.restore_playlist(user, record.playlist_id)
            if exists is None:
                return False
            if not exists:
                record.playlist_id = None
                record.playlist_track_ids = []
                db.session.commit()

        if not record.playlist_id:
            if not track_ids:
                return True
            record.playlist_id = SpotifyService.create_user_playlist(
                user,
                f"Meus Favoritos: {nome_mes.replace(' de ', ' / ')} - Escutas",
                f"A nata do que eu ouvi em {nome_mes}. Curadoria gerada automaticamente."
            )
            db.session.commit()
            if not record.playlist_id:
                return False

        # Só a diferença, para não desfazer o que o usuário mudou na playlist pelo Spotify
        placed = list(record.playlist_track_ids)
        old = [t for t in placed if t not in track_ids]
        new = [t for t in track_ids if t not in placed]

        if old:
            if not SpotifyService.remove_tracks_from_playlist(user, record.playlist_id, WrappedService._uris(old)):
                return False
            placed = [t for t in placed if t in track_ids]
            record.playlist_track_ids = placed
            db.session.commit()

        # O Spotify aceita no máximo 100 por requisição
        for i in range(0, len(new), 100):
            batch = new[i:i + 100]
            if not SpotifyService.add_tracks_to_playlist(user, record.playlist_id, WrappedService._uris(batch)):
                return False
            placed = placed + batch
            record.playlist_track_ids = placed
            db.session.commit()

        return True

    @staticmethod
    def _uris(track_ids: list) -> list:
        return [f"spotify:track:{track_id}" for track_id in track_ids]

    @staticmethod
    def _save_post(record, stats: dict, best_album: dict, is_current_month: bool) -> str:
        """Cria o rascunho ou refaz o que ainda está como foi gerado. Devolve um de POST_ACTIONS."""
        title, summary, content = generate_monthly_post_content(
            month=record.month,
            year=record.year,
            stats=stats,
            best_album_name=best_album['name'],
            best_album_artist=best_album['artist'],
            playlist_url=record.playlist_url,
            is_current_month=is_current_month
        )
        data = PostCreate(
            title=title,
            summary=summary,
            content=content,
            cover_image_url=best_album['cover'],
            mentions=[{"target_type": "ALBUM", "target_id": best_album['id'], "target_name": best_album['name']}]
        )

        # Trava a linha: um salvamento do editor entre a comparação e a gravação seria perdido
        post = record.post_id and BlogPost.query.filter_by(id=record.post_id)\
            .with_for_update().populate_existing().first()

        if not post:
            post = BlogService.add_draft(record.user_id, data)
            record.post_id = post.id
            action = 'CREATED'
        elif post.status == 'DRAFT' and WrappedService._hash_of(post) == record.post_hash:
            post.title = data.title
            post.summary = data.summary
            post.content = sanitize_post_html(data.content)
            post.cover_image_url = data.cover_image_url
            sync_post_mentions(post.id, data.mentions, db.session, BlogPostMention)
            action = 'UPDATED'
        else:
            action = 'KEPT'

        if action != 'KEPT':
            record.post_hash = WrappedService._hash_of(post)
        record.generated_at = _utc_now()
        db.session.commit()
        return action

    @staticmethod
    def _hash_of(post) -> str:
        return _post_hash(post.title, post.summary, post.content, post.cover_image_url)

    @staticmethod
    def _describe(record) -> dict:
        post = db.session.get(BlogPost, record.post_id) if record.post_id else None
        since = record.generating_since
        return {
            'month': record.month,
            'year': record.year,
            'is_generating': bool(since and since >= _utc_now() - GENERATION_TIMEOUT),
            'generated_at': record.generated_at,
            'post_id': post.id if post else None,
            'post_slug': post.slug if post else None,
            'post_status': post.status if post else None,
            'playlist_url': record.playlist_url,
            'playlist_status': record.playlist_status
        }
