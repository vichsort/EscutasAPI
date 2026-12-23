"""
Fuso do projeto. O banco grava em UTC (colunas DateTime sem fuso), mas o dia e o mês de uma
review são sempre os de Brasília, para todos os usuários. Toda conversão passa por aqui.
"""
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import Date, and_, cast, func
from app.exceptions import BusinessRuleError

BRASILIA = ZoneInfo('America/Sao_Paulo')

def now_brasilia() -> datetime:
    """O "agora" em Brasília; use para saber o dia ou o mês atual."""
    return datetime.now(BRASILIA)

def to_brasilia(value: datetime) -> datetime:
    """Converte um valor vindo do banco (UTC sem fuso) para o horário de Brasília."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(BRASILIA)

def brasilia_day_to_utc(day: date) -> datetime:
    """
    Instante que representa um dia escolhido sem horário: meio-dia em Brasília.
    Longe da meia-noite, o dia é o mesmo em UTC e na maioria dos fusos, e o horário existe
    mesmo nos dias em que o horário de verão pulava a meia-noite.
    """
    return datetime.combine(day, time(12), tzinfo=BRASILIA).astimezone(timezone.utc)

def brasilia_date(column):
    """Expressão SQL com o dia de Brasília de uma coluna gravada em UTC."""
    return cast(func.timezone(BRASILIA.key, func.timezone('UTC', column)), Date)

def in_brasilia_month(column, month: int, year: int):
    """Filtro SQL: a coluna (em UTC) está no mês de Brasília, de [início do mês, início do próximo)."""
    try:
        month, year = int(month), int(year)
        start = datetime(year, month, 1, tzinfo=BRASILIA)
        end = datetime(year + month // 12, month % 12 + 1, 1, tzinfo=BRASILIA)
    except (TypeError, ValueError, OverflowError):
        raise BusinessRuleError("Mês ou ano inválido.")

    start_utc, end_utc = (limit.astimezone(timezone.utc).replace(tzinfo=None) for limit in (start, end))
    return and_(column >= start_utc, column < end_utc)
