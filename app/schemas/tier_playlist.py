from typing import Annotated, Literal, Optional
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from app.serialization import UtcDatetime
from app.utils.period_util import parse_period

# Tamanho da coluna tier_playlists.name
PLAYLIST_NAME_MAX_LENGTH = 100

def _period_key(text: str) -> str:
    return parse_period(text).key

class TierPlaylistQuery(BaseModel):
    """O period sai normalizado (ver period_util)."""
    model_config = ConfigDict(extra='forbid')
    tier: Literal['S', 'A', 'B', 'C', 'D', 'E']
    period: Annotated[str, AfterValidator(_period_key)]

class TierPlaylistInput(TierPlaylistQuery):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=PLAYLIST_NAME_MAX_LENGTH)]

class TierPlaylistOutput(BaseModel):
    """Situação da playlist. Sem generated_at, ela ainda não foi gerada."""
    model_config = ConfigDict(from_attributes=True)
    tier: str
    period: str
    name: Optional[str] = None
    is_generating: bool = False
    generated_at: Optional[UtcDatetime] = None
    playlist_url: Optional[str] = None
    playlist_status: Optional[str] = None
