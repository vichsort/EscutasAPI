from pydantic import BaseModel, ConfigDict
from typing import List, Optional
from app.schemas import AlbumBase

class PlaybackArtist(BaseModel):
    id: str
    name: str

class CurrentPlaybackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    is_playing: bool
    track_id: Optional[str] = None
    track_name: Optional[str] = None
    album: Optional[AlbumBase] = None
    # Os do álbum e, depois, os que só participam da faixa
    artists: List[PlaybackArtist] = []

class SuggestionResponse(AlbumBase):
    reason: str