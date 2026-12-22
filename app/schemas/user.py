from pydantic import BaseModel, UUID4, Field, ConfigDict
from typing import Optional, Dict, List
from app.serialization import UtcDatetime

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