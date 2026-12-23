from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, StrictInt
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
    playlist_url: Optional[str] = None
    playlist_status: Optional[str] = None
