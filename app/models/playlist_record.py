from app.extensions import db

# READY: completa; OUTDATED: já foi completa, mas a última atualização falhou;
# FAILED: não foi criada ou ficou pela metade; NO_TRACKS: não há faixa que exista no Spotify
PLAYLIST_STATUSES = ('READY', 'OUTDATED', 'FAILED', 'NO_TRACKS')

class PlaylistRecordMixin:
    """
    Uma playlist do Spotify que o Escutas mantém: gerar de novo reaproveita a mesma.
    A linha também é a trava contra duas gerações ao mesmo tempo (generating_since).
    Quem cria e atualiza é o PlaylistSyncService.
    """
    playlist_id = db.Column(db.String(100), nullable=True)
    # Só as faixas que o Escutas colocou; as que o usuário acrescentar no Spotify não entram aqui
    playlist_track_ids = db.Column(db.JSON, nullable=False, default=list)
    playlist_status = db.Column(db.String(20), nullable=True)

    generating_since = db.Column(db.DateTime, nullable=True)
    generated_at = db.Column(db.DateTime, nullable=True)

    @property
    def playlist_url(self):
        """Playlist vazia ou pela metade não é mostrada."""
        if self.playlist_id and self.playlist_status in ('READY', 'OUTDATED'):
            return f"https://open.spotify.com/playlist/{self.playlist_id}"
        return None
