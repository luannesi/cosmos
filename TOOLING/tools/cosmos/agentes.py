"""
Agentes que a pessoa cria (Runtime §8.5): o que cada um lê, o que pode propor e
quando roda. O registro em `runtime/agents/registry.yaml` é a única fonte dos
limites; a automação guarda só o horário, o modo e se está ligada.

O que pode ser proposto é uma lista fechada: um agente nunca escreve um comando.
"""
from __future__ import annotations

import datetime as _dt
import re
import sys
from pathlib import Path

from . import areas, entidades, ids, yamlio
from .repo import ErroCosmos

LEITURAS = ("task", "inbox", "project", "note", "decision", "meeting", "person", "habit", "review", "source")
# Ação: (tipo do item que ela muda, campos obrigatórios, campos opcionais). Todas são A1, e
# `cosmos undo` as desfaz.
ACOES = {
    "task.create": ("", ("title",), ("body", "due_date", "priority", "area", "from")),
    "task.reschedule": ("task", ("id", "due_date"), ()),
    "task.prioritize": ("task", ("id", "priority"), ()),
    "task.done": ("task", ("id",), ()),
    "note.create": ("", ("title",), ("body", "area", "from")),
    "inbox.archive": ("inbox", ("id",), ()),
}
DIAS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
RECUPERA = _dt.timedelta(hours=12)      # o computador estava desligado na hora: até quando ainda vale rodar
FOLGA = _dt.timedelta(hours=1)          # antes disto, uma rotina que ainda não rodou não é problema
_HORA = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")


# --------------------------------------------------------------------- horário

def ler_horario(texto: str) -> tuple[set[int], _dt.time]:
    """`daily 08:00`, `mon-fri 08:00` ou `mon,thu 18:30`, no fuso da pessoa."""
    erro = ErroCosmos(f"horário inválido: `{texto}`; use, por exemplo, `daily 08:00`, `mon-fri 08:00` "
                      f"ou `mon,thu 18:30` (dias: {', '.join(DIAS)})", "schema")
    partes = str(texto or "").lower().split()
    hora = _HORA.fullmatch(partes[1]) if len(partes) == 2 else None
    if not hora:
        raise erro
    dias: set[int] = set()
    for trecho in ["mon-sun"] if partes[0] == "daily" else partes[0].split(","):
        de, _, ate = trecho.partition("-")
        if de not in DIAS or (ate or de) not in DIAS or DIAS.index(de) > DIAS.index(ate or de):
            raise erro
        dias.update(range(DIAS.index(de), DIAS.index(ate or de) + 1))
    return dias, _dt.time(int(hora[1]), int(hora[2]))


def ultimo(texto: str, agora: _dt.datetime, vale: _dt.timedelta = RECUPERA) -> _dt.datetime | None:
    """O horário mais recente que já chegou, se ainda vale. Sem fuso: já é o da pessoa."""
    dias, hora = ler_horario(texto)
    for n in range(8):
        quando = _dt.datetime.combine(agora.date() - _dt.timedelta(days=n), hora)
        if quando.weekday() in dias and quando <= agora:
            return quando if agora - quando <= vale else None
    return None


def proximo(texto: str, agora: _dt.datetime) -> _dt.datetime:
    dias, hora = ler_horario(texto)
    return next(q for n in range(8)
                if (q := _dt.datetime.combine(agora.date() + _dt.timedelta(days=n), hora)) > agora
                and q.weekday() in dias)


# -------------------------------------------------------------------- registro

def _arquivo(repo: Path) -> Path:
    return repo / "runtime" / "agents" / "registry.yaml"


def registrados(repo: Path) -> list[dict]:
    return (yamlio.ler_yaml(_arquivo(repo)) or {}).get("agents") or []


def achar(repo: Path, aid: str) -> dict:
    a = next((a for a in registrados(repo) if a.get("id") == aid), None)
    if not a:
        raise ErroCosmos(f"o agente `{aid}` não está no registro; veja `cosmos agent list`", "reference")
    return a


def rotina_de(repo: Path, aid: str) -> tuple[Path, dict, str] | None:
    return next(((p, fm, c) for p, fm, c in rotinas(repo) if fm["agent"] == aid), None)


def rotinas(repo: Path) -> list[tuple[Path, dict, str]]:
    pasta = repo / "runtime" / "automations"
    return [x for x in entidades.legiveis(repo, sorted(pasta.glob("AUT-*.md"))) if x[1].get("agent")]


def _escolhas(valor: str, validas, nome: str) -> list[str]:
    itens = [x.strip() for x in str(valor or "").split(",") if x.strip()]
    if errado := next((x for x in itens if x not in validas), None):
        raise ErroCosmos(f"`{errado}` não serve em `--{nome}`; use {', '.join(validas)}", "schema")
    return list(dict.fromkeys(itens))


def conferir_coordenacao(repo: Path, todos: dict[str, dict]) -> None:
    """Ninguém coordena a si mesmo, nem por intermédio de outro; e há um limite de níveis (§10.2)."""
    limite = int((yamlio.ler_yaml(repo / "runtime/policies/delegation.yaml") or {}).get("max_depth", 2))

    def descer(aid: str, caminho: tuple) -> None:
        if aid in caminho:
            raise ErroCosmos(f"a coordenação dá uma volta: {' > '.join((*caminho, aid))}", "semantic")
        if len(caminho) > limite:
            raise ErroCosmos(f"a coordenação passa de {limite} níveis: {' > '.join((*caminho, aid))}", "policy")
        for outro in todos[aid].get("coordinates") or []:
            descer(outro, (*caminho, aid))
    for aid in todos:
        descer(aid, ())


def gravar(repo: Path, ator: str, args, aid: str = "") -> dict:
    """Cria (`aid` vazio) ou muda um agente e a rotina dele. Quem chama já conferiu que é a pessoa."""
    todos = registrados(repo)
    existem = {a["id"]: a for a in todos}
    if aid:
        a = existem.get(aid) or achar(repo, aid)
        if "reads" not in a:
            raise ErroCosmos(f"`{aid}` é do próprio cosmos; crie um agente seu com `cosmos agent create`", "policy")
    else:
        if not (args.name or "").strip():
            raise ErroCosmos("dê um nome ao agente com `--name`", "schema")
        aid = "agent." + ids.titulo_no_nome(args.name)
        if aid == "agent.":
            raise ErroCosmos("o nome do agente precisa ter letras ou números", "schema")
        if aid in existem:
            raise ErroCosmos(f"`{aid}` já existe; mude com `cosmos agent update {aid}`", "semantic")
        a = {"id": aid, "kind": "functional", "name": args.name.strip(), "reads": [], "proposes": [],
             "coordinates": [], "instructions": "", "autonomy_ceiling": "A1", "model_policy": "assistant",
             "capabilities": []}
        todos.append(a)
        existem[aid] = a
    if args.name:
        a["name"] = args.name.strip()
    if args.area is not None:
        a["area"] = areas.exigir(repo, args.area) if args.area else ""
        a["kind"] = "area" if a["area"] else "functional"
    if args.reads is not None:
        a["reads"] = _escolhas(args.reads, LEITURAS, "reads")
    if args.proposes is not None:
        a["proposes"] = _escolhas(args.proposes, tuple(ACOES), "proposes")
    if args.coordinates is not None:
        a["coordinates"] = _escolhas(args.coordinates, tuple(x for x in existem if "reads" in existem[x]), "coordinates")
    if args.instructions is not None:
        a["instructions"] = args.instructions.strip()
    if not a["reads"] and not a["coordinates"]:
        raise ErroCosmos("diga o que o agente lê, com `--reads`, ou quem ele coordena, com `--coordinates`", "schema")
    conferir_coordenacao(repo, existem)
    yamlio.escrever_yaml(_arquivo(repo), {"agents": todos})

    rotina = rotina_de(repo, aid)
    if args.schedule is not None:
        dias, hora = ler_horario(args.schedule)
        if rotina:
            p, fm, corpo = rotina
        else:
            fm, corpo = entidades.criar(repo, "automation", ator, {"name": a["name"]}), ""
            fm.pop("_corpo", None)
            # Quem dá o horário é a pessoa, e `propose` não muda nada sem ela (§28.4).
            fm.update(agent=aid, mode="propose", enabled=True, enabled_at=ids.agora())
            p = repo / "runtime" / "automations" / f"{fm['id']}.md"
        if fm.get("schedule") != args.schedule:
            fm.update(schedule=args.schedule, enabled_at=ids.agora())
        rotina = (p, fm, corpo)
    if rotina:
        p, fm, corpo = rotina
        fm.update(name=a["name"], title=a["name"], updated_at=ids.agora(), updated_by=ator)
        yamlio.escrever(p, fm, corpo)
    return {**a, "automation": rotina[1]["id"] if rotina else None,
            "schedule": rotina[1].get("schedule") if rotina else None}


def conta(fm: dict, situacao: str) -> int:
    return sum(p.get("status") == situacao for p in fm.get("proposals") or [])


def para_a_agenda(lidos: list[dict], agora: _dt.datetime | None = None) -> list[dict]:
    """Execuções que esperam resposta, e as que fizeram algo sozinhas no último dia."""
    limite = ((agora or _dt.datetime.now(_dt.timezone.utc)) - _dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S")
    saida = []
    for fm in lidos:
        if fm.get("type") != "run" or not fm.get("agent"):
            continue
        esperam, feitas = conta(fm, "pending"), conta(fm, "applied") if str(fm.get("finished_at") or "") > limite else 0
        if esperam or feitas:
            saida.append({"id": fm["id"], "title": fm.get("title"), "pending": esperam, "done": feitas})
    return saida


# ---------------------------------------------------------- o agendador da máquina

CADA = 30       # minutos entre uma conferência e outra


def agendamento(repo: Path, claude: str | None) -> dict:
    """
    A linha que faz o computador conferir as rotinas. Só mostra: quem a cola num terminal é a
    pessoa, porque isto cria algo que roda fora do cosmos, sem ninguém olhando.
    """
    if sys.platform == "win32":
        nome = "Cosmos " + re.sub(r"[^\w .-]", "", repo.name)
        pasta = str(repo).replace("'", "''")
        return {"where": "PowerShell", "every_minutes": CADA, "command": (
            f"Register-ScheduledTask -Force -TaskName '{nome}' "
            f"-Action (New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c bin\\cosmos.cmd automation due' -WorkingDirectory '{pasta}') "
            f"-Trigger (New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes {CADA})) "
            "-Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries)"),
            "remove": f"Unregister-ScheduledTask -TaskName '{nome}' -Confirm:$false"}
    import shlex
    caminho = f"PATH={shlex.quote(str(Path(claude).parent))}:/usr/local/bin:/usr/bin:/bin " if claude else ""
    linha = f"*/{CADA} * * * * cd {shlex.quote(str(repo))} && {caminho}bin/cosmos automation due >/dev/null 2>&1"
    linha = linha.replace("%", r"\%")           # no crontab, `%` é quebra de linha
    return {"where": "terminal", "every_minutes": CADA,
            "command": f"(crontab -l 2>/dev/null; echo {shlex.quote(linha)}) | crontab -",
            "remove": f"crontab -l | grep -vF {shlex.quote('cd ' + shlex.quote(str(repo)) + ' &&')} | crontab -"}
