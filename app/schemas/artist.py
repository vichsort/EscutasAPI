from pydantic import BaseModel, ConfigDict, UUID4
from typing import List, Optional
from app.serialization import UtcDatetime

class ArtistSummary(BaseModel):
    id: str
    name: str
    image_url: Optional[str] = None

class PlatinumStats(BaseModel):
    total_required: int
    completed_count: int
    percentage: int
    is_platinum: bool

class DiscographyItem(BaseModel):
    clean_name: str
    cover_url: Optional[str] = None
    release_date: str
    is_completed: bool

class PlatinumProgressOutput(BaseModel):
    """Schema principal de resposta para o progresso da platina"""
    artist: ArtistSummary
    stats: PlatinumStats
    discography: List[DiscographyItem]

class PlatinumTrophyOutput(BaseModel):
    """Item de GET /api/users/<id>/platinums (lido pelo PlatinumArtistCard.vue no front)."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID4
    spotify_artist_id: str
    artist_name: str
    artist_image_url: Optional[str] = None
    achieved_at: UtcDatetime
    # Falso quando a discografia cresceu depois da conquista e ainda falta avaliar algum disco
    is_platinum: bool = True
    total_required: int = 0
    completed_count: int = 0
    percentage: int = 0