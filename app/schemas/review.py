from pydantic import BaseModel, AliasChoices, Field, ConfigDict, UUID4, field_validator, model_validator
from typing import List, Literal, Optional
from datetime import datetime, timezone
from app.serialization import UtcDatetime
from app.schemas.album import ArtistRef
from app.schemas.blog import AuthorSummary
from app.utils.date_util import brasilia_day_to_utc

# Como as notas foram dadas; o valor gravado é numérico nos dois modos
RatingMode = Literal['numeric', 'legacy']

class TrackInput(BaseModel):
    id: Optional[str] = None
    name: str 
    track_number: int
    userScore: Optional[float] = Field(None, ge=0, le=10)
    is_ignored: bool = False

    @model_validator(mode='after')
    def validate_score(self) -> 'TrackInput':
        """Garante que, se a faixa não foi ignorada, ela TEM que ter uma nota válida."""
        if not self.is_ignored and self.userScore is None:
            raise ValueError(f"Você deve dar uma nota para a faixa '{self.name}' ou ignorá-la.")
        return self

class AlbumInput(BaseModel):
    id: Optional[str] = None
    name: str
    artist: str
    cover_url: Optional[str] = Field(None, validation_alias=AliasChoices("cover_url", "cover"))
    artist_id: Optional[str] = None

class ReviewCreate(BaseModel):
    album: AlbumInput
    review_text: Optional[str] = None
    listened_date: Optional[datetime] = Field(default_factory=lambda: datetime.now(timezone.utc))
    tracks: List[TrackInput]
    is_private: bool = False
    rating_mode: RatingMode = 'numeric'

    @field_validator('listened_date', mode='before')
    @classmethod
    def parse_brazilian_date(cls, v):
        """
        Aceita 'dd/mm/yyyy' (um dia em Brasília) ou ISO com fuso (o instante exato).
        ISO sem fuso é recusado: não dá para saber de que dia se trata.
        """
        if not v:
            return datetime.now(timezone.utc)
        if isinstance(v, str):
            try:
                return brasilia_day_to_utc(datetime.strptime(v, "%d/%m/%Y").date())
            except ValueError:
                pass
            try:
                parsed = datetime.fromisoformat(v)
            except ValueError:
                parsed = None
            if parsed is None or parsed.tzinfo is None:
                raise ValueError("Formato de data inválido. Use dd/mm/yyyy ou ISO 8601 com fuso.")
        return v

    @model_validator(mode='after')
    def check_at_least_one_track_rated(self) -> 'ReviewCreate':
        """Garante que o usuário não ignorou o álbum inteiro"""
        if all(track.is_ignored for track in self.tracks):
            raise ValueError("Você não pode ignorar todas as faixas do álbum. Pelo menos uma deve ser avaliada.")
        return self

class TrackOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID4
    track_name: str 
    disc_number: Optional[int] = None
    track_number: int
    score: Optional[float] = None
    is_ignored: bool

class ReviewSummary(BaseModel):
    """Para listagens (Sidebar, Library)"""
    model_config = ConfigDict(from_attributes=True)

    id: UUID4
    user_id: UUID4 
    author: AuthorSummary = Field(validation_alias='user')
    spotify_album_id: str
    spotify_artist_id: Optional[str] = Field(None, validation_alias='artist_spotify_id')
    album_name: str
    artist_name: str
    cover_url: Optional[str] = None 
    review_text: Optional[str] = None
    average_score: float
    tier: str
    created_at: UtcDatetime
    is_private: bool
    artist_genres: list = []

class ReviewFull(ReviewSummary):
    """Para visualização detalhada. Herda tudo acima e adiciona as faixas."""
    tracks: List[TrackOutput]
    artists: List[ArtistRef] = []
    total_duration_ms: Optional[int] = None
    rating_mode: RatingMode

class TrackUpdate(BaseModel):
    id: str  # O id que o GET da review devolve em cada faixa
    userScore: Optional[float] = Field(None, ge=0, le=10)
    is_ignored: bool = None  # pode ser omitido, mas não aceita null

class ReviewUpdate(BaseModel):
    review_text: Optional[str] = None
    is_private: Optional[bool] = None
    tracks: Optional[List[TrackUpdate]] = None
    rating_mode: RatingMode = None  # pode ser omitido, mas não aceita null

class CalendarQuery(BaseModel):
    """Valida os parâmetros da URL para a rota do Calendário"""
    model_config = ConfigDict(extra='forbid')

    month: int = Field(..., ge=1, le=12, description="Mês de 1 a 12")
    year: int = Field(..., ge=1900, le=2100, description="Ano com 4 dígitos")

class AlbumReviewsQuery(BaseModel):
    """Valida os parâmetros da URL para as reviews de um álbum"""
    model_config = ConfigDict(extra='forbid')

    page: int = Field(default=1, ge=1)
    per_page: int = Field(default=20, ge=1, le=100)

class ReviewHistoryQuery(AlbumReviewsQuery):
    """Valida os parâmetros da URL para o histórico de reviews"""
    tier: Optional[str] = None
    search: Optional[str] = None
    is_private: Optional[bool] = None  # só tem efeito para o dono
    sort_by: Literal['created_at', 'average_score'] = 'created_at'
    sort_order: Literal['asc', 'desc'] = 'desc'