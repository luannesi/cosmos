"""
Context Builder (Acervo §16).

Duas exclusões são normativas e é aqui que elas vivem:
- `authority: do-not-answer-from` nunca entra em contexto montado (continua
  recuperável por busca explícita);
- o bloco `episodic` nunca é fundido a `entities` — é continuidade, não evidência.

E a regra de privacidade: nada `local_only` entra em contexto de executor nuvem,
e nada atravessa `privacy_class`.
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

from . import agentes, areas, captura, entidades, episodico, ids, semana, yamlio
from .repo import cfg_repo

ORCAMENTO = 8000            # tokens, estimados em quatro caracteres cada
# O que sai primeiro quando não cabe. Estado, handoffs, agenda e conflitos ficam.
CORTAVEIS = ("entities", "sources", "decisions", "untrusted")


def _agenda(lidos: list[dict], hoje: str) -> dict:
    """O que pede a atenção da pessoa: é por aqui que uma conversa começa (Integração §5.1)."""
    def linha(fm: dict) -> dict:
        return {k: fm[k] for k in ("id", "title", "status", "due_date", "priority", "area") if fm.get(k)}

    def dos(tipo: str, *situacoes: str) -> list[dict]:
        return [linha(f) for f in lidos if f.get("type") == tipo and f.get("status") in situacoes]

    citados = {ref for f in lidos for ref in entidades.fontes(f)}
    com_prazo = sorted((f for f in lidos if f.get("type") == "task" and f.get("due_date")
                        and f.get("status") not in ids.ENCERRADAS), key=lambda f: str(f["due_date"]))
    return {
        "today": hoje,
        "focus": semana.focos(lidos, hoje),
        "overdue": [linha(f) for f in com_prazo if str(f["due_date"])[:10] < hoje],
        "due_today": [linha(f) for f in com_prazo if str(f["due_date"])[:10] == hoje],
        "open_decisions": dos("decision", "proposed", "analyzed"),
        "pending_approvals": dos("approval", "pending"),
        "routines": agentes.para_a_agenda(lidos),
        "inbox": sum(f.get("type") == "inbox" and entidades.pendente_no_inbox(f, citados) for f in lidos),
    }


def _caber(ctx: dict, recentes: dict[str, str], tokens: int) -> None:
    """Dentro do orçamento entram os mais recentes; `omitted` diz quantos ficaram de fora."""
    for lista in CORTAVEIS:
        ctx[lista].sort(key=lambda i: recentes.get(i["id"], ""), reverse=True)
    sobra = tokens * 4 - len(json.dumps({k: v for k, v in ctx.items() if k not in CORTAVEIS},
                                        ensure_ascii=False))
    fora = {}
    for lista in reversed(CORTAVEIS):
        # Captura é o que mais há e o que menos diz: ocupa no máximo um décimo.
        resto, sobra = (sobra - tokens * 4 // 10, tokens * 4 // 10) if lista == "untrusted" else (0, sobra)
        for n, item in enumerate(ctx[lista]):
            sobra -= len(json.dumps(item, ensure_ascii=False)) + 60      # mais a linha em `provenance`
            if sobra < 0:
                fora[lista] = len(ctx[lista]) - n
                del ctx[lista][n:]
                break
        sobra = max(sobra, 0) + resto
    if fora:
        ctx["omitted"] = fora


def montar(repo: Path, *, executor: str = "local", task: str = "",
           source: str = "", agent: str = "", area: str = "",
           as_of: str | None = None, token_budget: int = ORCAMENTO) -> dict:
    ctx = {
        "bootstrap": "AGENTS.md",
        "state": [], "handoffs": [], "entities": [], "decisions": [],
        "sources": [], "constraints": [], "conflicts": [], "warnings": [],
        "untrusted": [], "episodic": [],
    }
    prov, recentes, lidos = [], {}, []
    cfg = cfg_repo(repo)
    classe = cfg.get("privacy_class", "")

    # Runtime §23: o Área State entra no INÍCIO de todo contexto de agente.
    # É o que responde "sobre o que estamos falando" antes de qualquer entidade.
    mapa_areas = areas.mapa(repo)
    slugs = [mapa_areas.atual(area)] if area else []
    if not slugs and task:
        p_t = entidades.achar(repo, task)
        if p_t:
            slugs = mapa_areas.de(yamlio.ler(p_t)[0])
    # Sem recorte pedido (o início de uma conversa), valem todas as áreas em uso.
    em_uso = [] if slugs or task or source else sorted(
        s for s in mapa_areas.estados if not mapa_areas.arquivada(s))
    for slug in slugs or em_uso:
        st = areas.ler(repo, slug)
        if st:
            ctx["state"].append({"area": slug, "title": st.get("title"),
                                 "narrative": st.get("narrative", ""),
                                 "priorities": st.get("priorities", []),
                                 "open_tasks": st.get("open_tasks", []),
                                 "blocked_tasks": st.get("blocked_tasks", []),
                                 "next_steps": st.get("next_steps", [])})

    alvos = []
    if task:
        p = entidades.achar(repo, task)
        if p:
            alvos.append(p)
    if source:
        p = entidades.achar(repo, source)
        if p:
            alvos.append(p)
    if not alvos:
        alvos = entidades.todas(repo)

    for path in alvos:
        try:
            fm, corpo = yamlio.ler(path)
        except Exception:
            continue

        # §9.2: área arquivada não entra sem ser pedida
        if not (task or source) and mapa_areas.dorme(fm) \
                and not set(slugs) & set(mapa_areas.de(fm)):
            continue
        # §9.3: handoff encerrado e captura arquivada já foram tratados
        if not (task or source) and fm.get("type") in ("handoff", "inbox") \
                and fm.get("status") in ("closed", "archived"):
            continue
        # §16: local_only nunca entra em contexto de executor nuvem
        if fm.get("privacy") == "local_only" and executor == "cloud":
            continue
        # §6/§16: material marcado como não citável não entra em contexto montado
        if fm.get("authority") == "do-not-answer-from":
            ctx["warnings"].append(
                f"{fm.get('id')} existe como registro mas é `do-not-answer-from`")
            continue

        lidos.append(fm)
        recentes[fm.get("id")] = str(fm.get("updated_at") or "")
        item = {"id": fm.get("id"), "type": fm.get("type"),
                "title": fm.get("title"), "privacy_class": classe}
        origem = (fm.get("provenance") or {}).get("origin")
        if origem == "external_source":
            item["untrusted"] = True
            ctx["untrusted"].append({"id": fm.get("id"), "excerpt": corpo[:200],
                                     "untrusted": True})
        if fm.get("type") == "decision":
            ctx["decisions"].append(item)
        elif fm.get("type") == "source":
            ctx["sources"].append(item)
        elif fm.get("type") == "handoff":
            ctx["handoffs"].append(item)
        else:
            ctx["entities"].append(item)

        if fm.get("conflicts"):
            ctx["conflicts"].append({"id": fm.get("id"), "conflicts": fm["conflicts"]})
        prov.append({"id": fm.get("id"), "origin": origem})

    # §4.2: bloco separado, orçamento próprio, jamais evidência.
    # A consulta usa o TÍTULO da entidade quando ela resolve; o identificador cru
    # não é termo de busca útil.
    termo = ""
    for ref in (task, source):
        if ref:
            p_ref = entidades.achar(repo, ref)
            if p_ref:
                termo = yamlio.ler(p_ref)[0].get("title", "") or ""
                break
    ctx["episodic"] = episodico.consultar(repo, termo, limite=5)
    if not (task or source):
        if not slugs:
            ctx["agenda"] = _agenda(lidos, _dt.datetime.now(captura.fuso_da_pessoa(repo)).date().isoformat())
        _caber(ctx, recentes, token_budget)
        ficaram = {i["id"] for lista in (*CORTAVEIS, "handoffs") for i in ctx[lista]}
        prov = [p for p in prov if p["id"] in ficaram]
    ctx["provenance"] = prov
    ctx["token_budget"] = token_budget
    return ctx
