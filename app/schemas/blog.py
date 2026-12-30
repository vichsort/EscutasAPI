from pydantic import BaseModel, Field, ConfigDict, UUID4, field_validator
from typing import Optional, List, Literal
from app.serialization import UtcDatetime
from app.constants import POST_CONTENT_MAX_LENGTH
import re

TargetType = Literal['REVIEW', 'ARTIST', 'ALBUM', 'TRACK']

class MentionBase(BaseModel):
    target_type: TargetType
    target_id: str
    target_name: Optional[str] = None
    # O link da menção de faixa abre o álbum dela
    spotify_album_id: Optional[str] = Field(None, max_length=255)

class MentionResponse(MentionBase):
    model_config = ConfigDict(from_attributes=True)
    id: UUID4

class PostCreate(BaseModel):
    title: str = Field(..., min_length=5, max_length=255)
    content: str = Field(..., max_length=POST_CONTENT_MAX_LENGTH)
    summary: Optional[str] = Field(None, max_length=500)
    cover_image_url: Optional[str] = Field(None, max_length=500)
    slug: Optional[str] = Field(None, min_length=5, max_length=255)
    mentions: List[MentionBase] = Field(default_factory=list)

    @field_validator('slug')
    @classmethod
    def validate_slug(cls, v: Optional[str]) -> Optional[str]:
        if v and not re.match(r'^[a-z0-9]+(?:-[a-z0-9]+)*$', v):
            raise ValueError('O slug deve conter apenas letras minúsculas, números e hífens')
        return v

class PostUpdate(BaseModel):
    """Todo campo pode ser omitido, mas title, content e status não aceitam null."""
    title: str = Field(None, min_length=5, max_length=255)
    summary: Optional[str] = Field(None, max_length=500)
    content: str = Field(None, max_length=POST_CONTENT_MAX_LENGTH)
    cover_image_url: Optional[str] = Field(None, max_length=500)
    status: Literal['DRAFT', 'PUBLISHED'] = None
    mentions: Optional[List[MentionBase]] = None

class AuthorSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID4
    display_name: Optional[str] = None  # o Spotify pode devolver nulo
    avatar_url: Optional[str] = None

class BlogPostList(BaseModel):
    """Card resumido para a listagem (Feed)"""
    model_config = ConfigDict(from_attributes=True)
    id: UUID4
    title: str
    slug: str
    summary: Optional[str] = None
    excerpt: str
    cover_image_url: Optional[str] = None
    status: str
    created_at: UtcDatetime
    published_at: Optional[UtcDatetime] = None
    author: AuthorSummary

class BlogPostDetail(BaseModel):
    """Página completa do Post"""
    model_config = ConfigDict(from_attributes=True)
    id: UUID4
    title: str
    slug: str
    content: str
    cover_image_url: Optional[str] = None
    status: str
    created_at: UtcDatetime
    published_at: Optional[UtcDatetime] = None
    author: AuthorSummary
    mentions: List[MentionResponse] = Field(default_factory=list)

class PaginatedBlogPostResponse(BaseModel):
    """Fronteira de Paginação Pydantic"""
    items: List[BlogPostList]
    total: int
    page: int
    pages: int