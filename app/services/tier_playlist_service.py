from app.constants import APP_NAME
from app.exceptions import BusinessRuleError, ConflictError
from app.extensions import db
from app.models import TierPlaylist
from app.schemas import TierPlaylistOutput
from app.services.playlist_sync_service import PlaylistSyncService, utc_now
from app.services.spotify_service import SpotifyService
from app.utils import get_tier_track_ids
from app.utils.date_util import now_brasilia
from app.utils.period_util import parse_period

class TierPlaylistService:
    """A playlist, no Spotify do usuário, de um tier da tierlist dele em um período."""

    @staticmethod
    def get_playlist(user_id, tier: str, period: str) -> TierPlaylistOutput:
        record = TierPlaylist.query.filter_by(user_id=user_id, tier=tier, period=period).first()
        if not record:
            return TierPlaylistOutput(tier=tier, period=period)
        return TierPlaylistService._describe(record)

    @staticmethod
    def save_playlist(user, tier: str, period_key: str, name: str) -> TierPlaylistOutput:
        """Cria a playlist ou atualiza a que já existe, inclusive o nome."""
        period = parse_period(period_key)
        if period.start and period.start > now_brasilia().date():
            raise BusinessRuleError("Este período ainda não começou.")

        keys = {'user_id': user.id, 'tier': tier, 'period': period.key}
        track_ids = get_tier_track_ids(user.id, tier, period, db.session)
        if not track_ids:
            # Uma playlist que já existe é esvaziada: o que saiu do tier ou virou privado não fica nela
            existing = PlaylistSyncService.find(TierPlaylist, keys)
            if not existing or not existing.playlist_id:
                raise BusinessRuleError(
                    f"O tier {tier} não tem, neste período, review pública com faixa que exista no Spotify."
                )

        started_at = PlaylistSyncService.start(TierPlaylist, keys, name=name)
        if not started_at:
            raise ConflictError("Esta playlist já está sendo gerada. Aguarde alguns instantes.")
        try:
            record = PlaylistSyncService.find(TierPlaylist, keys)
            previous_id = record.playlist_id
            when = "de todos os tempos" if period.key == 'all' else f"de {period.label}"
            PlaylistSyncService.sync(
                user, record, name,
                f"A melhor faixa de cada álbum do meu tier {tier} {when}. Gerada pelo {APP_NAME}.",
                track_ids
            )
            TierPlaylistService._apply_name(user, record, name, is_new=record.playlist_id != previous_id)
            record.generated_at = utc_now()
            db.session.commit()

            return TierPlaylistService._describe(record).model_copy(update={'is_generating': False})
        finally:
            PlaylistSyncService.finish(TierPlaylist, keys, started_at)

    @staticmethod
    def _apply_name(user, record, name: str, is_new: bool):
        """Guarda o nome só depois que a playlist o tem, para uma falha ser tentada de novo."""
        if record.name == name:
            return
        # A recém-criada já nasceu com ele, e sem playlist não há o que renomear
        if is_new or not record.playlist_id or SpotifyService.rename_playlist(user, record.playlist_id, name):
            record.name = name
        elif record.playlist_status == 'READY':
            record.playlist_status = 'OUTDATED'

    @staticmethod
    def _describe(record) -> TierPlaylistOutput:
        output = TierPlaylistOutput.model_validate(record)
        return output.model_copy(update={'is_generating': PlaylistSyncService.is_generating(record)})
