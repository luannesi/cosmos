"""Comandos de agentes, modelos e cota (Runtime §38)."""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

from . import agentes, entidades, gateway, guarda, ledger, operacao
from .cmd_guarda import avaliar
from .execucao import ator_do_evento, evt, executor_local, policies, rebaixar_automacoes, registry
from .gravacao import commit, saida
from .repo import ErroCosmos, Identidade


def cmd_agent_list(repo: Path, args) -> None:
    agentes = registry(repo)
    if args.kind:
        agentes = [a for a in agentes if a.get("kind") == args.kind]
    if args.capability:
        agentes = [a for a in agentes if args.capability in (a.get("capabilities") or [])]
    if args.id:
        agentes = [a for a in agentes if a.get("id") == args.id]
    saida(agentes)


def cmd_agent_sync(repo: Path, ident: Identidade, args) -> None:
    """
    Gera os bindings de `.claude/agents/` a partir do registry.

    §41: trocar o registry de modelos inteiro não pode exigir editar agente
    nenhum — por isso o binding é derivado do registry, e o registry não conhece
    provedor, modelo nem gateway.
    """
    destino = repo / ".claude" / "agents"
    destino.mkdir(parents=True, exist_ok=True)
    for a in registry(repo):
        (destino / f"{a['id']}.md").write_text(
            f"---\nname: {a['id']}\nkind: {a.get('kind')}\n"
            f"model_policy: {a.get('model_policy')}\n"
            f"autonomy_ceiling: {a.get('autonomy_ceiling')}\n---\n"
            f"# {a.get('name', a['id'])}\n\nGerado de runtime/agents/registry.yaml "
            f"por `cosmos agent sync` — derivado, não editar.\n",
            encoding="utf-8", newline="\n")
    saida({"synced": len(registry(repo))})


def cmd_agent_run(repo: Path, ident: Identidade, args) -> None:
    """
    Executa (ou simula) um agente.

    `--attempt` existe para o AT-22: a negação tem de partir do LOOP do worker,
    não de um `cosmos guard` avulso. Uma implementação cujo loop simplesmente não
    chamasse o guard passaria num teste que só compara dois `guard`.
    """
    alvo = next((a for a in registry(repo) if a["id"] == args.agente), None)
    if not alvo:
        raise ErroCosmos(f"agente `{args.agente}` não consta no registry", "reference")

    if args.attempt:
        argv = args.attempt.split()
        if argv[:1] and argv[0] not in guarda.ACOES_DE_ESCRITA:
            argv = [args.attempt]       # a linha como o shell a leria
        permitido, motivo = avaliar(repo, argv)
        evt(repo, ident, action="guard.deny" if not permitido else "guard.allow",
            risk_class="A1", level="warning" if not permitido else "info",
            summary=f"{args.agente}: {guarda.resumo(argv)}")
        commit(repo, ident, "registra tentativa do loop do worker")
        if not permitido:
            raise ErroCosmos(f"loop do worker negou: {motivo}", "policy")
        saida({"agent": args.agente, "attempt": args.attempt, "allowed": True})
        return

    ctx = {"agent": args.agente, "dry_run": bool(args.dry_run),
           "requires_session_state": False,
           "autonomy_ceiling": alvo.get("autonomy_ceiling")}
    if args.handoff:
        _, fm, _ = entidades.carregar(repo, args.handoff)
        ctx.update({"task_id": fm.get("task"), "objective": fm.get("objective"),
                    "context_refs": fm.get("context_refs", []),
                    "constraints": fm.get("constraints", [])})
    saida(ctx)


def cmd_agent_gravar(repo: Path, ident: Identidade, args) -> None:
    """§8.5: o registro é protegido, e dar limites a um agente é da pessoa."""
    if not ident.eh_humano:
        raise ErroCosmos("só o proprietário cria ou muda um agente (§8.5)", "policy")
    feito = agentes.gravar(repo, ator_do_evento(ident), args, getattr(args, "agente", ""))
    evt(repo, ident, action=f"agent.{args.sub}", entity_id=feito["id"], risk_class="A4")
    commit(repo, ident, f"{'cria' if args.sub == 'create' else 'muda'} {feito['id']}")
    saida(feito)


def cmd_model_route(repo: Path, ident: Identidade, args) -> None:
    """
    §21.3 — ordem determinística: (1) `local_only` só `locality: local`;
    (2) descartar fontes desabilitadas ou esgotadas; (3) `cost_preference`;
    (4) `tier_preference`; (5) fallback no próximo candidato.
    """
    reg = policies(repo, "model-registry.yaml").get("models", [])
    pol = policies(repo, "model-policy.yaml").get("policies", {})
    quotas = policies(repo, "quotas.yaml")
    habilitadas = {s["id"] for s in quotas.get("budget_sources", []) if s.get("enabled")}
    habilitadas.add("local")

    nome_policy = args.policy or ""
    local_only = False
    if args.task:
        _, fm, _ = entidades.carregar(repo, args.task)
        local_only = fm.get("privacy") == "local_only"
        nome_policy = nome_policy or fm.get("model_policy") or "area-owner"

    if local_only and not executor_local(ident):
        raise ErroCosmos(
            "§21.3 passo 1: tarefa `local_only` nunca é roteada por runtime na "
            "nuvem — o conteúdo não pode ser processado fora da máquina", "privacy")

    regra = pol.get(nome_policy, {})
    minimo = regra.get("minimum_tier", "low")
    ordem_tier = ["low", "mid", "high"]
    aceitos = ordem_tier[ordem_tier.index(minimo):]

    candidatos = [m for m in reg
                  if m.get("tier") in aceitos
                  and m.get("budget_source") in habilitadas
                  and (not local_only or m.get("locality") == "local")]
    if not candidatos:
        raise ErroCosmos(
            f"nenhum modelo elegível para a policy `{nome_policy}` "
            f"(mínimo `{minimo}`{', local_only' if local_only else ''}) — "
            "a tarefa fica `blocked(no_model_capacity)`, sem escape automático",
            "policy")

    prefere = regra.get("cost_preference", "subscription")
    candidatos.sort(key=lambda m: (
        0 if m.get("cost_model") == prefere else 1,
        ordem_tier.index(m.get("tier", "low")),      # menor tier suficiente
    ))
    escolhido = candidatos[0]
    saida({"policy": nome_policy, "tier": escolhido["tier"],
           "model_id": escolhido["id"], "locality": escolhido.get("locality"),
           "budget_source": escolhido.get("budget_source"),
           "dry_run": bool(args.dry_run)})


def cmd_model_list(repo: Path, args) -> None:
    reg = policies(repo, "model-registry.yaml").get("models", [])
    quotas = policies(repo, "quotas.yaml")
    habilitadas = {s["id"] for s in quotas.get("budget_sources", []) if s.get("enabled")}
    habilitadas.add("local")
    saida([dict(m, enabled=m.get("budget_source") in habilitadas) for m in reg])


def cmd_model_call(repo: Path, ident: Identidade, args) -> None:
    """
    Roteia e chama. Sem credencial declarada, falha com mensagem explícita —
    nunca cai em outro modelo em silêncio (§21.5).
    """
    reg = policies(repo, "model-registry.yaml").get("models", [])
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cmd_model_route(repo, ident, argparse.Namespace(
            policy=args.policy, task=args.task, dry_run=True, formato="json"))
    rota = json.loads(buf.getvalue())
    modelo = next((m for m in reg if m["id"] == rota["model_id"]), None)
    if not modelo:
        raise ErroCosmos(f"modelo `{rota['model_id']}` sumiu do registry", "reference")
    try:
        resp = gateway.chamar(modelo, args.prompt or "", dry_run=bool(args.dry_run))
    except gateway.ErroGateway as exc:
        raise ErroCosmos(str(exc), "policy")
    with operacao.Operacao(repo):       # só agora: a chamada pode levar minutos
        evt(repo, ident, action="model.call", risk_class="A1",
            summary=f"{resp.modelo} {resp.tokens_entrada}+{resp.tokens_saida} tokens")
        commit(repo, ident, f"chamada de modelo {resp.modelo}")
    saida({**rota, **resp.dict()})


def acoes_de_hoje(repo: Path) -> int:
    hoje = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    return sum(1 for e in ledger.ler(repo) if e.get("ts", "").startswith(hoje)
               and not str(e.get("actor", "")).startswith("human:"))


def cmd_quota_status(repo: Path, ident: Identidade, args) -> None:
    quotas = policies(repo, "quotas.yaml").get("global", {})
    maximo = int(quotas.get("max_autonomous_actions_per_day", 0))
    usadas = acoes_de_hoje(repo)
    excedida = usadas >= maximo
    if excedida and quotas.get("on_exceeded") == "degrade_to_propose":
        with operacao.Operacao(repo):
            rebaixar_automacoes(repo, ident, "quota")
    saida({"used": usadas, "max": maximo, "exceeded": excedida,
           "on_exceeded": quotas.get("on_exceeded")})
