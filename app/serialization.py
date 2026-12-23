"""
Formato único de data nas respostas: ISO 8601 em UTC com fuso (2026-12-23T02:30:00+00:00).

As colunas são DateTime sem fuso, gravadas em UTC. Nos schemas de saída use UtcDatetime;
o que não passa por Pydantic é coberto pelo IsoJSONProvider, ligado em create_app.
"""
from datetime import datetime, timezone
from typing import Annotated
from flask.json.provider import DefaultJSONProvider
from pydantic import PlainSerializer

def iso_utc(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()

UtcDatetime = Annotated[datetime, PlainSerializer(iso_utc, return_type=str, when_used='json')]

class IsoJSONProvider(DefaultJSONProvider):
    @staticmethod
    def default(o):
        if isinstance(o, datetime):
            return iso_utc(o)
        return DefaultJSONProvider.default(o)
