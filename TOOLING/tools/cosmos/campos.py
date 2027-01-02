"""
Os campos de cada tipo e o que cada um aceita (Acervo §7.8).

Uma prioridade inventada ou um `prazo=` no lugar de `due_date=` era gravado sem
aviso, e a lista, o painel e o resumo do dia ignoravam o item. Aqui o valor inválido
é recusado, e o nome parecido com um campo que existe também.
"""
from __future__ import annotations

import datetime as _dt
import difflib
from functools import lru_cache

from . import ids, repeticao
from .repo import ErroCosmos

RISCOS = ("A0", "A1", "A2", "A3", "A4")
NIVEIS = ("low", "medium", "high")

DATAS = {"due_date", "start_date", "target_date", "date", "valid_from", "valid_to", "expires_at",
         "decided_at", "requested_at", "repeat_from", "period_start", "period_end"}
ESCOLHAS = {
    "priority": ("critical", "high", "normal", "low"),
    "repeat": repeticao.PERIODOS,
    "execution": ("any", "cloud", "local"),
    "privacy": ("cloud_allowed", "local_only"),
    "authority": tuple(sorted(ids.AUTHORITY)),
    "autonomy": ("manual", "assisted", "proactive", "autonomous"),
    "health": ("green", "yellow", "red"),
    "blocked_reason": tuple(sorted(ids.BLOCKED_REASONS)),
    "risk_hint": RISCOS, "max_risk": RISCOS, "risk_class": RISCOS,
    "probability": NIVEIS, "impact": (*NIVEIS, "critical"),
    "relation": ("blocks", "blocked_by", "depends_on", "precedes", "follows", "related_to"),
}
NOMES_ANTIGOS = {"priority": {"medium": "normal"}}

COMUNS = {
    "id", "type", "schema_version", "title", "status", "created_at", "updated_at", "created_by",
    "updated_by", "authority", "valid_from", "valid_to", "relations", "conflicts", "provenance",
    "migrated_to", "migrated_from", "privacy", "execution", "sensitive", "area", "other_areas",
    "project", "has_conflict", "evidence", "capture", "owner", "origin", "context", "risk_class", "file",
}
POR_TIPO = {
    "project": {"owner_agent", "objective", "start_date", "target_date", "repository", "health", "scope",
                "constraints", "assumptions"},
    "milestone": {"target_date", "criteria_of_done", "dependencies", "deliverables"},
    "task": {"priority", "parent_task", "milestone", "assigned_agent", "estimate", "start_date", "due_date",
             "depends_on", "blocks", "acceptance_criteria", "definition_of_ready", "definition_of_done",
             "risks", "autonomy", "risk_hint", "model_policy", "claimed_by", "lease_until", "current_run",
             "blocked_reason", "repeat", "repeat_from", "repeat_day", "next_task"},
    "dependency": {"from", "relation", "to", "reason"},
    "risk": {"probability", "impact", "score", "mitigation", "contingency", "triggers"},
    "deliverable": {"due_date", "acceptance_criteria", "artifact_refs"},
    "meeting": {"date", "participants", "agenda", "decisions", "actions"},
    "decision": {"alternatives", "decided_by", "outcome", "approval"},
    "deadline": {"due_date", "date"},
    "person": {"relationship", "birthday"},
    "habit": {"times_per_week"},
    "review": {"focus", "period_start", "period_end"},
}
# O nome que a pessoa ou a IA escreve, e o campo que existe.
APELIDOS = {
    "due": "due_date", "deadline": "due_date", "prazo": "due_date", "vencimento": "due_date",
    "prioridade": "priority", "situacao": "status", "situação": "status", "estado": "status",
    "titulo": "title", "título": "title", "projeto": "project", "project_id": "project", "area_id": "area",
    "areas": "other_areas", "contexto": "context", "alternativas": "alternatives", "resultado": "outcome",
    "aniversario": "birthday", "aniversário": "birthday", "parent": "parent_task",
    "repete": "repeat", "repetir": "repeat", "recurrence": "repeat", "recorrencia": "repeat",
    "recorrência": "repeat", "foco": "focus", "focos": "focus",
}


def conhecidos(tipo: str) -> set[str]:
    return COMUNS | POR_TIPO.get(tipo, set())


@lru_cache(maxsize=None)
def pretendido(tipo: str, campo: str) -> str:
    """O campo que existe e que este nome parece querer dizer, ou vazio."""
    existem = conhecidos(tipo)
    # Nos tipos do runtime quem escreve é o kit, com campos próprios de cada versão.
    if campo in existem or ids.PASTAS.get(tipo, "").startswith("runtime/"):
        return ""
    apelido = APELIDOS.get(campo.lower(), "")
    if apelido in existem:
        return apelido
    return next(iter(difflib.get_close_matches(campo.lower(), sorted(existem), n=1, cutoff=0.85)), "")


def data(texto: str, campo: str = "due_date") -> str:
    """Data ilegível não vira prazo: a lista e o painel a ignorariam sem avisar."""
    if texto:
        try:
            _dt.datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
        except ValueError:
            nome = "prazo inválido" if campo == "due_date" else f"data inválida em `{campo}`"
            raise ErroCosmos(f"{nome}: `{texto}`; use AAAA-MM-DD", "schema")
    return texto


def conferir(tipo: str, campo: str, valor):
    """O valor como deve ser gravado, ou a recusa que diz o que vale. Vazio limpa o campo."""
    if valor in (None, ""):
        return valor
    if campo in DATAS:
        return data(valor, campo)
    if campo == "times_per_week":
        if str(valor) not in map(str, range(1, 8)):
            raise ErroCosmos("`times_per_week` é um número de 1 a 7", "schema")
        return int(valor)
    if tipo == "approval" and campo == "risk":
        validos = RISCOS
    elif (validos := ESCOLHAS.get(campo)) and isinstance(valor, str):
        valor = NOMES_ANTIGOS.get(campo, {}).get(valor, valor)
    if validos and valor not in validos:
        raise ErroCosmos(f"`{campo}: {valor}` não existe; use {', '.join(validos)}", "schema")
    return valor
