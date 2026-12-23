import uuid
from sqlalchemy.dialects.postgresql import UUID
from app.extensions import db

# READY: completa; OUTDATED: já foi completa, mas a última atualização falhou;
# FAILED: não foi criada ou ficou pela metade; NO_TRACKS: o mês não tem faixa que exista no Spotify
PLAYLIST_STATUSES = ('READY', 'OUTDATED', 'FAILED', 'NO_TRACKS')

class MonthlyWrapped(db.Model):
    """
    O que já foi gerado para um mês: gerar de novo reaproveita a playlist e o rascunho.
    A linha também é a trava contra duas gerações ao mesmo tempo (generating_since).
    """
    __tablename__ = 'monthly_wrappeds'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = db.Column(UUID(as_uuid=True), db.ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    month = db.Column(db.Integer, nullable=False)
    year = db.Column(db.Integer, nullable=False)

    # Nulo: ainda não foi salvo, ou o usuário excluiu
    post_id = db.Column(UUID(as_uuid=True), db.ForeignKey('blog_posts.id', ondelete="SET NULL"), nullable=True)
    # Resumo (SHA-256) do texto como foi gerado: se o do post for outro, o usuário editou
    post_hash = db.Column(db.String(64), nullable=True)

    playlist_id = db.Column(db.String(100), nullable=True)
    # Só as faixas que o Escutas colocou; as que o usuário acrescentar no Spotify não entram aqui
    playlist_track_ids = db.Column(db.JSON, nullable=False, default=list)
    playlist_status = db.Column(db.String(20), nullable=True)

    generating_since = db.Column(db.DateTime, nullable=True)
    generated_at = db.Column(db.DateTime, nullable=True)

    __table_args__ = (
        db.UniqueConstraint('user_id', 'month', 'year', name='uix_user_month_year_wrapped'),
    )

    @property
    def playlist_url(self):
        """Playlist vazia ou pela metade não é mostrada."""
        if self.playlist_id and self.playlist_status in ('READY', 'OUTDATED'):
            return f"https://open.spotify.com/playlist/{self.playlist_id}"
        return None
