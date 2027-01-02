"""IDs de entidade (Acervo §7.2) e vocabulários fechados."""
from __future__ import annotations

import datetime as _dt
import re
import secrets
import unicodedata

ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # sem 0/O/1/I
PADRAO = re.compile(r"^[A-Z]{2,4}-\d{8}-[" + ALFABETO + r"]{6}$")

# §7.2 — nome do arquivo: `ID.md` ou `ID--titulo.md`. Só o ID identifica.
_NOME = re.compile(r"^([A-Z]{2,4}-\d{8}-[" + ALFABETO + r"]{6})(?:--.*)?\.md$")
TITULO_NO_NOME = 50

# §7.3 — prefixo por tipo
PREFIXOS = {
    "project": "PRJ", "task": "TSK", "decision": "DEC", "source": "SRC",
    "approval": "APV", "automation": "AUT", "handoff": "HND", "run": "RUN",
    "session": "SES", "document": "DOC", "meeting": "MTG", "risk": "RSK",
    "milestone": "MS", "deliverable": "DLV", "dependency": "DEP",
    "deadline": "DL", "event": "EVT", "inbox": "INB", "tec": "TEC",
    "note": "NTE", "person": "PER", "habit": "HAB", "review": "REV",
}
TIPO_POR_PREFIXO = {v: k for k, v in PREFIXOS.items()}

# pasta canônica por tipo (§4.1)
PASTAS = {
    "project": "projects", "task": "tasks", "decision": "decisions",
    "source": "sources", "approval": "runtime/approvals", "automation": "runtime/automations",
    "handoff": "runtime/handoffs", "run": "runtime/runs", "session": "runtime/sessions",
    "document": "contracts", "meeting": "meetings", "risk": "risks",
    "milestone": "milestones", "deliverable": "deliverables",
    "dependency": "dependencies", "deadline": "deadlines", "inbox": "inbox",
    "tec": "decisions", "note": "wiki", "person": "people", "habit": "habits",
    "review": "reviews",
}

# §8.3 — vocabulário fechado de motivo de bloqueio
BLOCKED_REASONS = {
    "missing_checkpoint", "checkpoint_conflict", "no_local_worker",
    "no_model_capacity", "approval_rejected", "approval_expired",
    "dependency", "dependency_failed", "entity_conflict", "quota_exceeded", "manual",
}

# §7.7 — situações que cada tipo aceita; a primeira é a de quem acaba de nascer.
# O que não está aqui (área, sessão, execução, automação) é o runtime que grava.
SITUACOES = {
    "project": ("active", "idea", "planned", "blocked", "paused", "completed", "cancelled",
                "archived"),
    "milestone": ("planned", "active", "done", "cancelled"),
    "task": ("todo", "backlog", "ready", "in_progress", "blocked", "review", "done", "cancelled"),
    "dependency": ("active", "resolved", "cancelled"),
    "risk": ("open", "mitigating", "closed", "materialized"),
    "deliverable": ("planned", "in_progress", "delivered", "accepted", "rejected"),
    "decision": ("proposed", "analyzed", "approved", "decided", "rejected", "superseded",
                 "verified"),
    "approval": ("pending", "approved", "rejected", "expired"),
    "handoff": ("open", "accepted", "closed"),
    "inbox": ("raw", "candidate", "verified", "consolidated", "canonical", "archived"),
    "note": ("active", "archived"), "source": ("active", "archived"),
    "document": ("active", "archived"), "person": ("active", "archived"),
    "habit": ("active", "paused", "archived"), "review": ("active", "archived"),
}

# Estas o runtime grava sozinho (Acervo §7.4); ninguém as escolhe.
SITUACOES_DO_RUNTIME = {
    "automation": ("registered",),
    "run": ("claimed", "running", "awaiting_approval", "completed", "failed", "abandoned", "reset"),
    "session": ("open", "closed"),
}

# O que saiu das pendências: as listas não mostram, os estados não contam.
ENCERRADAS = frozenset({"done", "completed", "cancelled", "archived"})
# As de quem chegou ao fim, tenha dado certo ou não: o painel não as mostra como em aberto.
FINAIS = ENCERRADAS | {"resolved", "closed", "materialized", "delivered", "accepted", "rejected", "superseded", "approved",
                       "decided", "verified", "expired", "abandoned", "failed", "reset"}

# §6 — vocabulário fechado de autoridade da fonte
AUTHORITY = {
    "canonical", "active", "historical", "superseded", "draft",
    "fixture", "do-not-answer-from",
}

# §7.6 — predicados tipados
PREDICADOS = {"causes", "fixes", "contradicts", "supersedes"}

RISCOS = ["A0", "A1", "A2", "A3", "A4"]


# Link entre entidades no corpo: [[NTE-20260930-ABC234]], [[ID|rótulo]] ou, como
# o Obsidian completa, [[ID--titulo]].
LINK_CORPO = re.compile(r"\[\[([A-Z]{2,4}-\d{8}-[" + ALFABETO + r"]{6})(?:--[^\]|]*)?(?:\|[^\]]*)?\]\]")


def links_do_corpo(corpo: str) -> list[str]:
    """IDs referenciados por `[[ID]]` no corpo, sem repetição e em ordem."""
    return list(dict.fromkeys(LINK_CORPO.findall(corpo or "")))


def novo_id(tipo: str, quando: _dt.datetime | None = None) -> str:
    prefixo = PREFIXOS.get(tipo)
    if not prefixo:
        raise ValueError(f"tipo desconhecido: {tipo}")
    quando = quando or _dt.datetime.now(_dt.timezone.utc)
    sufixo = "".join(secrets.choice(ALFABETO) for _ in range(6))
    return f"{prefixo}-{quando:%Y%m%d}-{sufixo}"


def tipo_de(entity_id: str) -> str | None:
    return TIPO_POR_PREFIXO.get(entity_id.split("-", 1)[0])


def id_valido(entity_id: str) -> bool:
    return bool(PADRAO.match(entity_id)) and tipo_de(entity_id) is not None


def id_do_nome(nome: str) -> str | None:
    """ID no nome do arquivo, ou None se o arquivo não é uma entidade."""
    m = _NOME.match(nome)
    return m.group(1) if m and tipo_de(m.group(1)) else None


def titulo_no_nome(titulo: str) -> str:
    """
    Título em minúsculas ASCII, com hífens e no máximo 50 caracteres, cortado
    entre palavras. Vazio se nada sobrar (título sem letras latinas).
    """
    ascii_ = unicodedata.normalize("NFKD", titulo or "").encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")
    if len(s) > TITULO_NO_NOME:
        s = s[:TITULO_NO_NOME + 1]
        s = s[:s.rindex("-")] if "-" in s else s[:TITULO_NO_NOME]
    return s


def agora() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
