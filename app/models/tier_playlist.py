import uuid
from sqlalchemy.dialects.postgresql import UUID
from app.extensions import db
from .playlist_record import PlaylistRecordMixin

class TierPlaylist(PlaylistRecordMixin, db.Model):
    """A playlist de um tier em um período. O period é a chave normalizada de period_util."""
    __tablename__ = 'tier_playlists'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = db.Column(UUID(as_uuid=True), db.ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    tier = db.Column(db.String(1), nullable=False)
    period = db.Column(db.String(21), nullable=False)
    name = db.Column(db.String(100), nullable=False)

    __table_args__ = (
        db.UniqueConstraint('user_id', 'tier', 'period', name='uix_user_tier_period_playlist'),
    )
