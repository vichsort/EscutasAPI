from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from typing import Annotated, List, Optional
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

def _required_text(max_length: int):
    """Texto sem espaços nas pontas, que não pode ficar vazio."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]

# custom_albums aceita 300 no nome do álbum e da faixa, mas a review copia os dois para colunas de 255
CustomName = _required_text(255)
CustomArtistName = _required_text(200)

MAX_CUSTOM_TRACKS = 500

class CustomAlbumTrackCreate(BaseModel):
    name: CustomName
    track_number: int = Field(ge=1, le=MAX_CUSTOM_TRACKS)
    duration_ms: Optional[int] = Field(None, ge=0, le=24 * 60 * 60 * 1000)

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
    name: CustomName
    artist_name: CustomArtistName
    cover_url: Optional[str] = Field(None, max_length=500)
    tracks: List[CustomAlbumTrackCreate] = Field(min_length=1, max_length=MAX_CUSTOM_TRACKS)

    @field_validator('tracks')
    @classmethod
    def validate_track_numbers(cls, v):
        if len({track.track_number for track in v}) != len(v):
            raise ValueError('Cada faixa precisa ter um número diferente.')
        return v

    @field_validator('cover_url')
    @classmethod
    def validate_cover_url(cls, v):
        v = (v or '').strip() or None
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