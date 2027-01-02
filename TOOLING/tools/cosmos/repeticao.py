"""
Tarefas que se repetem (Acervo §8.3.1).

Não há agendador: concluir uma tarefa com `repeat` cria a seguinte, e é só isso. Duas
datas contam: a do prazo, que a pessoa adia à vontade, e `repeat_from`, o dia em que
esta vez deveria cair, que mantém a série no lugar.
"""
from __future__ import annotations

import calendar
import copy
import datetime as _dt
import re
from typing import Iterator

from . import ids
from .repo import ErroCosmos

_DIAS = {"daily": 1, "weekdays": 1, "weekly": 7, "biweekly": 14}
_MESES = {"monthly": 1, "quarterly": 3, "yearly": 12}
PERIODOS = (*_DIAS, *_MESES)

# O que é desta vez, e não da tarefa.
_SO_DESTA_VEZ = ("claimed_by", "lease_until", "current_run", "blocked_reason", "next_task", "evidence",
                 "start_date", "capture", "relations", "conflicts", "migrated_from")


def _datas(periodo: str, inicio: _dt.date, dia: int) -> Iterator[_dt.date]:
    """As vezes da série depois de `inicio`."""
    if passo := _DIAS.get(periodo):
        while True:
            inicio += _dt.timedelta(days=passo)
            if periodo != "weekdays" or inicio.weekday() < 5:
                yield inicio
    n = 0
    while True:
        n += _MESES[periodo]
        ano, mes = divmod(inicio.year * 12 + inicio.month - 1 + n, 12)
        yield _dt.date(ano, mes + 1, min(dia, calendar.monthrange(ano, mes + 1)[1]))


def proxima(periodo: str, inicio: _dt.date, depois: _dt.date, dia: int = 0) -> _dt.date:
    """A primeira vez da série depois de `depois`: quem atrasou não recebe outra já vencida."""
    return next(d for d in _datas(periodo, inicio, dia or inicio.day) if d > depois)


def _data(valor) -> _dt.date | None:
    try:
        return _dt.date.fromisoformat(str(valor or "")[:10])
    except ValueError:
        return None


def ancorar(fm: dict) -> None:
    """Ao dizer que a tarefa se repete, o prazo de agora passa a ser o dia da série."""
    for campo in ("repeat_from", "repeat_day"):
        fm.pop(campo, None)
    if not fm.get("repeat"):
        fm.pop("repeat", None)
        return
    prazo = _data(fm.get("due_date"))
    if not prazo:
        raise ErroCosmos("tarefa que se repete precisa de um prazo: é dele que sai a data da "
                         "próxima; use `--due-date AAAA-MM-DD`", "schema")
    fm["repeat_from"] = prazo.isoformat()
    if prazo.day > 28 and fm["repeat"] in _MESES:
        fm["repeat_day"] = prazo.day        # fevereiro não encurta os meses seguintes


def seguinte(fm: dict, corpo: str, hoje: _dt.date, ator: str) -> tuple[dict, str] | None:
    """A próxima tarefa da série, ou None se esta não se repete."""
    if fm.get("repeat") not in PERIODOS:
        return None
    desta = _data(fm.get("repeat_from")) or _data(fm.get("due_date")) or hoje
    dia = fm.get("repeat_day")
    data = proxima(fm["repeat"], desta, max(desta, _data(fm.get("due_date")) or desta, hoje),
                   dia if isinstance(dia, int) and 28 < dia < 32 else 0)
    nova = {k: copy.deepcopy(v) for k, v in fm.items() if k not in _SO_DESTA_VEZ}
    agora = ids.agora()
    nova.update({"id": ids.novo_id("task"), "status": "todo", "created_at": agora, "updated_at": agora,
                 "created_by": ator, "updated_by": ator, "due_date": data.isoformat(),
                 "repeat_from": data.isoformat(), "relations": [], "conflicts": [], "has_conflict": False,
                 "claimed_by": "", "lease_until": "", "blocked_reason": "", "evidence": {}})
    return nova, re.sub(r"(?m)^(\s*[-*+] \[)[xX]\]", r"\1 ]", corpo)
