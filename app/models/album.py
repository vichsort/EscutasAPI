import uuid
from datetime import datetime, timezone
from app.extensions import db
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy import String

def single_artist(spotify_artist_id, artist_name) -> list:
    """
    Lista de artistas pelos campos antigos, que só têm o id do primeiro. Com vírgula no nome não dá
    para saber se são vários ("A, B") ou um só ("Tyler, The Creator"): aí a lista fica vazia.
    """
    if not spotify_artist_id or ', ' in artist_name:
        return []
    return [{"id": spotify_artist_id, "name": artist_name}]

class Album(db.Model):
    __tablename__ = 'albums'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    spotify_album_id = db.Column(db.String(100), unique=True, nullable=False, index=True)
    name = db.Column(db.String(300), nullable=False)
    clean_name = db.Column(db.String(300), nullable=True)
    artist_name = db.Column(db.String(200), nullable=False)
    artist_spotify_id = db.Column(db.String(100), db.ForeignKey('artists.spotify_artist_id'), nullable=True, index=True)
    # [{"id", "name"}] na ordem do Spotify. Nulo: sincronizado antes de a coluna existir (ver needs_artists).
    # A platina continua sendo só do primeiro, o de artist_spotify_id.
    artists = db.Column(db.JSON(none_as_null=True), nullable=True)
    cover_url = db.Column(db.String(500), nullable=True)
    release_date = db.Column(db.String(20), nullable=True)
    total_tracks = db.Column(db.Integer, nullable=True)
    is_canonical = db.Column(db.Boolean, default=True)
    genres = db.Column(ARRAY(String), nullable=True)
    last_synced_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    tracks = db.relationship('AlbumTrack', backref='album', lazy=True)

    @property
    def artist_list(self) -> list:
        if self.artists is not None:
            return self.artists
        return single_artist(self.artist_spotify_id, self.artist_name)

    def needs_artists(self) -> bool:
        """Falta buscar no Spotify quem são os artistas do álbum."""
        return self.artists is None and bool(self.artist_spotify_id) and not self.artist_list

    def needs_sync(self, days=30) -> bool:
        if not self.last_synced_at:
            return True
        delta = datetime.now(timezone.utc) - self.last_synced_at.replace(tzinfo=timezone.utc)
        return delta.days >= days

    def __repr__(self):
        return f'<Album {self.name}>'