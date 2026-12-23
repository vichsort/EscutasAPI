from pydantic import BaseModel, ConfigDict, UUID4
from typing import Optional
from app.serialization import UtcDatetime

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