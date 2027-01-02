"""
CLI `cosmos` — o comando único.

`cmd_itens`, `cmd_cerebro` e `cmd_sync` implementam o contrato de Acervo §21
(conhecimento); `cmd_agentes`, `cmd_execucao`, `cmd_rotinas` e `cmd_guarda`, o de
Runtime §38 (execução). Aqui ficam só o parser e o despacho: um nome que
servisse a dois comandos diferentes apareceria neste arquivo, e o argparse o
recusaria.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import textwrap
from pathlib import Path

from . import (agentes, captura, cmd_agentes, cmd_cerebro, cmd_execucao, cmd_guarda, cmd_itens, cmd_rotinas, cmd_sync,
               contexto, episodico, execucao, gitops, grafo, ids, indice, ledger, migracao, operacao, repeticao, yamlio)
from .gravacao import saida
from .repo import ErroCosmos, Identidade, achar_repo

TIPOS = sorted(ids.PREFIXOS)
SEM_EXIGIR_FORMATO = {"validate", "health", "status", "search", "context", "report",
                      "guard", "risk"}

# Só leem, ou passam tempo esperando a pessoa ou a rede e abrem a operação na hora de gravar.
SEM_OPERACAO = {"validate", "health", "status", "search", "context", "map", "panel", "guard", "id",
                "graph", "report", "quota", "model", "key", "onboarding", "backup", "restore", "episodic"}
# Já desfazem o que fizeram pela metade, com as próprias regras.
CUIDAM_DE_SI = {"commit", "sync", "upgrade"}

# O que se usa no dia, na ordem da ajuda. O resto existe, e a ajuda o lista numa linha (§21.2).
DO_DIA = {
    "task": "tarefas", "note": "notas", "inbox": "capturas a triar", "decision": "decisões",
    "project": "projetos", "area": "", "person": "pessoas", "habit": "hábitos", "review": "revisão da semana", "meeting": "reuniões",
    "source": "materiais de fora", "document": "documentos e anexos", "search": "", "context": "",
    "panel": "", "map": "", "undo": "", "status": "", "validate": "", "health": "", "commit": "", "sync": "",
    "conflict": "", "pause": "", "resume": "", "approval": "aprovações que esperam você",
    "automation": "rotinas, o que roda sozinho", "agent": "agentes que você cria", "run": "execuções e o que propuseram", "handoff": "trabalho passado de uma conversa a outra",
    "init": "", "onboarding": "", "upgrade": "", "backup": "", "restore": "", "vault": "", "index": "", "key": "",
}

# Operações que um tipo de entidade tem além de create|update|show|list.
OPERACOES = {
    "approval": ("approve", "reject", "verify"),
    "automation": ("run", "due", "schedule", "enable", "disable", "promote", "demote", "sync"),
    "run": ("accept", "decline"),
    "handoff": ("close",),
    "task": ("claim", "release", "done"),
    "person": ("log",),
    "habit": ("log",),
}


def _propagar_format(parser: argparse.ArgumentParser) -> None:
    """
    `--format` vale em qualquer posição, em qualquer profundidade.

    Uma CLI que aceite a flag só antes do subcomando é armadilha: o usuário a
    escreve no fim, como em toda ferramenta de linha de comando, e recebe um
    erro de uso que não explica nada.
    """
    try:
        parser.add_argument("--format", dest="formato", choices=["json", "text"])
    except argparse.ArgumentError:
        pass
    parser.add_argument("--allow-secret", dest="allow_secret", action="store_true", help=argparse.SUPPRESS)
    for acao in parser._actions:
        if isinstance(acao, argparse._SubParsersAction):
            for sub in acao.choices.values():
                _propagar_format(sub)


def _grupo(sub, nome: str, ajuda: str):
    return sub.add_parser(nome, help=ajuda, description=ajuda).add_subparsers(dest="sub", required=True)


def _parser_de_entidade(sub, tipo: str) -> None:
    s = _grupo(sub, tipo, DO_DIA.get(tipo) or f"entidades do tipo {tipo}")
    u = s.add_parser("update"); u.add_argument("id")
    for q in (s.add_parser("create"), u):
        cmd_itens.add_campos(q)
        if tipo == "person":
            q.add_argument("--relationship", help="quem é para você: mãe, dentista, colega")
            q.add_argument("--birthday", help="AAAA-MM-DD ou MM-DD")
        if tipo == "habit":
            q.add_argument("--times-per-week", dest="times_per_week", type=int,
                           choices=range(1, 8), help="padrão: 7, todo dia")
        if tipo == "task":
            q.add_argument("--repeat", help="ao concluir, nasce a próxima: " + ", ".join(repeticao.PERIODOS)
                           + "; vazio deixa de repetir")
        if tipo == "review":
            q.add_argument("--focus", action="append", help="item em foco na próxima semana; até três")
    if tipo == "review":
        s.add_parser("prepare").add_argument("--days", type=int, default=7, choices=range(1, 93), metavar="DIAS",
                                             help="tamanho do período, até hoje (padrão: 7)")
    s.add_parser("show").add_argument("id")
    q = s.add_parser("list"); q.add_argument("--area")
    q.add_argument("--all", dest="todas", action="store_true",
                   help="inclui o que terminou e as áreas arquivadas")
    for nome in OPERACOES.get(tipo, ()):
        q = s.add_parser(nome)
        if nome not in ("due", "schedule"):
            q.add_argument("id", nargs="?" if (tipo, nome) == ("automation", "sync") else None)
        if nome == "due":
            q.add_argument("--now", type=dt.datetime.fromisoformat, help=argparse.SUPPRESS)
        if tipo == "run":
            q.add_argument("numero", nargs="+", type=int, help="o número da proposta; pode ser mais de um")
            if nome == "decline":
                q.add_argument("--reason", help="o agente lê, para não insistir")
        if tipo == "approval":
            q.add_argument("--note")
        if nome == "log":
            q.add_argument("--date", help="AAAA-MM-DD (padrão: hoje)")
            q.add_argument("--text", required=tipo == "person")

    if tipo == "inbox":
        q = s.add_parser("add"); q.add_argument("--text", required=True)
        q.add_argument("--sensitive", choices=["yes", "no"])
        q = s.add_parser("connect"); q.add_argument("app", choices=sorted(captura.APPS))
        q.add_argument("url"); q.add_argument("--since")
        q.add_argument("--sensitive", choices=["yes", "no"])
        s.add_parser("disconnect").add_argument("app", choices=sorted(captura.APPS))
        s.add_parser("pull")
    if tipo == "session":
        s.add_parser("open"); s.add_parser("close")
    if tipo == "risk":
        q = s.add_parser("eval")
        for flag in ("--tool", "--resource", "--action", "--entity", "--field",
                     "--from", "--to"):
            q.add_argument(flag)
    if tipo == "run":
        for nome in ("merge", "reset", "repair"):
            q = s.add_parser(nome); q.add_argument("id"); q.add_argument("--keep")
        for nome in ("abandon", "resume"):
            q = s.add_parser(nome); q.add_argument("id"); q.add_argument("--reason")
        q = s.add_parser("checkpoint"); q.add_argument("id")
        q.add_argument("--step"); q.add_argument("--last-action", dest="last_action")
        q.add_argument("--resume-hint", dest="resume_hint")
        q.add_argument("--artifacts", action="append")
        q = s.add_parser("act"); q.add_argument("id", nargs="?")
        q.add_argument("--action"); q.add_argument("--resource"); q.add_argument("--tool")
        q.add_argument("--justification")
        # Runtime §18.1: o ÚNICO campo do pedido de aprovação que o executor redige.
        q.add_argument("--rationale")


def _parser_do_acervo(sub) -> None:
    p = sub.add_parser("init", help="cria um cérebro na pasta atual")
    p.add_argument("--privacy-class", dest="privacy_class", required=True)
    p.add_argument("--owner", default="human:owner")

    s = _grupo(sub, "onboarding", "perguntas de configuração do cérebro")
    q = s.add_parser("run")
    q.add_argument("--answers", help="arquivo YAML com respostas (modo não interativo)")
    q.add_argument("--non-interactive", dest="nao_interativo", action="store_true")
    q.add_argument("--confirm", action="store_true",
                   help="confirma o relatório e libera a Fase 0")
    s.add_parser("report"); s.add_parser("questions")

    sub.add_parser("status", help="resumo do cérebro: entidades, tarefas, execuções, pausa")
    sub.add_parser("health", help="as ferramentas em execução são as do cérebro?")
    sub.add_parser("validate", help="verifica as regras do cérebro")

    p = sub.add_parser("search", help="busca no acervo")
    p.add_argument("consulta"); p.add_argument("--as-of", dest="as_of")
    p.add_argument("--area"); p.add_argument("--type", help="tipo do item, em inglês: note, task, project…")
    p.add_argument("--since", help="mexido desde esta data (AAAA-MM-DD)"); p.add_argument("--until", help="criado até esta data")
    p = sub.add_parser("context", help="monta o contexto de um agente ou tarefa")
    for flag in ("--agent", "--task", "--source", "--executor", "--surface", "--area"):
        p.add_argument(flag)
    p.add_argument("--budget", type=int, default=contexto.ORCAMENTO,
                   help="tamanho máximo, em tokens; o que é mais antigo fica de fora")
    p.add_argument("--as-of", dest="as_of")
    p = sub.add_parser("undo", help="desfaz mudanças em itens, com uma gravação nova")
    p.add_argument("commits", nargs="+", help="commits a desfazer, do mais antigo ao mais novo")
    p = sub.add_parser("map", help="gera o mapa do cérebro em HTML")
    p.add_argument("-o", "--out", dest="saida_html",
                   help="arquivo HTML de saída (padrão: reports/mapa-do-cerebro.html)")
    p = sub.add_parser("panel", help="abre o painel local no navegador")
    p.add_argument("--port", type=int, help="porta fixa (padrão: a primeira livre desde 5220)")
    p.add_argument("--phone", nargs="?", const="", metavar="NOME",
                   help="abre também para o celular, pela rede privada; NOME é o deste computador nela "
                        "(só na primeira vez)")
    p.add_argument("--no-open", dest="no_open", action="store_true",
                   help="não abre o navegador")

    s = _grupo(sub, "area", "áreas da vida ou do trabalho")
    q = s.add_parser("create"); q.add_argument("slug"); q.add_argument("--title")
    q.add_argument("--owner-agent", dest="owner_agent")
    q = s.add_parser("rename"); q.add_argument("slug"); q.add_argument("novo", nargs="?")
    q.add_argument("--title")
    s.add_parser("archive").add_argument("slug")
    s.add_parser("unarchive").add_argument("slug")
    s.add_parser("sync").add_argument("slug", nargs="?")
    s.add_parser("show").add_argument("slug")
    s.add_parser("list").add_argument("--all", dest="todas", action="store_true",
                                      help="inclui as arquivadas")

    s = _grupo(sub, "id", "gera um identificador")
    s.add_parser("new").add_argument("tipo", choices=TIPOS)

    s = _grupo(sub, "conflict", "edições concorrentes a resolver")
    s.add_parser("list")
    q = s.add_parser("resolve"); q.add_argument("id"); q.add_argument("--keep")

    p = sub.add_parser("commit", help="grava as mudanças com atribuição")
    p.add_argument("-m", "--message", dest="message")
    sub.add_parser("sync", help="sincroniza com o remoto")

    p = sub.add_parser("pause", help="para tudo que roda sozinho"); p.add_argument("--reason")
    sub.add_parser("resume", help="desfaz a pausa")

    p = sub.add_parser("upgrade", help="traz o cérebro para a versão deste kit")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--apply", action="store_true")
    g.add_argument("--undo", action="store_true")
    sub.add_parser("backup", help="gera um arquivo com todo o histórico")
    p = sub.add_parser("restore", help="confere um arquivo de backup")
    p.add_argument("caminho", nargs="?")

    s = _grupo(sub, "vault", "importa anotações existentes")
    q = s.add_parser("import"); q.add_argument("caminho")
    q.add_argument("--dry-run", dest="dry_run", action="store_true")
    p = sub.add_parser("promote", help="traz um registro episódico para o acervo")
    p.add_argument("ref"); p.add_argument("--as", dest="as_type"); p.add_argument("--into")
    p.add_argument("--dry-run", dest="dry_run", action="store_true")

    _grupo(sub, "index", "índice de busca").add_parser("rebuild")
    s = _grupo(sub, "graph", "ligações entre entidades")
    s.add_parser("build")
    q = s.add_parser("neighbors"); q.add_argument("no"); q.add_argument("--predicate")
    q = s.add_parser("path"); q.add_argument("origem"); q.add_argument("destino")
    q = s.add_parser("subtree"); q.add_argument("raiz")
    q.add_argument("--depth", type=int, default=3)

    s = _grupo(sub, "key", "chaves de assinatura")
    q = s.add_parser("new"); q.add_argument("papel")
    q.add_argument("--principal", required=True); q.add_argument("--arquivo")
    q.add_argument("--sem-frase", dest="sem_frase", action="store_true")
    q = s.add_parser("register"); q.add_argument("papel"); q.add_argument("arquivo")
    q.add_argument("--principal", required=True)
    s.add_parser("verify").add_argument("ref", nargs="?")
    s.add_parser("list")

    s = _grupo(sub, "audit", "registro de eventos")
    q = s.add_parser("append")
    q.add_argument("--action"); q.add_argument("--risk"); q.add_argument("--entity")
    s.add_parser("verify"); s.add_parser("inspect")

    _grupo(sub, "bootstrap", "regenera CLAUDE.md a partir de AGENTS.md"
           ).add_parser("sync").add_argument("--owner")
    _grupo(sub, "schema", "completa campos de entidades antigas"
           ).add_parser("migrate").add_argument("--dry-run", dest="dry_run",
                                                action="store_true")
    q = _grupo(sub, "repo", "move uma entidade para outra classe de privacidade"
               ).add_parser("migrate")
    q.add_argument("origem"); q.add_argument("destino")
    q.add_argument("--entity", required=True); q.add_argument("--target", required=True)

    s = _grupo(sub, "episodic", "camada episódica (opcional)")
    s.add_parser("status")
    s.add_parser("search").add_argument("consulta")
    q = s.add_parser("handoff")
    q.add_argument("sub2", nargs="?"); q.add_argument("id", nargs="?")


def _parser_do_runtime(sub) -> None:
    p = sub.add_parser("report", help="resumo das execuções"); p.add_argument("--period")

    p = sub.add_parser("delegate", help="delega uma tarefa a um agente")
    p.add_argument("--task", required=True); p.add_argument("--to", required=True)
    p.add_argument("--objective"); p.add_argument("--depth"); p.add_argument("--risk")

    s = _grupo(sub, "agent", DO_DIA["agent"])
    for nome in ("create", "update"):
        q = s.add_parser(nome)
        if nome == "update":
            q.add_argument("agente")
        q.add_argument("--name"); q.add_argument("--area", help="só os itens desta área; vazio tira o limite")
        q.add_argument("--reads", help="o que ele lê: " + ", ".join(agentes.LEITURAS))
        q.add_argument("--proposes", help="o que pode propor: " + ", ".join(agentes.ACOES))
        q.add_argument("--coordinates", help="agentes que rodam antes dele, e cujo relatório ele lê")
        q.add_argument("--instructions", help="o que você quer dele, com as suas palavras; `-` lê da entrada padrão")
        q.add_argument("--schedule", help="`daily 08:00`, `mon-fri 08:00` ou `mon,thu 18:30`")
    q = s.add_parser("list"); q.add_argument("--kind"); q.add_argument("--capability")
    q.add_argument("--id")
    s.add_parser("show").add_argument("agente")
    q = s.add_parser("run"); q.add_argument("agente"); q.add_argument("--handoff")
    q.add_argument("--dry-run", dest="dry_run", action="store_true")
    q.add_argument("--executor"); q.add_argument("--attempt")
    s.add_parser("sync")

    s = _grupo(sub, "trigger", "gatilhos das automações")
    s.add_parser("fire").add_argument("id")
    q = s.add_parser("scan"); q.add_argument("--local", action="store_true")
    q.add_argument("--now")

    p = sub.add_parser("guard", help="decide se um agente pode executar um comando")
    p.add_argument("--actor"); p.add_argument("--surface"); p.add_argument("--tool")
    p.add_argument("--ask", action="store_true", help="há uma pessoa para confirmar")
    p.add_argument("--resource"); p.add_argument("--action")
    p.add_argument("argv", nargs=argparse.REMAINDER)

    s = _grupo(sub, "model", "modelos de IA e roteamento")
    s.add_parser("list")
    for nome in ("route", "call"):
        q = s.add_parser(nome); q.add_argument("--policy"); q.add_argument("--task")
        q.add_argument("--dry-run", dest="dry_run", action="store_true")
        if nome == "call":
            q.add_argument("--prompt")

    s = _grupo(sub, "workflow", "sequências de passos")
    s.add_parser("list")
    s.add_parser("show").add_argument("nome")
    q = s.add_parser("run"); q.add_argument("nome"); q.add_argument("--run")
    q.add_argument("--task"); q.add_argument("--dry-run", dest="dry_run",
                                             action="store_true")

    p = sub.add_parser("notify", help="envia uma notificação")
    p.add_argument("--channel"); p.add_argument("--message"); p.add_argument("--entity")
    _grupo(sub, "quota", "consumo das cotas").add_parser("status")


def construir_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="cosmos", formatter_class=argparse.RawDescriptionHelpFormatter,
                                 description="COSMOS: segundo cérebro em Markdown e Git")
    ap.add_argument("--format", dest="formato", default="json", choices=["json", "text"])
    sub = ap.add_subparsers(dest="comando", required=True, metavar="comando")
    _parser_do_acervo(sub)
    _parser_do_runtime(sub)
    for tipo in TIPOS:
        _parser_de_entidade(sub, tipo)
    for p in sub.choices.values():
        _propagar_format(p)
    ajuda = {a.dest: a for a in sub._choices_actions}
    sub._choices_actions = [ajuda[c] for c in DO_DIA]
    ap.epilog = ("avançado (cada um explica o que faz com --help):\n" + textwrap.fill(
        ", ".join(sorted(set(sub.choices) - set(DO_DIA))), 78, initial_indent="  ", subsequent_indent="  "))
    return ap


# --------------------------------------------------------------------------- #
# despacho                                                                     #
# --------------------------------------------------------------------------- #

def _entidade(repo: Path, ident: Identidade, args) -> None:
    tipo, sub = args.comando, args.sub
    proprias = {
        ("inbox", "add"): cmd_itens.cmd_inbox_add,
        **{("inbox", s): cmd_itens.cmd_inbox_captura for s in ("connect", "disconnect", "pull")},
        ("run", "merge"): cmd_sync.cmd_run,
        ("run", "reset"): cmd_sync.cmd_run,
        ("run", "repair"): cmd_sync.cmd_run,
        ("run", "checkpoint"): cmd_execucao.cmd_run_checkpoint,
        ("run", "abandon"): cmd_execucao.cmd_run_abandon,
        ("run", "resume"): cmd_execucao.cmd_run_resume,
        ("run", "act"): cmd_execucao.cmd_run_act,
        ("task", "claim"): cmd_execucao.cmd_task_claim,
        ("task", "release"): cmd_execucao.cmd_task_release,
        ("task", "done"): cmd_itens.cmd_task_done,
        ("review", "prepare"): cmd_itens.cmd_review_prepare,
        ("session", "open"): cmd_execucao.cmd_session,
        ("session", "close"): cmd_execucao.cmd_session,
        ("handoff", "close"): cmd_execucao.cmd_handoff_close,
        ("person", "log"): lambda r, i, a: cmd_itens.cmd_log(r, i, tipo, a),
        ("habit", "log"): lambda r, i, a: cmd_itens.cmd_log(r, i, tipo, a),
        ("risk", "eval"): lambda r, _i, a: cmd_guarda.cmd_risk_eval(r, a),
        ("run", "accept"): cmd_rotinas.cmd_run_responder,
        ("run", "decline"): cmd_rotinas.cmd_run_responder,
        ("automation", "run"): cmd_rotinas.cmd_automation_rodar,
        ("automation", "due"): cmd_rotinas.cmd_automation_rodar,
        ("automation", "schedule"): lambda r, _i, a: cmd_rotinas.cmd_automation_agendar(r),
        ("automation", "enable"): cmd_rotinas.cmd_automation_ligar,
        ("automation", "disable"): cmd_rotinas.cmd_automation_ligar,
        **{("approval", s): cmd_execucao.cmd_approval for s in OPERACOES["approval"]},
        **{("automation", s): cmd_rotinas.cmd_automation for s in ("promote", "demote", "sync")},
    }
    if (tipo, sub) in proprias:
        proprias[tipo, sub](repo, ident, args)
        return
    {"create": cmd_itens.cmd_create, "update": cmd_itens.cmd_update,
     "show": cmd_itens.cmd_show, "list": cmd_itens.cmd_list}[sub](repo, ident, tipo, args)


def _graph(repo: Path, args) -> None:
    if args.sub == "build":
        indice.rebuild(repo); saida({"graph": "graph/graph.json"})
    elif args.sub == "neighbors":
        saida(grafo.vizinhos(repo, args.no, args.predicate or ""))
    elif args.sub == "path":
        saida({"path": grafo.caminho(repo, args.origem, args.destino)})
    else:
        saida(grafo.subarvore(repo, args.raiz, args.depth))


def _backup(repo: Path) -> None:
    alvo = repo.parent / f"{repo.name}-backup.bundle"
    p = gitops.git(repo, "bundle", "create", str(alvo), "--all")
    if p.returncode != 0:
        raise ErroCosmos(f"backup não gerado: {p.stderr.strip()[:200]}", "integrity")
    saida({"backup": str(alvo)})


def _restore(repo: Path, args) -> None:
    origem = Path(args.caminho) if args.caminho else None
    if not origem or not origem.exists():
        raise ErroCosmos("informe o bundle: `cosmos restore <arquivo.bundle>` "
                         "(gerado por `cosmos backup`)", "reference")
    p = gitops.git(repo, "bundle", "verify", str(origem))
    if p.returncode != 0:
        raise ErroCosmos(f"bundle inválido: {p.stderr.strip()[:200]}", "integrity")
    saida({"bundle": str(origem), "verified": True,
                  "restore": f"git clone {origem} <destino> — restaurar POR CIMA de um "
                             "repositório vivo destruiria histórico, então o comando "
                             "verifica e instrui, nunca sobrescreve"})


def _audit(repo: Path, ident: Identidade, args):
    if args.sub == "inspect":
        return saida({"events": len(ledger.ler(repo))})
    return cmd_cerebro.cmd_audit(repo, ident, args)


def _episodic(repo: Path, args):
    if args.sub == "handoff":
        return saida(episodico.status(repo))
    return cmd_cerebro.cmd_episodic(repo, args)


def _agent(repo: Path, ident: Identidade, args) -> None:
    if args.sub == "list":
        cmd_agentes.cmd_agent_list(repo, args)
    elif args.sub == "sync":
        cmd_agentes.cmd_agent_sync(repo, ident, args)
    elif args.sub == "run":
        cmd_agentes.cmd_agent_run(repo, ident, args)
    elif args.sub in ("create", "update"):
        cmd_agentes.cmd_agent_gravar(repo, ident, args)
    else:
        saida(next((a for a in execucao.registry(repo) if a["id"] == args.agente), {}))


def _model(repo: Path, ident: Identidade, args) -> None:
    if args.sub == "route":
        cmd_agentes.cmd_model_route(repo, ident, args)
    elif args.sub == "call":
        cmd_agentes.cmd_model_call(repo, ident, args)
    else:
        cmd_agentes.cmd_model_list(repo, args)


def _texto_da_entrada(args) -> None:
    """`--body -` e `--text -` leem o texto da entrada padrão (Acervo §21)."""
    for campo in ("body", "text", "instructions"):
        if getattr(args, campo, None) == "-":
            bruto = sys.stdin.buffer.read().decode("utf-8-sig")
            setattr(args, campo, bruto.replace("\r\n", "\n").rstrip("\n"))
            return


def main(argv: list[str] | None = None) -> int:
    args = construir_parser().parse_args(argv)
    _texto_da_entrada(args)
    if getattr(args, "formato", None) is None:
        args.formato = "json"
    if args.comando == "init":
        cmd_cerebro.cmd_init(args)
        return 0

    repo = achar_repo()
    yamlio.ligar_cache(repo)
    try:
        return _despachar(repo, args)
    finally:
        yamlio.guardar_cache()


def _despachar(repo: Path, args) -> int:
    ident = Identidade(repo)
    c = args.comando
    leitura = c in SEM_EXIGIR_FORMATO and getattr(args, "sub", "eval") == "eval"
    if not (leitura or getattr(args, "sub", None) in ("show", "list")):
        migracao.exigir_formato_suportado(repo)

    if c in SEM_OPERACAO or c in TIPOS and args.sub in ("show", "list", "prepare") \
            or c == "automation" and args.sub in ("run", "due", "schedule"):
        return _executar(repo, ident, args)
    with operacao.Operacao(repo, devolver=c not in CUIDAM_DE_SI) as op:
        op.aceita_segredo = args.allow_secret
        return _executar(repo, ident, args)


def _executar(repo: Path, ident: Identidade, args) -> int:
    c = args.comando
    if c in TIPOS:
        _entidade(repo, ident, args)
        return 0

    r = {
        "validate": lambda: cmd_cerebro.cmd_validate(repo, ident, args),
        "health": lambda: cmd_cerebro.cmd_health(repo, args),
        "status": lambda: cmd_guarda.cmd_status(repo, ident, args),
        "key": lambda: cmd_cerebro.cmd_key(repo, ident, args),
        "pause": lambda: cmd_cerebro.cmd_pause(repo, ident, args),
        "resume": lambda: cmd_cerebro.cmd_resume(repo, ident, args),
        "search": lambda: cmd_cerebro.cmd_search(repo, args),
        "context": lambda: cmd_cerebro.cmd_context(repo, ident, args),
        "commit": lambda: cmd_cerebro.cmd_commit(repo, ident, args),
        "sync": lambda: cmd_sync.cmd_sync(repo, ident, args),
        "audit": lambda: _audit(repo, ident, args),
        "episodic": lambda: _episodic(repo, args),
        "promote": lambda: cmd_itens.cmd_promote(repo, ident, args),
        "conflict": lambda: cmd_sync.cmd_conflict(repo, ident, args),
        "area": lambda: cmd_itens.cmd_area(repo, ident, args),
        "undo": lambda: cmd_itens.cmd_undo(repo, ident, args),
        "map": lambda: cmd_cerebro.cmd_map(repo, args),
        "panel": lambda: cmd_cerebro.cmd_panel(repo, ident, args),
        "upgrade": lambda: cmd_cerebro.cmd_upgrade(repo, ident, args),
        "id": lambda: saida({"id": ids.novo_id(args.tipo)}),
        "index": lambda: cmd_cerebro.cmd_index_rebuild(repo, ident, args),
        "graph": lambda: _graph(repo, args),
        "vault": lambda: cmd_cerebro.cmd_vault_import(repo, ident, args),
        "repo": lambda: cmd_cerebro.cmd_repo_migrate(repo, ident, args),
        "bootstrap": lambda: cmd_cerebro.cmd_bootstrap_sync(repo, ident, args),
        "schema": lambda: cmd_cerebro.cmd_schema_migrate(repo, ident, args),
        "onboarding": lambda: cmd_cerebro.cmd_onboarding(repo, ident, args),
        "backup": lambda: _backup(repo),
        "restore": lambda: _restore(repo, args),
        "report": lambda: cmd_guarda.cmd_report(repo, args),
        "delegate": lambda: cmd_execucao.cmd_delegate(repo, ident, args),
        "agent": lambda: _agent(repo, ident, args),
        "trigger": lambda: cmd_rotinas.cmd_trigger(repo, ident, args),
        "guard": lambda: cmd_guarda.cmd_guard(repo, ident, args),
        "model": lambda: _model(repo, ident, args),
        "workflow": lambda: cmd_rotinas.cmd_workflow(repo, ident, args),
        "notify": lambda: cmd_rotinas.cmd_notify(repo, ident, args),
        "quota": lambda: cmd_agentes.cmd_quota_status(repo, ident, args),
    }[c]()
    return r if isinstance(r, int) else 0


def executar() -> int:
    try:
        return main()
    except ErroCosmos as exc:
        print(f"[{exc.categoria}] {exc}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 0
