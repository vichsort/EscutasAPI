import uuid
from sqlalchemy.dialects.postgresql import UUID
from app.extensions import db
from .playlist_record import PlaylistRecordMixin

class MonthlyWrapped(PlaylistRecordMixin, db.Model):
    """A playlist já gerada para um mês."""
    __tablename__ = 'monthly_wrappeds'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = db.Column(UUID(as_uuid=True), db.ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    month = db.Column(db.Integer, nullable=False)
    year = db.Column(db.Integer, nullable=False)

    __table_args__ = (
        db.UniqueConstraint('user_id', 'month', 'year', name='uix_user_month_year_wrapped'),
    )
