"""Datas de uma tarefa que se repete (Acervo §8.3.1)."""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.cosmos import repeticao  # noqa: E402


@pytest.mark.parametrize("periodo,inicio,depois,esperado", [
    ("daily", "2026-03-02", "2026-03-02", "2026-03-03"),
    ("weekdays", "2026-03-06", "2026-03-06", "2026-03-09"),       # sexta -> segunda
    ("weekly", "2026-03-02", "2026-03-15", "2026-03-16"),
    ("biweekly", "2026-03-02", "2026-03-02", "2026-03-16"),
    ("monthly", "2026-01-10", "2026-01-12", "2026-02-10"),
    ("monthly", "2026-01-31", "2026-01-31", "2026-02-28"),
    ("monthly", "2026-01-31", "2026-02-28", "2026-03-31"),        # fevereiro não encurta os outros
    ("quarterly", "2026-11-30", "2026-11-30", "2027-02-28"),
    ("yearly", "2024-02-29", "2026-05-01", "2027-02-28"),
    ("yearly", "2024-02-29", "2027-03-01", "2028-02-29"),
])
def test_proxima_data(periodo, inicio, depois, esperado):
    d = dt.date.fromisoformat
    assert repeticao.proxima(periodo, d(inicio), d(depois)) == d(esperado)
