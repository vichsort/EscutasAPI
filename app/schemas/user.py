import unicodedata
from pydantic import BaseModel, UUID4, Field, ConfigDict, field_validator
from typing import Optional, Dict, List, Literal
from app.constants import DISPLAY_NAME_MAX_LENGTH, LEGACY_SCORES, SKIPPABLE_TRACK_TERMS
from app.exceptions import BusinessRuleError
from app.schemas.review import RatingMode
from app.serialization import UtcDatetime

# Faixas ao vivo, demos, remixes etc. numa review nova:
# off: começam ligadas; on: começam desligadas; smart: como o on, menos quando desligaria o disco inteiro
CanonicalTracksMode = Literal['off', 'smart', 'on']

class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID4 = Field(..., alias="id")
    spotify_id: str
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None

class UserProfile(UserPublic):
    joined_at: Optional[UtcDatetime] = Field(None, validation_alias='created_at')
    review_count: int = 0
    platinum_count: int = 0
    blog_post_count: int = 0
    comment_count: int = 0
    vote_count: int = 0
    current_streak: int = Field(0, validation_alias='live_streak')
    ranks: Dict[str, str] = {}

class UserSettings(BaseModel):
    """Preferências do próprio usuário. Fica fora do UserProfile, que outras pessoas também recebem."""
    model_config = ConfigDict(from_attributes=True)
    default_rating_mode: RatingMode
    default_review_private: bool
    canonical_tracks_mode: CanonicalTracksMode
    default_numeric_score: float
    default_legacy_score: float

class UserSettingsOutput(UserSettings):
    """Com o que a tela de configurações mostra junto das preferências."""
    ignored_track_terms: List[str] = SKIPPABLE_TRACK_TERMS

class UserSettingsUpdate(BaseModel):
    """Só muda o que vier; null não é aceito."""
    default_rating_mode: RatingMode = None
    default_review_private: bool = None
    canonical_tracks_mode: CanonicalTracksMode = None
    default_numeric_score: float = Field(None, ge=0, le=10)
    default_legacy_score: float = None

    @field_validator('default_legacy_score')
    @classmethod
    def validate_legacy_score(cls, v):
        if v not in LEGACY_SCORES:
            raise ValueError('Essa nota não existe no modo legado.')
        return v

class AccountOutput(BaseModel):
    """Só para o próprio usuário."""
    model_config = ConfigDict(from_attributes=True)
    display_name: Optional[str] = None  # o que aparece para todos
    custom_display_name: Optional[str] = None
    spotify_display_name: Optional[str] = None
    delete_confirmation: str  # o que digitar para excluir a conta

class AccountUpdate(BaseModel):
    custom_display_name: Optional[str]

    @field_validator('custom_display_name')
    @classmethod
    def clean_name(cls, value):
        """Texto puro numa linha só; vazio vira None. O erro vai como mensagem: a tela o mostra."""
        name = ' '.join((value or '').split())
        if not name:
            return None
        if len(name) > DISPLAY_NAME_MAX_LENGTH:
            raise BusinessRuleError(f"O nome pode ter até {DISPLAY_NAME_MAX_LENGTH} caracteres.")
        # Controles e caracteres invisíveis, que embaralham o texto em volta. O U+200D junta emojis
        if any(unicodedata.category(c) in ('Cc', 'Cf', 'Co', 'Cs') and c != '\u200d' for c in name):
            raise BusinessRuleError("O nome tem um caractere que não pode ser usado.")
        if not any(unicodedata.category(c)[0] in 'LNPS' for c in name):
            raise BusinessRuleError("O nome precisa ter algum caractere visível.")
        return name

class AccountDelete(BaseModel):
    confirmation: str

class ClosestAlbum(BaseModel):
    """O álbum que une duas pessoas. A review, o nome e a capa são os da outra pessoa."""
    review_id: UUID4
    album_name: str
    cover_url: Optional[str] = None
    my_score: float
    their_score: float

class ScoreDuelRound(BaseModel):
    """Uma rodada do x1 de notas. O nome e a capa são os da review de quem joga."""
    album_name: str
    artist_name: str
    cover_url: Optional[str] = None
    my_score: float
    their_score: float

class PlatinumDuelRound(BaseModel):
    """Uma rodada do x1 de platinas: quantos discos do artista cada um já avaliou, do mesmo total."""
    artist_name: str
    artist_image_url: Optional[str] = None
    total_required: int
    my_completed: int
    their_completed: int

class CompatibilityOutput(BaseModel):
    percentage: int
    common_albums: int
    closest: Optional[ClosestAlbum] = None  # nulo se as notas não chegam perto em nenhum álbum

class StatsOverview(BaseModel):
    total_reviews: int
    total_platinums: int
    total_artists_reviewed: int
    average_score: float
    current_streak: int
    longest_streak: int

class TopArtistStat(BaseModel):
    name: str
    count: int

class UserStatsOutput(BaseModel):
    """Schema para renderizar os gráficos do perfil do usuário"""
    overview: StatsOverview
    tier_distribution: Dict[str, int]  # Ex: {"S": 10, "A": 5}
    top_artists: List[TopArtistStat]