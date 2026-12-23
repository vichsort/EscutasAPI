from datetime import datetime, timezone
from app.extensions import db
from app.serialization import iso_utc
from sqlalchemy.dialects.postgresql import UUID
import uuid

# IMPORTANDO A NOSSA CONSTANTE!
from app.constants import calculate_tier

class AlbumReview(db.Model):
    __tablename__ = 'album_reviews'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = db.Column(UUID(as_uuid=True), db.ForeignKey('users.id'), nullable=False)
    spotify_album_id = db.Column(db.String(100), nullable=False, index=True)
    album_name = db.Column(db.String(255), nullable=False)
    artist_name = db.Column(db.String(255), nullable=False)
    cover_url = db.Column(db.String(500), nullable=True)
    is_private = db.Column(db.Boolean, default=False)
    # 'numeric' ou 'legacy': só muda como o front mostra as notas, que são sempre numéricas
    rating_mode = db.Column(db.String(10), nullable=False, default='numeric', server_default='numeric')
    artist_genres = db.Column(db.JSON, nullable=True, default=list)
    
    # Conteúdo da Review
    review_text = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    
    # Stats
    average_score = db.Column(db.Float, default=0.0)
    tier = db.Column(db.String(20), default='C') # S, A, B, C, D, E
    
    # Relacionamento com as faixas
    # Faixa sem disco conhecido vai para o fim: o Postgres ordena os nulos por último
    tracks = db.relationship(
        'TrackReview', backref='album_review', lazy=True, cascade="all, delete-orphan",
        order_by='(TrackReview.disc_number, TrackReview.track_number, TrackReview.spotify_track_id, TrackReview.id)'
    )

    artist_spotify_id = db.Column(db.String(100), db.ForeignKey('artists.spotify_artist_id'), nullable=True, index=True)
    album_spotify_id_fk = db.Column(db.String(100), db.ForeignKey('albums.spotify_album_id'), nullable=True, index=True)

    __table_args__ = (
        db.Index('idx_reviews_user_date', 'user_id', 'created_at'),
        db.Index('idx_reviews_spotify_album', 'spotify_album_id'),
    )

    @property
    def total_duration_ms(self):
        """Duração do álbum pelas faixas sincronizadas do Spotify; None se o álbum não está no banco."""
        from app.models.album_track import AlbumTrack
        return db.session.query(db.func.sum(AlbumTrack.duration_ms))\
            .filter(AlbumTrack.album_spotify_id == self.spotify_album_id).scalar()

    @property
    def artists(self):
        """Artistas do álbum, cada um com o próprio id. Vazio se só se conhece o id do primeiro."""
        from app.models.album import Album, single_artist
        album = Album.query.filter_by(spotify_album_id=self.spotify_album_id).first()
        return album.artist_list if album else single_artist(self.artist_spotify_id, self.artist_name)

    def update_stats(self):
        """Recalcula a média e o Tier baseada APENAS nas faixas válidas."""
        if not self.tracks:
            self.average_score = 0.0
            self.tier = 'E'
            return

        # Filtra apenas as faixas que NÃO foram ignoradas
        valid_tracks = [t for t in self.tracks if not t.is_ignored]
        
        # Trava de segurança no banco: se ignoraram tudo, zera (mas o Service vai impedir de chegar aqui)
        if not valid_tracks:
            self.average_score = 0.0
            self.tier = 'E'
            return

        total = sum(t.score for t in valid_tracks)
        self.average_score = round(total / len(valid_tracks), 1)
        
        # Tier
        from app.constants import calculate_tier
        self.tier = calculate_tier(self.average_score)

    def to_dict(self):
        return {
            'id': str(self.id),
            'album': {
                'name': self.album_name,
                'artist': self.artist_name,
                'cover': self.cover_url,
                'id': self.spotify_album_id
            },
            'review_text': self.review_text,
            'score': self.average_score,
            'tier': self.tier,
            'created_at': iso_utc(self.created_at),
            'tracks': [t.to_dict() for t in self.tracks]
        }

class TrackReview(db.Model):
    __tablename__ = 'track_reviews'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    album_review_id = db.Column(UUID(as_uuid=True), db.ForeignKey('album_reviews.id'), nullable=False)
    spotify_track_id = db.Column(db.String(100), nullable=True)
    track_name = db.Column(db.String(255), nullable=False)
    disc_number = db.Column(db.Integer, nullable=True)  # nulo: não se sabe
    track_number = db.Column(db.Integer, nullable=False)
    score = db.Column(db.Float, nullable=True) 
    is_ignored = db.Column(db.Boolean, default=False, nullable=False)

    def to_dict(self):
        return {
            'id': str(self.id),
            'name': self.track_name,
            'disc_number': self.disc_number,
            'track_number': self.track_number,
            'score': self.score,
            'is_ignored': self.is_ignored
        }