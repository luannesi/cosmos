"""Comandos da proteção e do relato: o que pode rodar, o risco de uma ação e a situação do runtime (Runtime §38)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from . import entidades, gitops, guarda, ledger, risco, yamlio
from .cmd_sync import impede_envio
from .execucao import aplicar_drift, ator_do_evento, estado_toolchain, evt, pausado
from .gravacao import saida
from .migracao import suportado
from .repo import ErroCosmos, Identidade, cfg_repo, eh_protegido


def avaliar(repo: Path, argv: list[str], powershell: bool = False) -> tuple[bool, str]:
    """A allowlist, mais os dois freios que `git push` divide com o `cosmos sync`."""
    permitido, motivo = guarda.avaliar_comando(argv, raiz=repo, powershell=powershell,
                                               repositorio=gitops.repositorio_remoto(repo))
    if permitido and guarda.envia(argv, powershell):
        if motivo := impede_envio(repo):
            return False, f"envio suspenso: {motivo}"
    return permitido, motivo


def _alerta_de_merge(repo: Path, pr: int, repositorio: str) -> str:
    """O texto que a pessoa lê antes de confirmar: o que o PR muda, segundo o GitHub."""
    try:
        p = subprocess.run(
            ["gh", "api", "--paginate", f"repos/{repositorio}/pulls/{pr}/files?per_page=100",
             "--jq", ".[] | [.status, .filename, .previous_filename // .filename] | @json"],
            cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        arquivos = [json.loads(l) for l in p.stdout.splitlines() if l.strip()]
        if p.returncode or not arquivos:
            raise ValueError
    except (OSError, ValueError, subprocess.SubprocessError):
        return (f"ALERTA: não consegui conferir o que o PR {pr} muda. Veja no GitHub antes de "
                "confirmar o merge.")
    protegidos = sorted({n for _, *nomes in arquivos for n in nomes
                         if eh_protegido(n) and n != "audit/events.jsonl"})
    apagados = [n for estado, n, _ in arquivos if estado == "removed"]
    alertas = []
    if protegidos:
        alertas.append(f"muda {len(protegidos)} arquivo(s) que protegem ou comandam o cérebro "
                       f"({', '.join(protegidos[:3])}{'…' if len(protegidos) > 3 else ''})")
    if apagados:
        alertas.append(f"apaga {len(apagados)} arquivo(s) "
                       f"({', '.join(apagados[:3])}{'…' if len(apagados) > 3 else ''})")
    if alertas:
        return (f"ALERTA, operação crítica: o PR {pr} {' e '.join(alertas)}. "
                "Confirme só se você pediu este merge e leu a mudança.")
    return f"Mesclar o PR {pr}: {len(arquivos)} arquivo(s), nenhum protegido e nenhum apagado."


def cmd_guard(repo: Path, ident: Identidade, args) -> None:
    """
    Hook `PreToolUse` e loop do worker chamam o MESMO código — é o que dá sentido
    a "o worker nega as mesmas ações que o hook nega na nuvem" (AT-22).
    """
    ator = args.actor or ator_do_evento(ident)
    negado, motivo, pergunta = False, "", ""

    argv = list(args.argv or [])
    if argv and argv[0] == "--":
        argv = argv[1:]     # REMAINDER preserva o separador; o comando começa depois
    if argv:
        powershell = args.tool == "PowerShell"
        repositorio = gitops.repositorio_remoto(repo)
        pedido = guarda.a_confirmar(argv, repositorio, powershell, repo) if args.ask else None
        if isinstance(pedido, guarda.SoDoDono):
            # Uma credencial de executor não vira humana por a pessoa dizer sim.
            if ident.entrada() and not ident.eh_humano:
                negado, motivo = True, f"só o proprietário decide, e no computador dele: {pedido}"
            else:
                pergunta = (f"ALERTA: este comando {pedido}. Só você decide isso. "
                            "Confirme só se foi você quem pediu.")
        elif pedido and pausado(repo):
            negado, motivo = True, "merge suspenso: runtime pausado"
        elif pedido:
            pergunta = _alerta_de_merge(repo, int(str(pedido)), repositorio)
        else:
            permitido, motivo = avaliar(repo, argv, powershell)
            negado = not permitido
    if not negado and args.resource:
        r = risco.avaliar(tool=args.tool or "tool.cosmos.write",
                          resource=args.resource, action=args.action or "write")
        if r["risk_class"] == "A4" and not ator.startswith("human:"):
            negado = True
            motivo = (f"`{args.resource}` é protected path (Acervo §4.1): governa o "
                      f"comportamento de agentes futuros; ator `{ator}` não escreve aqui")

    # Vai no próximo commit: um por comando encheria o histórico de ruído (§17.1).
    evt(repo, ident, adiado=True, action="guard.deny" if negado else "guard.ask" if pergunta else "guard.allow",
        risk_class="A1", level="warning" if negado or pergunta else "info",
        # o motivo cita pedaços da linha, que são da pessoa: ao ledger vai só o nome (§17.5)
        summary=(guarda.resumo(argv) if argv else motivo)[:150])

    if negado:
        raise ErroCosmos(motivo, "policy")
    saida({"allowed": not pergunta, "actor": ator, **({"ask": pergunta} if pergunta else {})})


def cmd_status(repo: Path, ident: Identidade, args) -> None:
    # Cérebro de formato não suportado só pode ser lido: o drift não rebaixa nada.
    estado = aplicar_drift(repo, ident) if suportado(repo) else estado_toolchain(repo)
    todas = entidades.todas(repo)
    lidas = {p: fm for p, fm, _ in entidades.legiveis(repo, todas)}
    itens = list(lidas.values())
    tarefas = [i for i in itens if i.get("type") == "task"]
    cfg = cfg_repo(repo)
    saida({
        "repo_id": cfg.get("repo_id"),
        "privacy_class": cfg.get("privacy_class"),
        "paused": pausado(repo),
        "toolchain": estado,
        "entities": len(todas),
        "unreadable": [p.relative_to(repo).as_posix() for p in todas if p not in lidas],
        "events": len(ledger.ler(repo)),
        "tasks": {"total": len(tarefas),
                  "blocked": sum(1 for t in tarefas if t.get("status") == "blocked")},
        "runs": sum(1 for i in itens if i.get("type") == "run"),
        "approvals_pending": sum(1 for i in itens if i.get("type") == "approval"
                                 and i.get("status") == "pending"),
    })


def cmd_report(repo: Path, args) -> None:
    evts = ledger.ler(repo, ordenado=True)
    por_acao: dict[str, int] = {}
    for e in evts:
        por_acao[e.get("action", "?")] = por_acao.get(e.get("action", "?"), 0) + 1
    runs = [fm for _, fm, _ in entidades.legiveis(
        repo, (repo / "runtime" / "runs").glob("RUN-*.md"))]
    abandonados = sum(1 for r in runs if r.get("status") == "abandoned")
    saida({"events": len(evts), "by_action": por_acao, "runs": len(runs),
           "abandoned": abandonados,
           "abandon_rate": round(abandonados / len(runs), 3) if runs else 0.0})


def _recurso_da_entidade(repo: Path, entity_id: str | None) -> str:
    if not entity_id:
        return ""
    p = entidades.achar(repo, entity_id)
    return p.relative_to(repo).as_posix() if p else ""


def _hint(repo: Path, entity_id: str | None) -> str:
    if not entity_id:
        return ""
    p = entidades.achar(repo, entity_id)
    if not p:
        return ""
    return str(yamlio.ler(p)[0].get("risk_hint") or "")


def cmd_risk_eval(repo: Path, args) -> None:
    saida(risco.avaliar(
        tool=args.tool or "tool.cosmos.write",
        resource=args.resource or _recurso_da_entidade(repo, args.entity),
        action=args.action or "", field=args.field,
        de=getattr(args, "from"), para=args.to,
        risk_hint=_hint(repo, args.entity)))
