from datetime import datetime, timedelta, timezone
from sqlalchemy import or_, update
from sqlalchemy.dialects.postgresql import insert
from app.extensions import db
from app.services.spotify_service import SpotifyService

# Se o processo cair no meio, a playlist volta a poder ser gerada depois disto
GENERATION_TIMEOUT = timedelta(minutes=5)

def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

class PlaylistSyncService:
    """
    Mantém no Spotify as playlists guardadas em um modelo com PlaylistRecordMixin.
    `keys` são as colunas que identificam a linha, como {'user_id': ..., 'month': 4, 'year': 2026}.
    """

    # - - - Uma geração por vez - - -
    # A trava é uma coluna, e não um lock do Postgres: ele teria de segurar uma transação (ou a
    # conexão, o que o PgBouncer não garante) durante as chamadas ao Spotify.

    @staticmethod
    def start(model, keys: dict, **new_values):
        """Pega a trava, criando a linha se preciso (com new_values). None se já há uma geração em andamento."""
        now = utc_now()
        db.session.execute(insert(model).values(**keys, **new_values).on_conflict_do_nothing())
        started = db.session.execute(
            update(model).filter_by(**keys).where(
                or_(model.generating_since.is_(None), model.generating_since < now - GENERATION_TIMEOUT)
            ).values(generating_since=now).execution_options(synchronize_session=False)
        ).rowcount
        db.session.commit()
        return now if started else None

    @staticmethod
    def finish(model, keys: dict, started_at):
        db.session.rollback()
        db.session.execute(
            update(model).filter_by(**keys)
            # Se o prazo venceu e outra requisição assumiu, a trava é dela
            .where(model.generating_since == started_at)
            .values(generating_since=None).execution_options(synchronize_session=False)
        )
        db.session.commit()

    @staticmethod
    def find(model, keys: dict):
        """A linha como está no banco, e não como a sessão a conhecia."""
        return model.query.filter_by(**keys).populate_existing().first()

    @staticmethod
    def is_generating(record) -> bool:
        since = record.generating_since
        return bool(since and since >= utc_now() - GENERATION_TIMEOUT)

    # - - - Sincronizar - - -

    @staticmethod
    def sync(user, record, name: str, description: str, track_ids: list):
        """
        Deixa a playlist com as faixas pedidas, criando-a (com name e description) se preciso. Cada
        passo é gravado logo que o Spotify confirma: depois de uma falha, a próxima tentativa
        continua dali.
        """
        was_complete = record.playlist_url is not None
        complete = PlaylistSyncService._apply_changes(user, record, name, description, track_ids)

        if not complete:
            record.playlist_status = 'OUTDATED' if was_complete and record.playlist_id else 'FAILED'
        else:
            record.playlist_status = 'READY' if track_ids else 'NO_TRACKS'
        db.session.commit()

    @staticmethod
    def _apply_changes(user, record, name: str, description: str, track_ids: list) -> bool:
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
            record.playlist_id = SpotifyService.create_user_playlist(user, name, description)
            db.session.commit()
            if not record.playlist_id:
                return False

        # Só a diferença, para não desfazer o que o usuário mudou na playlist pelo Spotify
        placed = list(record.playlist_track_ids)
        old = [t for t in placed if t not in track_ids]
        new = [t for t in track_ids if t not in placed]

        if old:
            if not SpotifyService.remove_tracks_from_playlist(user, record.playlist_id, _uris(old)):
                return False
            placed = [t for t in placed if t in track_ids]
            record.playlist_track_ids = placed
            db.session.commit()

        # O Spotify aceita no máximo 100 por requisição
        for i in range(0, len(new), 100):
            batch = new[i:i + 100]
            if not SpotifyService.add_tracks_to_playlist(user, record.playlist_id, _uris(batch)):
                return False
            placed = placed + batch
            record.playlist_track_ids = placed
            db.session.commit()

        return True

def _uris(track_ids: list) -> list:
    return [f"spotify:track:{track_id}" for track_id in track_ids]
