"""
No computador, o comando que a IA roda sai com a credencial da pessoa. O que só ela
decide pede a confirmação dela, fora da conversa (Runtime §16), e a proteção que
falha nega (Integração §9).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from harness import CLOUD, HUMAN

pytestmark = pytest.mark.runtime


def hook(repo, comando: str = "", identity=HUMAN, **evento) -> dict:
    evento = {"cwd": str(repo), "tool_name": "Bash", "tool_input": {"command": comando}, **evento}
    env = {**os.environ, **identity.env()}
    del env["COSMOS_ACTOR"]
    p = subprocess.run([sys.executable, str(repo / ".claude/hooks/guard.py")], input=json.dumps(evento),
                       text=True, encoding="utf-8", capture_output=True, cwd=repo, env=env)
    assert p.returncode in (0, 2), p.stderr
    saida = json.loads(p.stdout)["hookSpecificOutput"] if p.stdout.strip() else {"permissionDecision": "-"}
    assert (p.returncode == 2) is (saida["permissionDecision"] == "deny")
    return saida


SO_DO_DONO = [
    "resume", "upgrade --apply", "upgrade --undo", "--format json resume", "upgrade --app",
    "onboarding run --answers inbox/x.yaml", "bootstrap sync", "agent sync",
    "agent create --name x --reads task", "agent update agent.x --proposes task.done", "automation enable AUT-1", "automation disable AUT-1",
    "automation create --name x", "automation update AUT-1 --field mode=auto", "automation promote AUT-1",
    "approval approve APV-1", "approval update APV-1 --field status=approved",
    "run reset RUN-1", "repo migrate a b --entity NTE-1 --target ../outro",
    "inbox connect klip https://example.invalid/x.git", "inbox disconnect klip",
    "promote x --into .claude/commands", "key new humano --principal pessoa@exemplo.com",
    "note update NTE-1 --privacy cloud_allowed", "task update TSK-1 --execution any",
    "notify --channel grupo --message oi", "vault import /outra/pasta", "panel --phone", "panel --phone pc.rede.example",
]
DIA_A_DIA = [
    "task create --title 'Pagar a luz'", "task done TSK-1", "note create --title x --body -",
    "note create --title x --body \"$(cat wiki/a.md)\"", "task update TSK-1 --due-date 2026-01-02",
    "sync", "validate", "upgrade", "onboarding questions", "inbox pull", "inbox list", "pause --reason x",
    "notify --message oi", "automation list", "automation run AUT-1", "automation schedule", "run accept RUN-1 1", "run decline RUN-1 2", "approval list", "--help", "comando-que-nao-existe",
]


@pytest.mark.parametrize("comando", SO_DO_DONO)
def test_so_a_pessoa_decide(repo, comando):
    r = hook(repo, f"bin/cosmos {comando}")
    assert r["permissionDecision"] == "ask" and "ALERTA" in r["permissionDecisionReason"]
    assert hook(repo, f"bin/cosmos {comando}", CLOUD)["permissionDecision"] == "deny"


@pytest.mark.parametrize("comando", DIA_A_DIA)
def test_o_dia_a_dia_segue_sem_pergunta(repo, comando):
    assert hook(repo, f"bin/cosmos {comando}")["permissionDecision"] == "allow"


@pytest.mark.parametrize("comando", [
    "bin/cosmos status; bin/cosmos resume",         # a pessoa precisa saber ao que diz sim
    "bin/cosmos $(echo resume)", 'bin/cosmos "$(echo resume)"',
    'bin/cosmos upgrade "$(echo --apply)"', "bin/cosmos note update NTE-1 $(echo --privacy cloud_allowed)",
    "bin/cosmos {resume,}", "bin/cosmos resum?",
])
def test_comando_disfarcado_e_negado(repo, comando):
    assert hook(repo, comando)["permissionDecision"] == "deny"


def test_worker_nao_confirma_pela_pessoa(repo, cosmos):
    for quem in (HUMAN, CLOUD):
        assert cosmos("guard", "--", "cosmos", "resume", identity=quem).denied


def test_configuracoes_pedem_confirmacao_mesmo_sem_o_hook(repo):
    regras = json.loads((repo / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["ask"]
    for inicio in ("cosmos", "bin/cosmos", "./bin/cosmos"):
        for comando in ("resume", "onboarding run", "promote", "upgrade"):
            assert f"Bash({inicio} {comando}:*)" in regras


# --- conectores ------------------------------------------------------------- #

@pytest.mark.parametrize("ferramenta,decisao", [
    ("mcp__Gmail__send_message", "ask"), ("mcp__claude_ai_Gmail__create_draft", "ask"),
    ("mcp__x__sendMessage", "ask"), ("mcp__Google_Drive__share-file", "ask"),
    ("mcp__Gmail__search_threads", "-"), ("mcp__x__getUpdates", "-"),       # vale a permissão da plataforma
])
def test_conector_que_envia_ou_muda_pede_confirmacao(repo, ferramenta, decisao):
    assert hook(repo, tool_name=ferramenta, tool_input={})["permissionDecision"] == decisao


# --- falhou, nega ----------------------------------------------------------- #

def guarda_do_kit(repo) -> dict:
    cfg = json.loads((repo / ".claude/settings.json").read_text(encoding="utf-8"))
    [grupo] = cfg["hooks"]["PreToolUse"]
    assert "mcp__.*" in grupo["matcher"].split("|")
    return grupo["hooks"][0]


def test_hook_da_protecao_bloqueia_quando_nao_roda(repo):
    h = guarda_do_kit(repo)
    assert h["onFailure"] == "block" and h["shell"] == "bash" and "args" not in h


@pytest.mark.parametrize("defeito", ["payload", "cli", "demora"])
def test_protecao_com_defeito_nega(repo, defeito):
    entrada = json.dumps({"cwd": str(repo), "tool_name": "Bash", "tool_input": {"command": "ls"}})
    env = {**os.environ, **HUMAN.env()}
    if defeito == "payload":
        entrada = "isto não é json"
    elif defeito == "cli":
        (repo / "bin/cosmos").write_text("raise RuntimeError\n", encoding="utf-8")
    else:
        (repo / "bin/cosmos").write_text("import time; time.sleep(30)\n", encoding="utf-8")
        env["COSMOS_GUARD_TIMEOUT"] = "1"
    p = subprocess.run([sys.executable, str(repo / ".claude/hooks/guard.py")], input=entrada,
                       text=True, encoding="utf-8", capture_output=True, cwd=repo, env=env, timeout=25)
    assert p.returncode == 2
    assert json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def bash() -> str | None:
    """O shell que o Claude Code usa: no Windows, o do Git, e não o do WSL."""
    if os.name != "nt":
        return shutil.which("sh")
    for base in Path(shutil.which("git") or "x").resolve().parents:
        if (base / "bin" / "bash.exe").exists():
            return str(base / "bin" / "bash.exe")
    return None


def roda_como_o_claude_code(repo, evento: str, comando: str, env: dict):
    linha = comando.replace("${CLAUDE_PROJECT_DIR}", str(repo))
    return subprocess.run([bash(), "-c", linha], input=evento, text=True, encoding="utf-8",
                          capture_output=True, cwd=repo, env={**env, "CLAUDE_PROJECT_DIR": str(repo)})


@pytest.mark.skipif(bash() is None, reason="sem o shell do Git")
def test_hooks_rodam_pelo_comando_declarado(repo):
    cfg = json.loads((repo / ".claude/settings.json").read_text(encoding="utf-8"))["hooks"]
    env = {**os.environ, **HUMAN.env()}
    evento = json.dumps({"cwd": str(repo), "tool_name": "Bash", "tool_input": {"command": "bin/cosmos resume"}})
    for nome, grupos in cfg.items():
        p = roda_como_o_claude_code(repo, evento, grupos[0]["hooks"][0]["command"], env)
        assert p.returncode == 0, (nome, p.stderr)
        if nome == "PreToolUse":
            assert json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] == "ask"


@pytest.mark.skipif(sys.platform == "win32", reason="precisa de um PATH só com o essencial")
@pytest.mark.parametrize("nome", ["python3", None])
def test_hook_acha_o_python_ou_nega(repo, tmp_path, nome):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for x in ("sh", "dirname", "git"):
        (bin_ / x).symlink_to(shutil.which(x))
    if nome:
        (bin_ / nome).write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        (bin_ / nome).chmod(0o755)
    evento = json.dumps({"cwd": str(repo), "tool_name": "Bash", "tool_input": {"command": "ls"}})
    p = roda_como_o_claude_code(repo, evento, guarda_do_kit(repo)["command"],
                                {**os.environ, **HUMAN.env(), "PATH": str(bin_)})
    assert p.returncode == (0 if nome else 2), p.stderr
