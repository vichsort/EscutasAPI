from pydantic import BaseModel, AliasChoices, Field, ConfigDict, UUID4, field_validator, model_validator
from typing import List, Literal, Optional
from datetime import date, datetime, timezone
from app.constants import REVIEW_TEXT_MAX_LENGTH
from app.serialization import UtcDatetime
from app.schemas.album import ArtistRef
from app.schemas.blog import AuthorSummary
from app.utils.date_util import brasilia_day_to_utc, now_brasilia, to_brasilia

# Como as notas foram dadas; o valor gravado é numérico nos dois modos
RatingMode = Literal['numeric', 'legacy']

def parse_listened_date(v):
    """
    Aceita 'dd/mm/yyyy' (um dia em Brasília) ou ISO com fuso (o instante exato).
    ISO sem fuso é recusado: não dá para saber de que dia se trata. Dia futuro também.
    """
    parsed = v
    if isinstance(v, str):
        try:
            parsed = brasilia_day_to_utc(datetime.strptime(v, "%d/%m/%Y").date())
        except ValueError:
            try:
                parsed = datetime.fromisoformat(v)
            except ValueError:
                parsed = None
    if not isinstance(parsed, date) or getattr(parsed, 'tzinfo', None) is None:
        raise ValueError("Formato de data inválido. Use dd/mm/yyyy ou ISO 8601 com fuso.")

    if to_brasilia(parsed).date() > now_brasilia().date():
        raise ValueError("A data da review não pode ser no futuro.")
    # O dia de hoje é gravado ao meio-dia, que pode ainda não ter chegado
    return min(parsed, datetime.now(timezone.utc))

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
    review_text: Optional[str] = Field(None, max_length=REVIEW_TEXT_MAX_LENGTH)
    listened_date: Optional[datetime] = Field(default_factory=lambda: datetime.now(timezone.utc))
    tracks: List[TrackInput]
    is_private: bool = False
    rating_mode: RatingMode = 'numeric'

    @field_validator('listened_date', mode='before')
    @classmethod
    def parse_listened_date(cls, v):
        return parse_listened_date(v) if v else datetime.now(timezone.utc)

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
    review_text: Optional[str] = Field(None, max_length=REVIEW_TEXT_MAX_LENGTH)
    is_private: Optional[bool] = None
    tracks: Optional[List[TrackUpdate]] = None
    rating_mode: RatingMode = None  # pode ser omitido, mas não aceita null
    listened_date: datetime = None  # pode ser omitido, mas não aceita null

    @field_validator('listened_date', mode='before')
    @classmethod
    def parse_listened_date(cls, v):
        return parse_listened_date(v)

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
    # Dias de Brasília, com as duas pontas
    start_date: Optional[date] = Field(None, ge=date(1900, 1, 1), le=date(2100, 12, 31))
    end_date: Optional[date] = Field(None, ge=date(1900, 1, 1), le=date(2100, 12, 31))
    sort_by: Literal['created_at', 'average_score'] = 'created_at'
    sort_order: Literal['asc', 'desc'] = 'desc'

    @model_validator(mode='after')
    def check_dates_in_order(self) -> 'ReviewHistoryQuery':
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("O início do período vem depois do fim.")
        return self
