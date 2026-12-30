"""Uma sessão na nuvem trabalha num ramo próprio: o que ela salva chega à principal."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from harness import CLI, CLOUD, HUMAN, git

pytestmark = pytest.mark.acervo


@pytest.fixture
def nuvem(repo, tmp_path, cosmos_bin):
    """O contêiner: clone sem `origin/HEAD`, num ramo aberto pela plataforma."""
    remoto = tmp_path / "remoto.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    git(repo, "remote", "add", "origin", str(remoto))
    assert git(repo, "push", "-q", "origin", "main").returncode == 0
    pasta = tmp_path / "nuvem"
    subprocess.run(["git", "clone", "-q", str(remoto), str(pasta)], check=True)
    git(pasta, "remote", "set-head", "origin", "--delete")
    git(pasta, "switch", "-q", "-c", "claude/sessao")
    return CLI(cosmos_bin, pasta, "cosmos"), pasta, remoto


def na_principal(remoto) -> str:
    return git(remoto, "ls-tree", "-r", "--name-only", "main").stdout


def test_sync_da_nuvem_entrega_na_principal(repo, cosmos, nuvem):
    cli, _, remoto = nuvem
    daqui = cosmos("note", "create", "--title", "Do computador", "--body", "x",
                   identity=HUMAN, expect_ok=True).json()["id"]
    cosmos("sync", identity=HUMAN, expect_ok=True)
    dela = cli("note", "create", "--title", "Do celular", "--body", "y",
               identity=CLOUD, expect_ok=True).json()["id"]
    r = cli("sync", identity=CLOUD, expect_ok=True).json()
    assert r["pushed"] and r["delivered"] and r["delivered_to"] == "main"
    assert daqui in na_principal(remoto) and dela in na_principal(remoto)
    cosmos("sync", identity=HUMAN, expect_ok=True)
    assert list((repo / "wiki").glob(f"{dela}*"))


def test_ramo_de_uma_pessoa_fica_onde_ela_o_pos(nuvem):
    cli, _, remoto = nuvem
    nota = cli("note", "create", "--title", "Rascunho", "--body", "x",
               identity=HUMAN, expect_ok=True).json()["id"]
    r = cli("sync", identity=HUMAN, expect_ok=True).json()
    assert r["pushed"] and "delivered" not in r
    assert nota not in na_principal(remoto)


def test_mudanca_protegida_espera_um_pr(nuvem):
    cli, pasta, remoto = nuvem
    antes = git(remoto, "rev-parse", "main").stdout
    (pasta / "workflows" / "novo.md").write_text("x\n", encoding="utf-8")
    git(pasta, "add", "-A")
    git(pasta, "commit", "-q", "-m", "muda protegido", identity=HUMAN)
    r = cli("sync", identity=CLOUD, expect_ok=True).json()
    assert r["pushed"] and r["delivered"] is False and "PR" in r["deliver_reason"]
    assert git(remoto, "rev-parse", "main").stdout == antes


def hook(pasta, comando: str) -> str:
    evento = {"cwd": str(pasta), "tool_name": "Bash", "tool_input": {"command": comando}}
    p = subprocess.run([sys.executable, str(pasta / ".claude/hooks/guard.py")],
                       input=json.dumps(evento), text=True, capture_output=True, cwd=pasta)
    return json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"]


def test_hook_libera_o_dia_a_dia_e_le_a_linha_inteira(nuvem):
    _, pasta, _ = nuvem
    for comando in ("git switch -c claude/outra", "git push -u origin claude/outra",
                    f"cd '{pasta}' && bin/cosmos sync"):
        assert hook(pasta, comando) == "allow", comando
    for comando in ("ls; rm -rf inbox", "ls\nrm -rf inbox", "git push --force", "gh pr merge 1"):
        assert hook(pasta, comando) == "deny", comando


def test_git_push_obedece_aos_freios_do_sync(nuvem):
    cli, pasta, _ = nuvem
    assert hook(pasta, "git push origin claude/sessao") == "allow"
    cli("pause", "--reason", "teste", identity=HUMAN, expect_ok=True)
    assert hook(pasta, "git push origin claude/sessao") == "deny"
    cli("resume", identity=HUMAN, expect_ok=True)
    cli("note", "create", "--title", "Só aqui", "--body", "x", "--privacy", "local_only",
        identity=HUMAN, expect_ok=True)
    git(pasta, "remote", "set-url", "origin", "https://example.invalid/dona/cerebro.git")
    assert hook(pasta, "git push origin claude/sessao") == "deny"
