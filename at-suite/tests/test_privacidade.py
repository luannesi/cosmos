"""O que é da pessoa não sai do arquivo, e o que é só local não sai da máquina."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from harness import AGENT, HUMAN, find_entity, frontmatter, git

pytestmark = pytest.mark.acervo


def historico(repo) -> str:
    return (git(repo, "log", "--format=%B").stdout
            + (repo / "audit/events.jsonl").read_text(encoding="utf-8")).lower()


@pytest.mark.parametrize("quem", [HUMAN, AGENT], ids=["pessoa", "agente"])
def test_titulo_fica_fora_do_commit_e_do_ledger(repo, cosmos, quem):
    n = cosmos("note", "create", "--title", "Exame de sangue", "--body", "colesterol",
               identity=quem, expect_ok=True).json()["id"]
    cosmos("note", "update", n, "--title", "Exame de urina", identity=quem, expect_ok=True)
    cosmos("inbox", "add", "--text", "Exame de vista", identity=quem, expect_ok=True)
    assert "exame" not in historico(repo) and "colesterol" not in historico(repo)
    assert n.lower() in historico(repo)


def test_guard_nao_guarda_os_argumentos(repo, cosmos):
    """O hook passa todo comando do Claude pelo guard: o texto não pode ficar no ledger."""
    for cmd in (["cosmos", "note", "create", "--title", "Exame"], ["cosmos", "search", "exame"],
                ["cat", "wiki/exame.md"], ["X=exame", "ls"]):
        cosmos("guard", "--", *cmd, identity=AGENT)
    evento = {"cwd": str(repo), "tool_name": "Bash",
              "tool_input": {"command": 'cosmos inbox add --text "exame amanhã"'}}
    subprocess.run([sys.executable, str(repo / ".claude/hooks/guard.py")],
                   input=json.dumps(evento), text=True, capture_output=True, cwd=repo)
    assert "exame" not in historico(repo)
    assert "cosmos note create" in historico(repo) and "cosmos inbox add" in historico(repo)


@pytest.mark.parametrize("url,fora", [
    ("https://exemplo.invalid/c.git", True), ("git@exemplo.invalid:eu/c.git", True),
    ("ssh://nas.local/c.git", True), ("/mnt/copia/c.git", False), ("../c.git", False),
    ("file:///mnt/copia/c.git", False), ("D:/copia/c.git", False), ("D:\\copia\\c.git", False),
])
def test_local_only_olha_os_remotos_do_git(repo, cosmos, url, fora):
    git(repo, "remote", "add", "qualquer", url)
    r = cosmos("note", "create", "--title", "Segredo", "--privacy", "local_only", identity=HUMAN)
    assert r.denied == fora


def test_sync_nao_envia_item_local(repo, cosmos, tmp_path):
    """O remoto apareceu depois do item: o envio para, e a pessoa sabe por quê."""
    n = cosmos("note", "create", "--title", "Segredo", "--privacy", "local_only",
               identity=HUMAN, expect_ok=True).json()["id"]
    remoto = tmp_path / "r.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    git(repo, "remote", "add", "origin", str(remoto))
    git(repo, "remote", "add", "nuvem", "https://exemplo.invalid/c.git")
    r = cosmos("sync", identity=HUMAN).json()
    assert r["pushed"] is False and n in r["push_reason"]
    assert not git(remoto, "for-each-ref").stdout
    assert cosmos("validate", identity=HUMAN).denied

    git(repo, "remote", "remove", "nuvem")
    assert cosmos("sync", identity=HUMAN, expect_ok=True).json()["pushed"]


def test_privacidade_padrao_vale(repo, cosmos):
    p = repo / "metadata" / "repo.yaml"
    p.write_text(p.read_text(encoding="utf-8").replace(
        "default_privacy: cloud_allowed", "default_privacy: local_only"), encoding="utf-8")
    git(repo, "commit", "-qam", "padrão local", identity=HUMAN)
    for tipo in ("note", "task"):
        i = cosmos(tipo, "create", "--title", "x", identity=HUMAN, expect_ok=True).json()["id"]
        fm = frontmatter(find_entity(repo, i))
        assert fm["privacy"] == "local_only" and fm["execution"] == "local"
    i = cosmos("note", "create", "--title", "y", "--privacy", "cloud_allowed",
               identity=HUMAN, expect_ok=True).json()["id"]
    assert frontmatter(find_entity(repo, i))["privacy"] == "cloud_allowed"
    assert cosmos("validate", identity=HUMAN).ok


@pytest.mark.parametrize("par", ["privacy=cloud_allowed", "sensitive=false", "id=x"])
def test_field_nao_contorna_a_privacidade(repo, cosmos, par):
    n = cosmos("note", "create", "--title", "Segredo", "--privacy", "local_only",
               identity=HUMAN, expect_ok=True).json()["id"]
    assert cosmos("note", "update", n, "--field", par, identity=AGENT).denied
