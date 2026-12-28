"""Período da tierlist: formatos aceitos e a chave única de cada período."""
from datetime import date

import pytest

from app.utils.period_util import parse_period


@pytest.mark.parametrize("texto, chave, inicio, fim, nome", [
    ("all", "all", None, None, "Sempre"),
    ("2026", "2026", date(2026, 1, 1), date(2026, 12, 31), "2026"),
    ("2024-02", "2024-02", date(2024, 2, 1), date(2024, 2, 29), "Fevereiro de 2024"),
    ("2026-12-01_2026-12-07", "2026-12-01_2026-12-07", date(2026, 12, 1), date(2026, 12, 7),
     "01/12/2026 a 07/12/2026"),
    # O mesmo período tem sempre a mesma chave
    ("2026-12-01_2026-12-31", "2026-12", date(2026, 12, 1), date(2026, 12, 31), "Dezembro de 2026"),
    ("2026-01-01_2026-12-31", "2026", date(2026, 1, 1), date(2026, 12, 31), "2026"),
    ("2025-12-01_2026-12-31", "2025-12-01_2026-12-31", date(2025, 12, 1), date(2026, 12, 31),
     "01/12/2025 a 31/12/2026"),
])
def test_periodo_valido(texto, chave, inicio, fim, nome):
    periodo = parse_period(texto)

    assert (periodo.key, periodo.start, periodo.end, periodo.label) == (chave, inicio, fim, nome)


@pytest.mark.parametrize("texto", [
    "", "sempre", "26", "2026-13", "2026-00", "2026-1", "0000", "1899", "2101", "2026-02-30_2026-03-01",
    "2026-12-07_2026-12-01", "2026-12-01", "2026-12-01_", "2026\n", "٢٠٢٦",
])
def test_periodo_invalido(texto):
    with pytest.raises(ValueError):
        parse_period(texto)
