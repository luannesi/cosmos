"""
Revisão da semana (Acervo §7.3.3).

`preparar` só lê: junta o que andou, o que parou e o que vem, para a conversa de
revisão começar dos fatos. O que a pessoa decide vira uma entidade `review`, com os
focos da semana seguinte.
"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

from . import areas, captura, entidades, ids, registros
from .repo import ErroCosmos

DIAS = 7
DIAS_PARADO = 14        # projeto ou tarefa em andamento sem mudança
DIAS_DE_FOCO = 14       # um foco mais velho que isto é de uma semana que já passou
MAX_FOCOS = 3
CONTA_COMO_CRIADO = ("task", "project", "decision", "note", "source", "meeting", "person")


def hoje(repo: Path) -> _dt.date:
    return _dt.datetime.now(captura.fuso_da_pessoa(repo)).date()


def periodo(fim: _dt.date, dias: int = DIAS) -> tuple[str, str]:
    return (fim - _dt.timedelta(days=dias - 1)).isoformat(), fim.isoformat()


def titulo(inicio: str, fim: str) -> str:
    return "Semana de {:%d/%m} a {:%d/%m}".format(*map(_dt.date.fromisoformat, (inicio, fim)))


def conferir_focos(repo: Path, valor) -> list[str]:
    focos = list(dict.fromkeys(x.strip() for v in (valor if isinstance(valor, list) else [valor])
                               for x in str(v).split(",") if x.strip()))
    if len(focos) > MAX_FOCOS:
        raise ErroCosmos("a semana tem no máximo três focos; o resto continua nas listas", "schema")
    for eid in focos:
        if not entidades.achar(repo, eid):
            raise ErroCosmos(f"`{eid}` não existe; o foco é um item do cérebro", "reference")
    return focos


def _dia(valor, fuso) -> str:
    try:
        quando = _dt.datetime.fromisoformat(str(valor or "").replace("Z", "+00:00"))
    except ValueError:
        return ""
    return (quando.astimezone(fuso) if quando.tzinfo else quando).date().isoformat()


def _linha(fm: dict, **mais) -> dict:
    return {**{k: fm[k] for k in ("id", "title", "status", "due_date", "priority", "project", "area") if fm.get(k)},
            **mais}


def ultima(lidos: list[dict]) -> dict | None:
    """A revisão em uso mais recente."""
    return max((f for f in lidos if f.get("type") == "review" and f.get("status") != "archived"),
               key=lambda f: (str(f.get("period_end") or ""), str(f.get("created_at") or "")), default=None)


def focos(lidos: list[dict], dia: str) -> list[dict]:
    """Os focos desta semana que ainda estão em aberto."""
    rev = ultima(lidos)
    limite = (_dt.date.fromisoformat(dia) - _dt.timedelta(days=DIAS_DE_FOCO)).isoformat()
    if not rev or str(rev.get("period_end") or "") < limite:
        return []
    por_id = {f.get("id"): f for f in lidos}
    return [_linha(f) for eid in areas.lista(rev.get("focus")) if (f := por_id.get(eid))
            and f.get("status") not in ids.ENCERRADAS]


def preparar(repo: Path, dias: int = DIAS) -> dict:
    fuso, fim = captura.fuso_da_pessoa(repo), hoje(repo)
    desde, ate = periodo(fim, dias)
    parado, proximos = (fim - _dt.timedelta(days=DIAS_PARADO)).isoformat(), (fim + _dt.timedelta(days=7)).isoformat()
    mapa = areas.mapa(repo)
    lidos = [(fm, corpo) for _, fm, corpo in entidades.legiveis(repo) if not mapa.dorme(fm)]
    so_fm = [fm for fm, _ in lidos]
    citados = {str(ref) for fm in so_fm for ref in entidades.fontes(fm)}

    def no_periodo(valor) -> bool:
        return desde <= _dia(valor, fuso) <= ate

    def do_tipo(tipo: str) -> list[dict]:
        return [fm for fm in so_fm if fm.get("type") == tipo]

    abertas = sorted((t for t in do_tipo("task") if t.get("status") not in ids.ENCERRADAS),
                     key=lambda t: str(t.get("due_date") or "9999"))
    mexido: dict[str, str] = {}         # um projeto anda quando algo dele anda
    for fm in so_fm:
        for alvo in {fm.get("id"), fm.get("project")} - {"", None}:
            mexido[alvo] = max(mexido.get(alvo, ""), _dia(fm.get("updated_at"), fuso))
    em_curso = [p for p in do_tipo("project") if p.get("status") in ("active", "blocked")] + \
               [t for t in abertas if t.get("status") in ("in_progress", "blocked", "review")]
    espera = [fm for fm in do_tipo("inbox") if entidades.pendente_no_inbox(fm, citados)]
    rev, por_id = ultima(so_fm), {fm.get("id"): fm for fm in so_fm}
    return {
        "period_start": desde, "period_end": ate,
        "done": [_linha(f) for f in so_fm if f.get("type") in ("task", "project", "milestone", "deliverable")
                 and f.get("status") in ("done", "completed", "delivered", "accepted") and no_periodo(f.get("updated_at"))],
        "created": {t: l for t in CONTA_COMO_CRIADO
                    if (l := [_linha(f) for f in do_tipo(t) if no_periodo(f.get("created_at"))])},
        "overdue": [_linha(t) for t in abertas if str(t.get("due_date") or "9999")[:10] < ate],
        "next_days": [_linha(t) for t in abertas if ate <= str(t.get("due_date") or "")[:10] <= proximos],
        "stalled": sorted((_linha(f, days=(fim - _dt.date.fromisoformat(d)).days) for f in em_curso
                           if (d := mexido.get(f.get("id"))) and d <= parado), key=lambda i: -i["days"]),
        "open_decisions": [_linha(d) for d in do_tipo("decision") if d.get("status") in ("proposed", "analyzed")],
        "habits": [{"id": fm["id"], "title": fm.get("title"), "done": sum(desde <= d <= ate for d in registros.dias(corpo)),
                    "goal": round(registros.meta(fm) * dias / 7)}
                   for fm, corpo in lidos if fm.get("type") == "habit" and fm.get("status") == "active"],
        "inbox": {"waiting": len(espera), "oldest": min((_dia(f.get("created_at"), fuso) for f in espera), default="")},
        "last_review": rev and {"id": rev["id"], "title": rev.get("title"), "period_end": str(rev.get("period_end") or ""),
                                "focus": [_linha(por_id[e]) for e in areas.lista(rev.get("focus")) if e in por_id]},
    }
