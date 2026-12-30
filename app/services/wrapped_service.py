from datetime import datetime
from app.extensions import db
from app.models import MonthlyWrapped, User
from app.utils import get_monthly_summary
from app.utils.date_util import now_brasilia
from app.services.playlist_sync_service import PlaylistSyncService, utc_now
from app.schemas import WrappedOutput
from app.exceptions import BusinessRuleError, ConflictError
from app.constants import APP_NAME, MESES

class WrappedService:
    """
    O Maestro.
    Coordena a extração de dados e a playlist do mês no Spotify.
    """

    @staticmethod
    def get_wrapped(user_id, month: int, year: int) -> WrappedOutput:
        record = MonthlyWrapped.query.filter_by(user_id=user_id, month=month, year=year).first()
        if not record:
            return WrappedOutput(month=month, year=year)
        return WrappedOutput(**WrappedService._describe(record))

    @staticmethod
    def generate_wrapped(user_id, month: int, year: int) -> WrappedOutput:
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

        keys = {'user_id': user_id, 'month': month, 'year': year}
        started_at = WrappedService._start(keys)
        try:
            record = PlaylistSyncService.find(MonthlyWrapped, keys)
            WrappedService._sync_playlist(user, record, nome_mes, stats['playlist_track_ids'])
            record.generated_at = utc_now()
            db.session.commit()

            return WrappedOutput(**{**WrappedService._describe(record), 'is_generating': False})
        finally:
            PlaylistSyncService.finish(MonthlyWrapped, keys, started_at)

    @staticmethod
    def _start(keys: dict) -> datetime:
        started_at = PlaylistSyncService.start(MonthlyWrapped, keys)
        if not started_at:
            raise ConflictError("O Wrapped deste mês já está sendo gerado. Aguarde alguns instantes.")
        return started_at

    @staticmethod
    def _sync_playlist(user, record, nome_mes: str, track_ids: list):
        PlaylistSyncService.sync(
            user, record,
            f"Meus Favoritos: {nome_mes.replace(' de ', ' / ')} - {APP_NAME}",
            f"A nata do que eu ouvi em {nome_mes}. Curadoria gerada automaticamente.",
            track_ids
        )

    @staticmethod
    def _remove_hidden_tracks(user, month: int, year: int, nome_mes: str, public_ids: list) -> bool:
        """Tira da playlist do mês, se houver, as faixas fora de public_ids. False se o Spotify falhar."""
        keys = {'user_id': user.id, 'month': month, 'year': year}
        record = PlaylistSyncService.find(MonthlyWrapped, keys)
        if not record or set(record.playlist_track_ids) <= set(public_ids):
            return True

        started_at = WrappedService._start(keys)
        try:
            record = PlaylistSyncService.find(MonthlyWrapped, keys)
            kept = [t for t in record.playlist_track_ids if t in public_ids]
            WrappedService._sync_playlist(user, record, nome_mes, kept)
            return record.playlist_status in ('READY', 'NO_TRACKS')
        finally:
            PlaylistSyncService.finish(MonthlyWrapped, keys, started_at)

    @staticmethod
    def _describe(record) -> dict:
        return {
            'month': record.month,
            'year': record.year,
            'is_generating': PlaylistSyncService.is_generating(record),
            'generated_at': record.generated_at,
            'playlist_url': record.playlist_url,
            'playlist_status': record.playlist_status
        }
