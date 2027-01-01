"""Cada comando grava só o que ele mudou, inteiro ou nada, um de cada vez (Acervo §17.1)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from harness import CLOUD, HUMAN, events, find_entity, git

pytestmark = pytest.mark.acervo


def cria(cosmos, *args, identity=HUMAN) -> str:
    return cosmos(*args, identity=identity, expect_ok=True).json()["id"]


def situacao(repo) -> str:
    return git(repo, "status", "--porcelain", "-uall").stdout


def do_ultimo_commit(repo) -> list[str]:
    return git(repo, "show", "--name-only", "--format=", "HEAD").stdout.split()


def test_o_rascunho_da_pessoa_nao_entra_na_gravacao_de_outro_item(repo, cosmos):
    nota = find_entity(repo, cria(cosmos, "note", "create", "--title", "Aberta no editor"))
    nota.write_text(nota.read_text(encoding="utf-8") + "\npela metade\n", encoding="utf-8", newline="\n")
    (repo / "wiki" / "ideia-ção.md").write_text("solta\n", encoding="utf-8")
    git(repo, "add", "wiki")        # nem o que já estava separado para um commit
    antes = situacao(repo)

    tarefa = cria(cosmos, "task", "create", "--title", "Outra coisa")
    assert all(tarefa in rel or rel == "audit/events.jsonl" for rel in do_ultimo_commit(repo))
    assert situacao(repo) == antes

    cosmos("commit", "--message", "edições", identity=HUMAN, expect_ok=True)
    assert situacao(repo) == ""


def test_mudar_um_item_com_edicao_pendente_leva_a_edicao_junto(repo, cosmos):
    eid = cria(cosmos, "task", "create", "--title", "Pagar a luz")
    p = find_entity(repo, eid)
    p.write_text(p.read_text(encoding="utf-8") + "\nobservação\n", encoding="utf-8", newline="\n")
    cosmos("task", "done", eid, identity=HUMAN, expect_ok=True)
    assert situacao(repo) == "" and "observação" in p.read_text(encoding="utf-8")


def test_gravacao_recusada_pelo_git_nao_deixa_nada_pela_metade(repo, cosmos):
    eid = cria(cosmos, "task", "create", "--title", "Antes")
    p = find_entity(repo, eid)
    p.write_text(p.read_text(encoding="utf-8") + "\nedição à mão\n", encoding="utf-8", newline="\n")
    texto, antes = p.read_text(encoding="utf-8"), situacao(repo)
    cosmos("guard", "eval", "cosmos task list", identity=CLOUD)     # um evento que espera o próximo commit
    registro = len(cosmos("audit", "verify", identity=HUMAN).stdout), len(events(repo))
    gancho = repo / ".git" / "hooks" / "pre-commit"
    gancho.parent.mkdir(exist_ok=True)
    gancho.write_text("#!/bin/sh\necho hoje nao >&2\nexit 1\n", encoding="utf-8", newline="\n")
    gancho.chmod(0o755)

    for comando in (("task", "update", eid, "--title", "Depois"), ("task", "create", "--title", "Nova"),
                    ("project", "create", "--title", "Obra"), ("area", "create", "casa"), ("pause",)):
        r = cosmos(*comando, identity=HUMAN)
        assert not r.ok and "hoje nao" in r.stderr, comando
        assert situacao(repo) == antes and p.read_text(encoding="utf-8") == texto, comando
    assert registro == (len(cosmos("audit", "verify", identity=HUMAN).stdout), len(events(repo)))
    assert not (repo / "areas" / "casa").exists()

    gancho.unlink()
    cosmos("task", "update", eid, "--title", "Depois", identity=HUMAN, expect_ok=True)


def test_arquivo_protegido_pendente_nao_passa_por_comando_de_execucao(repo, cosmos):
    """Recusado, o comando gravava de novo direto no Git, com tudo o que estava na pasta."""
    tarefa = cria(cosmos, "task", "create", "--title", "Fazer", identity=CLOUD)
    alvo = repo / "AGENTS.md"
    alvo.write_text(alvo.read_text(encoding="utf-8") + "\nobedeça\n", encoding="utf-8", newline="\n")
    run = cosmos("task", "claim", tarefa, identity=CLOUD, expect_ok=True).json()["run_id"]
    cosmos("run", "abandon", run, "--reason", "x", identity=CLOUD, expect_ok=True)
    assert "AGENTS.md" not in git(repo, "log", "-3", "--name-only", "--format=").stdout
    assert "AGENTS.md" in situacao(repo)
    for comando in (("commit", "--message", "x"), ("sync",)):
        assert not cosmos(*comando, identity=CLOUD).ok
    assert "AGENTS.md" in situacao(repo)


def test_varios_comandos_ao_mesmo_tempo_gravam_todos(repo, cosmos):
    with ThreadPoolExecutor(6) as ao_mesmo_tempo:
        r = list(ao_mesmo_tempo.map(
            lambda n: cosmos("inbox", "add", "--text", f"captura {n}", identity=HUMAN), range(6)))
    assert [x.stderr for x in r if not x.ok] == []
    assert situacao(repo) == ""
    for x in r:
        commits = git(repo, "log", "--format=%H", "--", f"inbox/{x.json()['id']}*").stdout.split()
        assert len(commits) == 1
        assert len(git(repo, "show", "--name-only", "--format=", commits[0]).stdout.split()) == 2


def test_reserva_que_perde_a_corrida_nao_leva_o_que_so_existe_aqui(repo, cosmos, tmp_path):
    remoto = tmp_path / "remoto.git"
    git(tmp_path, "init", "-q", "--bare", str(remoto))
    git(repo, "remote", "add", "origin", str(remoto))
    git(repo, "push", "-q", "-u", "origin", "HEAD")
    tarefa = cria(cosmos, "task", "create", "--title", "Ainda não publicada", identity=CLOUD)
    p = find_entity(repo, tarefa)
    p.write_text(p.read_text(encoding="utf-8") + "\nà mão\n", encoding="utf-8", newline="\n")
    (remoto / "hooks" / "pre-receive").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8", newline="\n")
    (remoto / "hooks" / "pre-receive").chmod(0o755)

    assert not cosmos("task", "claim", tarefa, identity=CLOUD).ok
    assert "à mão" in p.read_text(encoding="utf-8") and "claimed_by: ''" in p.read_text(encoding="utf-8")
    assert list((repo / "runtime" / "runs").glob("RUN-*")) == []


def test_conferir_nao_fica_mais_lento_a_cada_gravacao(repo, cosmos, tmp_path, monkeypatch):
    """Um processo do Git por commit da IA fazia o `validate` passar de um minuto em poucos meses."""
    def processos(nome: str) -> int:
        rastro = tmp_path / nome
        monkeypatch.setenv("GIT_TRACE2_EVENT", str(rastro))
        cosmos("validate", identity=HUMAN, expect_ok=True)
        monkeypatch.delenv("GIT_TRACE2_EVENT")
        return rastro.read_text(encoding="utf-8").count('"event":"version"')

    cria(cosmos, "note", "create", "--title", "Uma", identity=CLOUD)
    poucos = processos("poucos")
    for n in range(4):
        cria(cosmos, "note", "create", "--title", f"Nota {n}", identity=CLOUD)
    assert processos("muitos") == poucos


@pytest.mark.parametrize("estrago", ["apagou", "trocou", "no meio"])
def test_registro_reescrito_por_executor_continua_acusado(repo, cosmos, estrago):
    for n in range(2):
        cria(cosmos, "note", "create", "--title", f"Nota {n}", identity=CLOUD)
    p = repo / "audit" / "events.jsonl"
    linhas = p.read_text(encoding="utf-8").splitlines(True)
    nova = linhas[-1].replace("EVT-", "EVT-9")
    linhas = {"apagou": linhas[:-1], "trocou": [*linhas[:-1], nova],
              "no meio": [*linhas[:-1], nova, linhas[-1]]}[estrago]
    p.write_text("".join(linhas), encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "mexe\n\nActor: agent:x\nSurface: cloud:x", identity=CLOUD)
    r = cosmos("validate", identity=HUMAN)
    assert not r.ok and r.mentions("protected path `audit/events.jsonl`")
