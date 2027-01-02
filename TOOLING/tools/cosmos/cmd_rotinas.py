"""Comandos do que roda sozinho: rotinas, gatilhos, fluxos e avisos (Runtime §38)."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
from pathlib import Path

from . import agentes, entidades, gitops, ids, notificacao, risco, rotinas, workflows, yamlio
from .cmd_agentes import acoes_de_hoje
from .cmd_execucao import abrir_aprovacao, cmd_run_act
from .execucao import aplicar_drift, ator_do_evento, evt, exigir_ativo, policies
from .gravacao import commit, saida
from .repo import ErroCosmos, Identidade


def cmd_automation_rodar(repo: Path, ident: Identidade, args) -> None:
    """`due` roda o que está no horário; `run` roda uma agora, para experimentar (§29.1)."""
    exigir_ativo(repo)
    if aplicar_drift(repo, ident)["status"] == "broken":
        raise ErroCosmos("toolchain `broken`: nada autônomo roda (§31)", "policy")
    cota = policies(repo, "quotas.yaml").get("global", {})
    maximo = int(cota.get("max_autonomous_actions_per_day") or 0)
    so_propor = bool(maximo) and acoes_de_hoje(repo) >= maximo
    agora = rotinas.agora_da_pessoa(repo, getattr(args, "now", None))
    saida(rotinas.rodar_vencidas(repo, ident, agora, so_propor) if args.sub == "due"
          else rotinas.rodar_uma(repo, ident, args.id, agora, so_propor))


def cmd_automation_agendar(repo: Path) -> None:
    saida(agentes.agendamento(repo, shutil.which("claude")))


def cmd_automation_ligar(repo: Path, ident: Identidade, args) -> None:
    path, fm, corpo = entidades.carregar(repo, args.id)
    fm.update(enabled=args.sub == "enable", updated_at=ids.agora(), updated_by=ator_do_evento(ident))
    if fm["enabled"]:
        fm["enabled_at"] = ids.agora()          # o que passou enquanto estava desligada não roda
    yamlio.escrever(path, fm, corpo)
    evt(repo, ident, action=f"automation.{args.sub}", entity_id=args.id, risk_class="A2")
    commit(repo, ident, f"{'liga' if fm['enabled'] else 'desliga'} {args.id}")
    saida({"id": args.id, "enabled": fm["enabled"]})


def cmd_run_responder(repo: Path, ident: Identidade, args) -> None:
    saida(rotinas.responder(repo, ident, args.id, args.numero, args.sub == "accept", getattr(args, "reason", "") or ""))


ESCADA = ["shadow", "propose", "auto_notify", "auto"]


def cmd_automation(repo: Path, ident: Identidade, args) -> None:
    """§28: autonomia é conquistada pela escada; automação que executa A3 não
    passa de `propose`."""
    if args.sub == "sync":
        # Materializa a lista de automações ativas para o agendador do hosting.
        # É derivado das entidades AUT — a entidade é a fonte, isto é a view.
        itens = []
        for p2, f2, _ in entidades.legiveis(repo, sorted((repo / "runtime" / "automations").glob("AUT-*.md"))):
            itens.append({"id": f2["id"], "name": f2.get("name"),
                          "mode": f2.get("mode"), "trigger": f2.get("trigger"),
                          "interval_hours": f2.get("interval_hours", 24),
                          "enabled": bool(f2.get("enabled"))})
        destino = repo / "indexes" / "automations.json"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(sorted(itens, key=lambda i: i["id"]),
                                      ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
        commit(repo, ident, "sincroniza view de automações")
        saida({"synced": len(itens), "view": "indexes/automations.json"})
        return

    path, fm, corpo = entidades.carregar(repo, args.id)
    atual = fm.get("mode", "shadow")
    if args.sub == "promote":
        proximo = ESCADA[min(ESCADA.index(atual) + 1, len(ESCADA) - 1)]
        if fm.get("max_risk", "A1") >= "A3" and ESCADA.index(proximo) > ESCADA.index("propose"):
            raise ErroCosmos(
                "§28: automação que executa A3 não passa de `propose` — efeito "
                "sobre terceiros sempre passa pelo humano", "policy")
        if fm.get("agent") and proximo != "propose":
            if proximo == "auto":
                raise ErroCosmos("§28.4: uma rotina com agente sempre avisa do que fez; `auto_notify` é o limite", "policy")
            if not rotinas.pode_subir(repo, args.id):
                raise ErroCosmos("§28.4: para fazer sozinha, a rotina precisa de cinco vezes seguidas com tudo "
                                 "aceito como ela propôs", "policy")
        fm["mode"] = proximo
    elif args.sub == "demote":
        fm["mode"] = ESCADA[max(ESCADA.index(atual) - 1, 0)]
    yamlio.escrever(path, fm, corpo)
    evt(repo, ident, action=f"automation.{args.sub}", entity_id=args.id, risk_class="A2",
        policy="maturity_ladder")
    commit(repo, ident, f"{args.sub} {args.id} → {fm['mode']}")
    saida({"id": args.id, "mode": fm["mode"]})


def cmd_trigger(repo: Path, ident: Identidade, args) -> None:
    if args.sub == "fire":
        exigir_ativo(repo)
        estado = aplicar_drift(repo, ident)
        if estado["status"] == "broken":
            raise ErroCosmos("toolchain `broken`: nada autônomo roda (§31)", "policy")

        alvo = entidades.achar(repo, args.id)
        if not alvo:
            raise ErroCosmos(f"automação `{args.id}` não existe", "reference")
        fm, _ = yamlio.ler(alvo)
        if fm.get("agent"):
            raise ErroCosmos(f"`{args.id}` tem um agente; rode com `cosmos automation run {args.id}`", "semantic")
        modo = fm.get("mode", "shadow")
        wf = fm.get("workflow") or fm.get("name") or ""

        # A escada decide o que acontece; o gatilho não a contorna (§28).
        if modo == "shadow":
            evt(repo, ident, action="trigger.shadow", entity_id=args.id,
                risk_class="A0", summary=f"shadow: registraria {wf}")
            commit(repo, ident, f"shadow de {args.id}")
            saida({"fired": args.id, "mode": modo, "executed": False,
                   "note": "em `shadow` a automação registra o que faria e não faz"})
            return

        if wf and wf in workflows.listar(repo):
            aval = workflows.avaliar(repo, wf)
            if aval["risk_class"] > fm.get("max_risk", "A1"):
                raise ErroCosmos(
                    f"workflow `{wf}` é {aval['risk_class']} e a automação declara "
                    f"teto {fm.get('max_risk')} — o motor recusa ANTES de começar, "
                    "em vez de parar no meio com metade dos efeitos aplicados",
                    "policy")

        proposta = modo == "propose"
        evt(repo, ident, action="trigger.fire", entity_id=args.id, risk_class="A2",
            policy="maturity_ladder",
            summary=f"modo {modo}" + (f", workflow {wf}" if wf else ""))
        commit(repo, ident, f"dispara {args.id}")
        saida({"fired": args.id, "mode": modo, "executed": not proposta,
               "workflow": wf or None,
               "note": "em `propose` a automação propõe e espera decisão"
                       if proposta else None})
        return

    # scan: expira APVs, marca bloqueios visíveis, aplica drift
    exigir_ativo(repo)
    estado = aplicar_drift(repo, ident)
    agora = ids.agora()
    if args.now and args.now.startswith("+"):
        horas = int(args.now.rstrip("hH").lstrip("+"))
        agora = (dt.datetime.now(dt.timezone.utc)
                 + dt.timedelta(hours=horas)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    mudou = []
    for p, fm, corpo in entidades.legiveis(repo, sorted((repo / "runtime" / "approvals").glob("APV-*.md"))):
        if fm.get("status") == "pending" and str(fm.get("expires_at") or "") < agora:
            fm["status"] = "expired"
            yamlio.escrever(p, fm, corpo)
            mudou.append(fm["id"])

    worker = policies(repo, "worker.yaml")
    limite_h = int(worker.get("no_worker_timeout_h", 24))
    hw = policies(repo, "hardware-profile.yaml")
    pol = policies(repo, "model-policy.yaml").get("policies", {})

    for p, fm, corpo in entidades.legiveis(repo):
        if fm.get("type") != "task" or fm.get("status") not in ("todo", "blocked"):
            continue
        alterou = False

        # capacidade local: sem GPU, política que exige tier alto não roda local
        if fm.get("privacy") == "local_only" and args.local:
            minimo = pol.get(fm.get("model_policy") or "", {}).get("minimum_tier", "low")
            if hw.get("gpu_class") == "no_gpu" and minimo == "high":
                fm["status"] = "blocked"
                fm["blocked_reason"] = "no_model_capacity"
                alterou = True

        # worker ausente: visível, não silencioso
        if not alterou and fm.get("execution") == "local" and not fm.get("claimed_by"):
            criado = str(fm.get("created_at", ""))
            if criado and _horas(criado, agora) >= limite_h:
                fm["status"] = "blocked"
                fm["blocked_reason"] = "no_local_worker"
                alterou = True

        if alterou:
            yamlio.escrever(p, fm, corpo)
            mudou.append(fm["id"])
            evt(repo, ident, action="task.blocked", entity_id=fm["id"], risk_class="A1",
                level="warning", summary=fm["blocked_reason"])

    if mudou:
        commit(repo, ident, f"scan: {len(mudou)} itens atualizados")
    saida({"scanned": True, "changed": mudou, "toolchain": estado["status"]})


def _horas(inicio: str, fim: str) -> float:
    def _p(s: str) -> dt.datetime:
        s = s.replace("Z", "+00:00")
        return dt.datetime.fromisoformat(s)
    try:
        return (_p(fim) - _p(inicio)).total_seconds() / 3600
    except Exception:
        return 0.0


def cmd_workflow(repo: Path, ident: Identidade, args) -> None:
    """§12: o motor ordena e decide o que pular; quem aplica efeito é o `run act`."""
    if args.sub == "list":
        saida([{"name": n, **workflows.avaliar(repo, n)} for n in workflows.listar(repo)])
        return
    if args.sub == "show":
        saida(workflows.carregar(repo, args.nome))
        return

    exigir_ativo(repo)
    estado = aplicar_drift(repo, ident)
    if estado["status"] == "broken":
        raise ErroCosmos("toolchain `broken`: nada autônomo roda (§31)", "policy")

    run_id = args.run or ""
    concluidos = []
    if run_id:
        _, fm, _ = entidades.carregar(repo, run_id)
        concluidos = list((fm.get("checkpoint") or {}).get("artifacts_committed") or [])

    def executor(passo, r):
        ns = argparse.Namespace(
            id=run_id, action=passo.get("action", ""), tool=passo["tool"],
            resource=passo.get("resource", ""),
            justification=passo.get("justification"), formato="json")
        try:
            import io, contextlib
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cmd_run_act(repo, ident, ns)
            return json.loads(buf.getvalue() or "{}")
        except ErroCosmos as exc:
            return {"status": "denied", "reason": str(exc)}

    resultado = workflows.executar(repo, args.nome, executor=executor,
                                   run_id=run_id, concluidos=concluidos,
                                   dry_run=bool(args.dry_run))
    if run_id and not args.dry_run:
        path, fm, corpo = entidades.carregar(repo, run_id)
        cp = fm.setdefault("checkpoint", {})
        feitos = set(cp.get("artifacts_committed") or [])
        feitos |= {r["step"] for r in resultado["results"]
                   if r.get("status") in ("ok", "dry-run")}
        cp["artifacts_committed"] = sorted(feitos)
        cp["step"] = f"{len(feitos)}/{resultado['workflow'] and len(workflows.carregar(repo, args.nome)['steps'])}"
        cp.setdefault("last_action", f"workflow {args.nome}")
        cp.setdefault("resume_hint", "retomar do primeiro passo não concluído")
        cp.setdefault("version_hash", gitops.head(repo)[:12])
        yamlio.escrever(path, fm, corpo)
        commit(repo, ident, f"workflow {args.nome} em {run_id}")
    saida(resultado)


def cmd_notify(repo: Path, ident: Identidade, args) -> None:
    """Notificar o próprio usuário é A2; qualquer outro canal é A3 (§14)."""
    canal = args.channel or "self"
    r = risco.avaliar(tool="tool.notify.send", resource=f"channel:{canal}",
                      action="send")
    if r["risk_class"] >= "A3" and not ident.eh_humano:
        apv = abrir_aprovacao(repo, ident, "", r["risk_class"],
                               f"notificar {canal}")
        evt(repo, ident, action="notify.awaiting", risk_class=r["risk_class"],
            approval_id=apv)
        commit(repo, ident, f"aguarda aprovação para notificar {canal}")
        saida({"status": "awaiting_approval", "approval_id": apv,
               "risk_class": r["risk_class"]})
        return
    registro = notificacao.enviar(repo, canal=canal, mensagem=args.message or "",
                                  ator=ator_do_evento(ident), entidade=args.entity or "")
    evt(repo, ident, action="notify.send", risk_class=r["risk_class"],
        entity_id=args.entity or "", policy="allowed_channels")
    commit(repo, ident, f"notifica {canal}")
    saida(registro)
