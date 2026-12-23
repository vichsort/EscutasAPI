from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, StrictInt, UUID4
from app.serialization import UtcDatetime
from app.utils.date_util import now_brasilia

class WrappedInput(BaseModel):
    """Mês do wrapped. O que não vier é o atual, de Brasília; nulo não é "não veio"."""
    month: StrictInt = Field(default_factory=lambda: now_brasilia().month, ge=1, le=12)
    year: StrictInt = Field(default_factory=lambda: now_brasilia().year, ge=1)

class WrappedOutput(BaseModel):
    """Situação do wrapped de um mês. Sem generated_at, ele ainda não foi gerado."""
    model_config = ConfigDict(from_attributes=True)
    month: int
    year: int
    is_generating: bool = False
    generated_at: Optional[UtcDatetime] = None
    post_id: Optional[UUID4] = None
    post_slug: Optional[str] = None
    post_status: Optional[str] = None
    playlist_url: Optional[str] = None
    playlist_status: Optional[str] = None

class WrappedResult(WrappedOutput):
    # CREATED: rascunho novo; UPDATED: refeito, porque ninguém mexeu nele; KEPT: não foi tocado
    post_action: Literal['CREATED', 'UPDATED', 'KEPT']
