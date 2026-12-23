from pydantic import BaseModel, ConfigDict, field_validator
from typing import List, Optional
from app.serialization import UtcDatetime

class TrackBase(BaseModel):
    id: str
    name: str
    disc_number: Optional[int] = None
    track_number: int
    duration_ms: int
    preview_url: Optional[str] = None
    suggested_ignore: bool = False

class ArtistRef(BaseModel):
    id: str
    name: str

class AlbumBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    clean_name: Optional[str] = None 
    artist: str
    cover_url: Optional[str] = None
    spotify_artist_id: Optional[str] = None
    # Todos os artistas. Vazio quando não se sabe o id de cada um: aí valem artist e spotify_artist_id
    artists: List[ArtistRef] = []
    release_date: Optional[str] = None
    is_canonical: bool = True 

class AlbumCuration(BaseModel):
    """Os votos sobre o álbum contar ou não para a platina do artista"""
    is_canonical: bool  # esta edição, já com os votos
    counts_for_platinum: bool  # o disco: basta uma das edições dele contar
    my_vote: Optional[bool] = None
    votes_for: int = 0
    votes_against: int = 0

class AlbumFull(AlbumBase):
    total_tracks: int
    tracks: List[TrackBase] = []
    curation: Optional[AlbumCuration] = None  # nulo no álbum customizado, que não tem votação

class AlbumSummary(BaseModel):
    """O que dá para mostrar do álbum sem falar com o Spotify"""
    id: str
    name: str
    artist: str
    cover_url: Optional[str] = None
    spotify_artist_id: Optional[str] = None
    artists: List[ArtistRef] = []
    release_date: Optional[str] = None

class CurationVoteInput(BaseModel):
    is_canonical: bool

class CustomAlbumTrackCreate(BaseModel):
    name: str
    track_number: int
    duration_ms: Optional[int] = None

class CustomAlbumTrackOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    track_number: int
    duration_ms: Optional[int] = None

    @field_validator('id', mode='before')
    @classmethod
    def coerce_id(cls, v) -> str:
        return str(v)

class CustomAlbumCreate(BaseModel):
    name: str
    artist_name: str
    cover_url: Optional[str] = None
    tracks: List[CustomAlbumTrackCreate] = []

    @field_validator('cover_url')
    @classmethod
    def validate_cover_url(cls, v):
        if v and not v.startswith(('https://', 'http://')):
            raise ValueError('cover_url deve ser uma URL válida.')
        return v

class CustomAlbumOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    artist_name: str
    cover_url: Optional[str] = None
    created_at: UtcDatetime
    spotify_album_id: str
    tracks: List[CustomAlbumTrackOutput] = []

    @field_validator('id', mode='before')
    @classmethod
    def coerce_id(cls, v) -> str:
        return str(v)