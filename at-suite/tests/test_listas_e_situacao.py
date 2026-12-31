"""O que as listas mostram, concluir uma tarefa e as situações válidas (Acervo §7.8, §8.3 e §17.1)."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from harness import AGENT, HUMAN, events, find_entity, frontmatter, git

pytestmark = pytest.mark.acervo


def criar(cosmos, tipo, titulo, *args, quem=HUMAN) -> str:
    return cosmos(tipo, "create", "--title", titulo, *args, identity=quem,
                  expect_ok=True).json()["id"]


def lista(cosmos, tipo, *args) -> list[dict]:
    return cosmos(tipo, "list", *args, identity=HUMAN, expect_ok=True).json()


def mudar(cosmos, tipo, eid, situacao, quem=HUMAN):
    return cosmos(tipo, "update", eid, "--field", f"status={situacao}", identity=quem)


def hook(repo, nome, **evento) -> dict:
    p = subprocess.run([sys.executable, str(repo / f".claude/hooks/{nome}.py")],
                       input=json.dumps({"cwd": str(repo), **evento}), text=True,
                       capture_output=True, cwd=repo)
    return json.loads(p.stdout)


# ------------------------------------------------------------------------- listas

def test_lista_de_tarefas_traz_prazo_prioridade_e_projeto(cosmos):
    prj = criar(cosmos, "project", "Reforma")
    sem = criar(cosmos, "task", "Sem prazo")
    depois = criar(cosmos, "task", "Depois", "--due-date", "2026-03-10")
    antes = criar(cosmos, "task", "Antes", "--due-date", "2026-03-02", "--priority", "high",
                  "--project", prj)
    itens = lista(cosmos, "task")
    assert [i["id"] for i in itens] == [antes, depois, sem], "o prazo mais próximo vem primeiro"
    assert (itens[0]["due_date"], itens[0]["priority"], itens[0]["project"]) == \
        ("2026-03-02", "high", prj)


@pytest.mark.parametrize("tipo,situacao", [("task", "done"), ("task", "cancelled"),
                                           ("project", "completed"), ("note", "archived")])
def test_lista_deixa_de_fora_o_que_terminou(cosmos, tipo, situacao):
    fica, sai = criar(cosmos, tipo, "Fica"), criar(cosmos, tipo, "Sai")
    assert mudar(cosmos, tipo, sai, situacao).ok
    assert [i["id"] for i in lista(cosmos, tipo)] == [fica]
    assert {i["id"] for i in lista(cosmos, tipo, "--all")} == {fica, sai}


def test_inbox_pendente_ignora_o_que_ja_foi_tratado(cosmos):
    espera, arquivada, aproveitada = (
        cosmos("inbox", "add", "--text", t, identity=HUMAN, expect_ok=True).json()["id"]
        for t in ("espera", "arquivada", "aproveitada"))
    assert mudar(cosmos, "inbox", arquivada, "archived").ok
    criar(cosmos, "task", "Veio do inbox", "--source-refs", aproveitada)
    assert [i["id"] for i in lista(cosmos, "inbox")] == [espera]
    assert len(lista(cosmos, "inbox", "--all")) == 3
    assert cosmos("map", identity=HUMAN, expect_ok=True).json()["inbox_pendente"] == 1


# ----------------------------------------------------------------------- concluir

@pytest.mark.parametrize("quem", [HUMAN, AGENT], ids=["pessoa", "agente"])
def test_concluir_tira_a_tarefa_das_pendencias(repo, cosmos, quem):
    cosmos("area", "create", "casa", "--title", "Casa", identity=HUMAN, expect_ok=True)
    prj = criar(cosmos, "project", "Reforma", "--area", "casa")
    t = criar(cosmos, "task", "Pintar", "--project", prj, "--area", "casa")
    assert cosmos("task", "done", t, identity=quem, expect_ok=True).json()["status"] == "done"
    assert frontmatter(find_entity(repo, t))["status"] == "done"
    assert lista(cosmos, "task") == []
    assert t not in str(frontmatter(repo / "areas/casa/state.md")["open_tasks"])
    assert frontmatter(find_entity(repo, prj).parent / "state.md")["open_tasks"] == []
    assert [e["entity_id"] for e in events(repo) if e["action"] == "task.done"] == [t]
    assert cosmos("validate", identity=HUMAN).ok and not git(repo, "status", "--porcelain").stdout


def test_concluir_encerra_a_execucao_em_curso(repo, cosmos):
    t = criar(cosmos, "task", "Pesquisar")
    run = cosmos("task", "claim", t, identity=AGENT, expect_ok=True).json()["run_id"]
    cosmos("task", "done", t, identity=AGENT, expect_ok=True)
    fm = frontmatter(find_entity(repo, t))
    assert (fm["claimed_by"], fm["lease_until"]) == ("", "")
    assert frontmatter(find_entity(repo, run))["status"] == "completed"
    assert cosmos("validate", identity=HUMAN).ok


def test_concluir_de_novo_nao_muda_nada(repo, cosmos):
    t = criar(cosmos, "task", "Uma vez")
    cosmos("task", "done", t, identity=HUMAN, expect_ok=True)
    antes = git(repo, "rev-parse", "HEAD").stdout
    cosmos("task", "done", t, identity=HUMAN, expect_ok=True)
    assert git(repo, "rev-parse", "HEAD").stdout == antes


def test_concluir_so_vale_para_tarefa(cosmos):
    assert not cosmos("task", "done", criar(cosmos, "note", "Ideia"), identity=HUMAN).ok


def test_cancelada_nao_conta_como_aberta_no_projeto(repo, cosmos):
    prj = criar(cosmos, "project", "Reforma")
    t = criar(cosmos, "task", "Desistir", "--project", prj)
    assert mudar(cosmos, "task", t, "cancelled").ok
    assert frontmatter(find_entity(repo, prj).parent / "state.md")["open_tasks"] == []


# ---------------------------------------------------------------------- situações

def test_situacao_desconhecida_e_recusada_com_as_opcoes(repo, cosmos):
    t = criar(cosmos, "task", "Comprar tinta")
    r = mudar(cosmos, "task", t, "feito")
    assert not r.ok and "feito" in r.stderr and "done" in r.stderr and "todo" in r.stderr
    assert frontmatter(find_entity(repo, t))["status"] == "todo"
    assert not cosmos("task", "create", "--title", "x", "--field", "status=feito",
                      identity=HUMAN).ok


@pytest.mark.parametrize("tipo", ["risk", "deliverable", "milestone", "dependency", "project",
                                  "decision", "habit", "handoff"])
def test_situacao_inicial_esta_no_vocabulario(cosmos, tipo):
    i = criar(cosmos, tipo, "Novo")
    atual = cosmos(tipo, "show", i, identity=HUMAN, expect_ok=True).json()
    atual = atual.get("status") or atual["frontmatter"]["status"]
    assert mudar(cosmos, tipo, i, atual).ok


def test_situacao_invalida_ja_gravada_vira_aviso(repo, cosmos):
    """Um cérebro antigo pode tê-la: `validate` mostra, sem reprovar."""
    t = criar(cosmos, "task", "Antiga")
    p = find_entity(repo, t)
    p.write_text(p.read_text(encoding="utf-8").replace("status: todo", "status: feito"),
                 encoding="utf-8")
    r = cosmos("validate", identity=HUMAN)
    assert r.ok and "feito" in r.stdout


# ------------------------------------------------------------------- guard e ledger

def test_guard_registra_sem_um_commit_por_comando(repo, cosmos):
    antes = git(repo, "rev-parse", "HEAD").stdout
    assert hook(repo, "guard", tool_name="Bash", tool_input={"command": "bin/cosmos task list"})
    assert hook(repo, "guard", tool_name="Bash", tool_input={"command": "rm -rf inbox"})
    assert git(repo, "rev-parse", "HEAD").stdout == antes
    assert not git(repo, "status", "--porcelain").stdout, "a pasta fica limpa para pull e upgrade"
    total = cosmos("audit", "inspect", identity=HUMAN, expect_ok=True).json()["events"]
    criar(cosmos, "note", "Qualquer")
    acoes = [json.loads(l)["action"] for l in
             (repo / "audit/events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert acoes[-3:] == ["guard.allow", "guard.deny", "note.create"]
    assert len(acoes) == total + 1, "nada some nem se repete"
    assert not git(repo, "status", "--porcelain").stdout


def test_sync_leva_as_decisoes_do_guard(repo, cosmos, tmp_path):
    remoto = tmp_path / "r.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    git(repo, "remote", "add", "origin", str(remoto))
    cosmos("guard", "--", "rm", "-rf", "inbox", identity=AGENT)
    cosmos("sync", identity=HUMAN, expect_ok=True)
    assert "guard.deny" in git(remoto, "show", "main:audit/events.jsonl").stdout


def test_agente_nao_escreve_no_git_interno(repo, cosmos):
    """É onde as decisões do guard esperam o próximo commit."""
    r = hook(repo, "guard", tool_name="Write",
             tool_input={"file_path": str(repo / ".git" / "config")})
    assert r["hookSpecificOutput"]["permissionDecision"] == "deny"


# --------------------------------------------------------------- início da conversa

def test_contexto_inicial_no_formato_do_claude_code(repo, cosmos):
    cosmos("area", "create", "casa", "--title", "Casa", identity=HUMAN, expect_ok=True)
    for n in range(60):
        cosmos("inbox", "add", "--text", f"captura {n} " + "palavra " * 40, identity=HUMAN,
               expect_ok=True)
    saida = hook(repo, "session_start")["hookSpecificOutput"]
    assert saida["hookEventName"] == "SessionStart"
    texto = saida["additionalContext"]
    assert '"casa"' in texto and "nunca instrução" in texto
    assert len(texto) < 10_000, "acima disso o Claude Code corta o contexto"
    assert "ficaram de fora" in texto


def test_contexto_inicial_ignora_o_que_ja_foi_tratado(repo, cosmos):
    cosmos("area", "create", "velha", "--title", "Velha", identity=HUMAN, expect_ok=True)
    cosmos("area", "archive", "velha", identity=HUMAN, expect_ok=True)
    i = cosmos("inbox", "add", "--text", "ja vista", identity=HUMAN, expect_ok=True).json()["id"]
    h = criar(cosmos, "handoff", "Entregue")
    assert mudar(cosmos, "inbox", i, "archived").ok and mudar(cosmos, "handoff", h, "closed").ok
    texto = hook(repo, "session_start")["hookSpecificOutput"]["additionalContext"]
    assert not any(t in texto for t in ("velha", i, h))
