"""
Período de uma tierlist, no mesmo texto que o front usa na URL:
'all', '2026', '2026-12' ou '2026-12-01_2026-12-07' (dias de Brasília, com as duas pontas).
"""
import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from typing import Optional
from app.constants import MESES

MIN_YEAR, MAX_YEAR = 1900, 2100

@dataclass(frozen=True)
class Period:
    key: str
    label: str
    start: Optional[date] = None
    end: Optional[date] = None

def parse_period(text: str) -> Period:
    """
    Lê e normaliza: um intervalo que cobre exatamente um mês ou um ano vira esse mês ou ano, para
    o mesmo período ter sempre a mesma chave. ValueError se o texto não for um período.
    """
    if text == 'all':
        return Period('all', 'Sempre')

    if re.fullmatch(r'[0-9]{4}', text):
        return _between(date(int(text), 1, 1), date(int(text), 12, 31))

    if re.fullmatch(r'[0-9]{4}-[0-9]{2}', text):
        year, month = map(int, text.split('-'))
        start = date(year, month, 1)
        return _between(start, start.replace(day=monthrange(year, month)[1]))

    if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{4}-[0-9]{2}-[0-9]{2}', text):
        return _between(*map(date.fromisoformat, text.split('_')))

    raise ValueError("Período inválido.")

def _between(start: date, end: date) -> Period:
    if start > end:
        raise ValueError("O início do período vem depois do fim.")
    if start.year < MIN_YEAR or end.year > MAX_YEAR:
        raise ValueError("Período fora do intervalo aceito.")

    if start.year == end.year:
        year = start.year
        if (start.month, start.day, end.month, end.day) == (1, 1, 12, 31):
            return Period(f"{year}", f"{year}", start, end)
        if start.month == end.month and start.day == 1 and end.day == monthrange(year, end.month)[1]:
            return Period(f"{year}-{start.month:02}", f"{MESES[start.month]} de {year}", start, end)

    return Period(f"{start.isoformat()}_{end.isoformat()}", f"{start:%d/%m/%Y} a {end:%d/%m/%Y}", start, end)
