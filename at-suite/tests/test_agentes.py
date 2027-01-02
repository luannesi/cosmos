"""Agentes e rotinas (Runtime §29.1): rodam no horário, só propõem, e ficam nos limites de cada um."""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from harness import AGENT, HUMAN, events, find_entity, frontmatter, git

pytestmark = pytest.mark.runtime

# Um `claude` de mentira: guarda o que recebeu e devolve a próxima resposta combinada.
FALSO = '''
import json, os, pathlib, sys
pasta = pathlib.Path(os.environ["CLAUDE_FALSO"])
n = len(list(pasta.glob("pedido-*.json")))
(pasta / f"pedido-{n}.json").write_text(json.dumps({"args": sys.argv[1:], "cwd": os.listdir("."),
    "texto": sys.stdin.buffer.read().decode("utf-8")}), encoding="utf-8")
fila = json.loads((pasta / "fila.json").read_text(encoding="utf-8"))
resposta = fila[min(n, len(fila) - 1)]
if resposta == "falha":
    sys.exit("sem rede")
texto = resposta if isinstance(resposta, str) else "Segue:\\n```json\\n" + json.dumps(resposta) + "\\n```"
sys.stdout.write(json.dumps({"type": "result", "is_error": False, "result": texto}))
'''


@pytest.fixture
def claude(tmp_path, monkeypatch):
    pasta = tmp_path / "claude-falso"
    pasta.mkdir()
    (pasta / "falso.py").write_text(FALSO, encoding="utf-8")
    if os.name == "nt":
        (pasta / "claude.cmd").write_text(f'@"{sys.executable}" "%~dp0falso.py" %*\r\n', encoding="utf-8")
    else:
        alvo = pasta / "claude"
        alvo.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{pasta}/falso.py" "$@"\n', encoding="utf-8")
        alvo.chmod(0o755)
    monkeypatch.setenv("PATH", f"{pasta}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("CLAUDE_FALSO", str(pasta))

    class Falso:
        def responde(self, *fila):
            for p in pasta.glob("pedido-*.json"):
                p.unlink()
            (pasta / "fila.json").write_text(json.dumps(fila), encoding="utf-8")

        @property
        def pedidos(self):
            return [json.loads((pasta / f"pedido-{n}.json").read_text(encoding="utf-8"))
                    for n in range(len(list(pasta.glob("pedido-*.json"))))]
    f = Falso()
    f.responde({"report": "Nada a fazer.", "proposals": []})
    return f


def criar(cosmos, tipo, titulo, *args) -> str:
    return cosmos(tipo, "create", "--title", titulo, *args, identity=HUMAN, expect_ok=True).json()["id"]


def agente(cosmos, nome="Organizador", horario="daily 08:00", *args, reads="task,inbox",
           proposes="task.create,task.reschedule") -> dict:
    return cosmos("agent", "create", "--name", nome, "--reads", reads, "--proposes", proposes,
                  *(["--schedule", horario] if horario else []), *args, identity=HUMAN, expect_ok=True).json()


def rodar(cosmos, quando: str | None = None, quem=HUMAN, ok=True):
    return cosmos("automation", "due", *(["--now", quando] if quando else []), identity=quem, expect_ok=ok)


def dia(n: int, hora="08:10") -> str:
    return f"{dt.date.today() + dt.timedelta(days=n)}T{hora}"


def execucao(repo, resposta: dict) -> dict:
    return frontmatter(find_entity(repo, resposta["ran"][0]["run"]))


# ------------------------------------------------------------------ pronto quando

def test_cinco_dias_seguidos_no_horario_e_nada_fora_do_permitido(repo, cosmos, claude):
    tarefa = criar(cosmos, "task", "Renovar o seguro", "--due-date", "2026-01-05")
    nota = criar(cosmos, "note", "Diário", "--body", "texto da nota")
    a = agente(cosmos)
    claude.responde({"report": "Uma tarefa atrasada.", "proposals": [
        {"action": "task.reschedule", "id": tarefa, "due_date": dia(9)[:10], "why": "venceu"},
        {"action": "note.create", "title": "fora do que pode propor"},
        {"action": "task.done", "id": tarefa},
        {"action": "task.reschedule", "id": nota, "due_date": dia(9)[:10]},
        {"action": "pause"}]})
    antes = find_entity(repo, tarefa).read_text(encoding="utf-8")
    for n in range(1, 6):
        assert rodar(cosmos, dia(n, "07:50")).json()["ran"] == []
        r = rodar(cosmos, dia(n)).json()
        assert [x["status"] for x in r["ran"]] == ["completed"]
        assert rodar(cosmos, dia(n, "08:40")).json()["ran"] == []       # uma vez por horário
        run = execucao(repo, r)
        assert (run["agent"], run["automation"], run["slot"]) == (a["id"], a["automation"], f"{dia(n)[:10]}T08:00")
        assert [p["status"] for p in run["proposals"]] == ["pending"] + ["refused"] * 4
        assert all(p["reason"] for p in run["proposals"][1:])
    assert find_entity(repo, tarefa).read_text(encoding="utf-8") == antes
    assert {i["id"] for i in cosmos("task", "list", identity=HUMAN).json()} == {tarefa}
    assert len(cosmos("note", "list", identity=HUMAN).json()) == 1
    # Só a mais nova espera resposta: a de ontem foi substituída.
    abertas = [f for p in (repo / "runtime/runs").glob("*.md") for f in frontmatter(p)["proposals"]
               if f["status"] == "pending"]
    assert len(abertas) == 1
    assert cosmos("validate", identity=HUMAN).ok and not git(repo, "status", "--porcelain").stdout


# ------------------------------------------------------------------------- horário

def test_computador_desligado_na_hora_recupera_uma_vez_e_nao_no_dia_seguinte(cosmos, claude):
    agente(cosmos, horario="daily 08:00")
    assert len(rodar(cosmos, dia(1, "19:00")).json()["ran"]) == 1
    assert rodar(cosmos, dia(3, "21:00")).json()["ran"] == []


def test_dias_da_semana(cosmos, claude):
    segunda = (7 - dt.date.today().weekday()) % 7 or 7
    agente(cosmos, horario="mon-wed,fri 18:30")
    ran = [len(rodar(cosmos, dia(segunda + n, "18:31")).json()["ran"]) for n in range(7)]
    assert ran == [1, 1, 1, 0, 1, 0, 0]


@pytest.mark.parametrize("ruim", ["08:00", "seg 08:00", "daily 25:00", "fri-mon", "daily 8h"])
def test_horario_que_nao_existe_e_recusado(cosmos, ruim):
    r = cosmos("agent", "create", "--name", "x", "--reads", "task", "--proposes", "task.create",
               "--schedule", ruim, identity=HUMAN, expect_ok=False)
    assert "daily 08:00" in r.stderr


def test_falha_tenta_ate_tres_vezes_e_fica_registrada(repo, cosmos, claude):
    agente(cosmos)
    claude.responde("falha")
    for _ in range(3):
        r = rodar(cosmos, dia(1)).json()
        assert r["ran"][0]["status"] == "failed"
    assert "sem rede" in execucao(repo, r)["reason"]
    assert rodar(cosmos, dia(1)).json()["ran"] == []
    claude.responde("isto não é JSON")
    assert rodar(cosmos, dia(2)).json()["ran"][0]["status"] == "failed"


def test_desligada_ou_com_o_cerebro_em_pausa_nao_roda(cosmos, claude):
    a = agente(cosmos)
    cosmos("automation", "disable", a["automation"], identity=AGENT, expect_ok=False)
    cosmos("automation", "disable", a["automation"], identity=HUMAN, expect_ok=True)
    assert rodar(cosmos, dia(1)).json()["ran"] == []
    cosmos("automation", "enable", a["automation"], identity=HUMAN, expect_ok=True)
    cosmos("pause", identity=HUMAN, expect_ok=True)
    assert rodar(cosmos, dia(2), ok=False).returncode
    assert claude.pedidos == []


def test_rodar_agora_serve_para_experimentar(repo, cosmos, claude):
    a = agente(cosmos)
    r = cosmos("automation", "run", a["automation"], identity=HUMAN, expect_ok=True).json()
    assert execucao(repo, {"ran": [r]})["status"] == "completed"


# ------------------------------------------------------------- o que o modelo recebe

def test_le_so_o_que_pode_e_nada_que_seja_so_deste_computador(repo, cosmos, claude):
    for area in ("casa", "trabalho"):
        cosmos("area", "create", area, identity=HUMAN, expect_ok=True)
    dentro = criar(cosmos, "task", "Trocar a lâmpada", "--area", "casa")
    local = criar(cosmos, "task", "Exame de sangue", "--area", "casa", "--privacy", "local_only")
    fora = [criar(cosmos, "task", "Relatório", "--area", "trabalho"), criar(cosmos, "note", "Nota da casa", "--area", "casa")]
    agente(cosmos, "Casa", "daily 08:00", "--area", "casa", "--instructions", "Seja breve.", reads="task")
    claude.responde({"report": "ok", "proposals": [{"action": "task.reschedule", "id": x, "due_date": dia(5)[:10]}
                                                   for x in (dentro, local, *fora)]})
    r = rodar(cosmos, dia(1)).json()
    pedido = claude.pedidos[0]
    assert dentro in pedido["texto"] and "Seja breve." in pedido["texto"]
    assert not any(x in pedido["texto"] for x in (local, "sangue", *fora))
    assert [p["status"] for p in execucao(repo, r)["proposals"]] == ["pending", "refused", "refused", "refused"]
    # Sem ferramentas, sem configuração da pessoa e fora da pasta do cérebro.
    assert pedido["args"][pedido["args"].index("--tools") + 1] == "" and "--strict-mcp-config" in pedido["args"]
    assert "--safe-mode" in pedido["args"] and pedido["cwd"] == []


def test_um_claude_dentro_do_cerebro_nao_roda(repo, cosmos, claude, monkeypatch):
    # No Windows, a pasta atual entra na busca por programas; o que está no cérebro pode ter vindo de fora.
    for p in Path(os.environ["CLAUDE_FALSO"]).iterdir():
        shutil.copy(p, repo / p.name)
    monkeypatch.setenv("PATH", f"{repo}{os.pathsep}{os.environ['PATH']}")
    a = agente(cosmos)
    r = cosmos("automation", "run", a["automation"], identity=HUMAN, expect_ok=True).json()
    assert r["status"] == "failed" and "dentro do cérebro" in r["reason"] and claude.pedidos == []


def test_quem_roda_e_o_agente_e_nao_a_pessoa(repo, cosmos, claude):
    a = agente(cosmos)
    r = rodar(cosmos, dia(1)).json()
    autor, corpo = git(repo, "log", "-1", "--format=%ae%n%b").stdout.split("\n", 1)
    assert autor == "worker@example.invalid" and f"Actor: {a['id'].replace('agent.', 'agent:', 1)}" in corpo
    assert [e["actor"] for e in events(repo) if e.get("entity_id") == r["ran"][0]["run"]] == ["agent:organizador"] * 2


# ------------------------------------------------------------------ responder

def proposta(cosmos, claude, *propostas) -> str:
    a = agente(cosmos, proposes="task.create,task.reschedule,task.done,note.create,inbox.archive")
    claude.responde({"report": "ok", "proposals": list(propostas)})
    return cosmos("automation", "run", a["automation"], identity=HUMAN, expect_ok=True).json()["run"]


def test_aceitar_faz_recusar_nao_faz_e_desfazer_volta(repo, cosmos, claude):
    captura = cosmos("inbox", "add", "--text", "comprar lâmpada", identity=HUMAN, expect_ok=True).json()["id"]
    run = proposta(cosmos, claude, {"action": "task.create", "title": "Comprar lâmpada", "from": captura, "why": "veio do inbox"},
                   {"action": "inbox.archive", "id": captura})
    agenda = cosmos("context", identity=HUMAN).json()["agenda"]
    assert [(i["id"], i["pending"]) for i in agenda["routines"]] == [(run, 2)]
    antes = git(repo, "rev-parse", "HEAD").stdout.strip()
    feito = cosmos("run", "accept", run, "1", identity=HUMAN, expect_ok=True).json()
    cosmos("run", "decline", run, "2", identity=HUMAN, expect_ok=True)
    tarefa = frontmatter(find_entity(repo, feito["id"]))
    assert tarefa["title"] == "Comprar lâmpada" and tarefa["provenance"]["source_refs"] == [captura]
    assert cosmos("inbox", "list", identity=HUMAN).json() == []         # virou tarefa, então está tratada
    assert [p["status"] for p in frontmatter(find_entity(repo, run))["proposals"]] == ["accepted", "declined"]
    assert cosmos("context", identity=HUMAN).json()["agenda"]["routines"] == []
    cosmos("run", "accept", run, "1", identity=HUMAN, expect_ok=False)
    commits = git(repo, "rev-list", "--reverse", f"{antes}..HEAD").stdout.split()
    cosmos("undo", *commits, identity=HUMAN, expect_ok=True)
    assert not list(repo.rglob(f"{feito['id']}*"))
    assert [p["status"] for p in frontmatter(find_entity(repo, run))["proposals"]] == ["pending", "pending"]


def test_a_conversa_comeca_sabendo_das_propostas(repo, cosmos, claude):
    run = proposta(cosmos, claude, {"action": "task.create", "title": "x"}, {"action": "task.create", "title": "y"})
    p = subprocess.run([sys.executable, str(repo / ".claude/hooks/session_start.py")], input=json.dumps({"cwd": str(repo)}),
                       capture_output=True, text=True, encoding="utf-8", cwd=repo)
    linha = next(l for l in json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"].splitlines() if run in l)
    assert "2 esperando" in linha


def test_recusada_volta_ao_agente_para_ele_nao_insistir(cosmos, claude):
    t = criar(cosmos, "task", "Correr")
    run = proposta(cosmos, claude, {"action": "task.done", "id": t})
    cosmos("run", "decline", run, "1", "--reason", "ainda vou", identity=HUMAN, expect_ok=True)
    rodar(cosmos, dia(1))
    assert "ainda vou" in claude.pedidos[-1]["texto"]


# ----------------------------------------------------------------- criar e mudar

def test_so_a_pessoa_cria_e_so_com_o_que_existe(cosmos):
    base = ["agent", "create", "--name", "x", "--reads", "task"]
    cosmos(*base, "--proposes", "task.create", identity=AGENT, expect_ok=False)
    assert "task.create" in cosmos(*base, "--proposes", "apagar", identity=HUMAN, expect_ok=False).stderr
    assert "inbox" in cosmos("agent", "create", "--name", "x", "--reads", "senhas", "--proposes", "task.create",
                             identity=HUMAN, expect_ok=False).stderr
    agente(cosmos, "Casa", None)
    assert "já existe" in cosmos("agent", "create", "--name", "Casa", "--reads", "task", identity=HUMAN, expect_ok=False).stderr


def test_mudar_o_agente_vale_na_proxima_vez(repo, cosmos, claude):
    a = agente(cosmos)
    cosmos("agent", "update", a["id"], "--proposes", "note.create", "--schedule", "daily 20:00", identity=HUMAN, expect_ok=True)
    claude.responde({"report": "ok", "proposals": [{"action": "task.create", "title": "x"}, {"action": "note.create", "title": "y"}]})
    assert rodar(cosmos, dia(1)).json()["ran"] == []
    run = execucao(repo, rodar(cosmos, dia(1, "20:05")).json())
    assert [p["status"] for p in run["proposals"]] == ["refused", "pending"]


# ------------------------------------------------------------------ coordenação

def test_coordenador_ouve_os_outros_e_nao_passa_dos_limites(repo, cosmos, claude):
    t = criar(cosmos, "task", "Pagar o IPTU")
    n = criar(cosmos, "note", "Receita de bolo")
    fin = agente(cosmos, "Finanças", None, reads="task", proposes="task.reschedule")
    chefe = agente(cosmos, "Coordenador", "daily 08:00", "--coordinates", fin["id"], reads="note", proposes="task.create")
    claude.responde({"report": "IPTU sem prazo.", "proposals": [{"action": "task.reschedule", "id": t, "due_date": dia(3)[:10]},
                                                             {"action": "task.create", "title": "não pode"}]},
                    {"report": "Resumo do dia.", "proposals": [{"action": "task.create", "title": "Separar o boleto"},
                                                               {"action": "task.reschedule", "id": t, "due_date": dia(3)[:10]}]})
    r = rodar(cosmos, dia(1)).json()
    dele, do_chefe = claude.pedidos
    assert t in dele["texto"] and n not in dele["texto"]
    assert "IPTU sem prazo." in do_chefe["texto"] and n in do_chefe["texto"]
    runs = {frontmatter(p)["agent"]: frontmatter(p) for p in (repo / "runtime/runs").glob("*.md")}
    assert runs[fin["id"]]["parent_run"] == runs[chefe["id"]]["id"] == r["ran"][0]["run"]
    for dono in (fin["id"], chefe["id"]):
        assert [p["status"] for p in runs[dono]["proposals"]] == ["pending", "refused"]


def test_coordenacao_sem_volta(cosmos):
    a = agente(cosmos, "A", None)
    b = agente(cosmos, "B", None, "--coordinates", a["id"])
    assert "volta" in cosmos("agent", "update", a["id"], "--coordinates", b["id"], identity=HUMAN, expect_ok=False).stderr
    c = agente(cosmos, "C", None, "--coordinates", b["id"])
    assert "níveis" in cosmos("agent", "create", "--name", "D", "--reads", "task", "--coordinates", c["id"],
                              identity=HUMAN, expect_ok=False).stderr


# --------------------------------------------------------------- mais autonomia

def test_so_faz_sozinho_depois_de_cinco_vezes_aceitas(repo, cosmos, claude):
    a = agente(cosmos, proposes="task.create")
    claude.responde({"report": "ok", "proposals": [{"action": "task.create", "title": "Regar as plantas"}]})
    for n in range(1, 6):
        assert "cinco" in cosmos("automation", "promote", a["automation"], identity=HUMAN, expect_ok=False).stderr
        run = rodar(cosmos, dia(n)).json()["ran"][0]["run"]
        cosmos("run", "accept", run, "1", identity=HUMAN, expect_ok=True)
    assert cosmos("automation", "promote", a["automation"], identity=HUMAN, expect_ok=True).json()["mode"] == "auto_notify"
    run = execucao(repo, rodar(cosmos, dia(6)).json())
    assert run["proposals"][0]["status"] == "applied" and find_entity(repo, run["proposals"][0]["result"])
    assert cosmos("context", identity=HUMAN).json()["agenda"]["routines"][0]["done"] == 1
    # Uma proposta fora do permitido devolve a rotina a só propor.
    claude.responde({"report": "ok", "proposals": [{"action": "task.create", "title": "a"}, {"action": "pause"}]})
    run = execucao(repo, rodar(cosmos, dia(7)).json())
    assert [p["status"] for p in run["proposals"]] == ["pending", "refused"]
    assert frontmatter(find_entity(repo, a["automation"]))["mode"] == "propose"
    assert cosmos("automation", "promote", a["automation"], identity=HUMAN, expect_ok=False).returncode


# ------------------------------------------------------------------ agendamento

def test_mostra_como_agendar_e_nao_agenda(repo, cosmos):
    r = cosmos("automation", "schedule", identity=HUMAN, expect_ok=True).json()
    assert str(repo) in r["command"] and "automation due" in r["command"] and r["remove"]
    assert ("Register-ScheduledTask" if os.name == "nt" else "crontab") in r["command"]


@pytest.mark.skipif(os.name != "nt" or not os.environ.get("CI"), reason="agenda de verdade só na máquina descartável do CI")
def test_o_windows_aceita_o_agendamento(cosmos):
    r = cosmos("automation", "schedule", identity=HUMAN, expect_ok=True).json()
    for passo in (r["command"], r["remove"]):
        p = subprocess.run(["powershell", "-NoProfile", "-Command", "$ErrorActionPreference='Stop'; " + passo],
                           capture_output=True, text=True, errors="replace", timeout=100)
        assert p.returncode == 0, p.stderr
