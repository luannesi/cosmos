"""Senha e chave não entram no histórico, de onde não saem mais (Acervo §17.7)."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from harness import CLOUD, HUMAN, find_entity, git

pytestmark = pytest.mark.acervo

# Montados em pedaços: inteiros, pareceriam chaves de verdade a quem vigia este repositório.
SEGREDOS = [
    "a senha: tr0ub4dor", "Senha do wifi = casa-2026!", "password: hunter2", "PIN: 4821", "minha senha é Abc12345",
    "token=" + "9f8e7d6c5b4a39281706", "gh" + "p_" + "a1B2" * 9, "AK" + "IA" + "ABCDEFGH23456789"[:16],
    "-----BEGIN " + "OPENSSH PRIVATE KEY-----", "sk-" + "ant-api03-" + "x9Y8" * 8,
    "https://pessoa:" + "s3nh4boa" + "@example.invalid/x.git", "cartão 4111 1111 1111 1111",
]
COMUNS = [
    "Trocar a senha do banco", "a senha é fácil de lembrar", "senha: ver no gerenciador", "senha: ********",
    "password: <sua senha>", "Ligar 11 99999-0000", "pedido 4111 1111 1111 1112", "token: bin/cosmos",
    "PIN do cartão mudou em 2026", "https://example.invalid/a?token=", "O contrato 2026-0001 vence dia 3",
]


@pytest.mark.parametrize("texto", SEGREDOS)
def test_segredo_e_recusado_sem_ser_repetido(repo, cosmos, texto):
    for comando in (("inbox", "add", "--text", texto), ("note", "create", "--title", "x", "--body", texto)):
        r = cosmos(*comando, identity=HUMAN)
        assert not r.ok and "gerenciador de senhas" in r.stderr
        assert texto not in r.stderr and texto.split()[-1] not in r.stderr
    assert git(repo, "status", "--porcelain").stdout == ""
    assert git(repo, "log", "--all", "-p", f"-S{texto}", "--format=%H", "--", "inbox", "wiki").stdout == ""


@pytest.mark.parametrize("texto", COMUNS)
def test_texto_comum_passa(cosmos, texto):
    cosmos("inbox", "add", "--text", texto, identity=HUMAN, expect_ok=True)


def test_a_pessoa_pode_dizer_que_nao_e_segredo(repo, cosmos):
    texto = "senha: 12345 é a pior do mundo"
    eid = cosmos("inbox", "add", "--text", texto, "--allow-secret", identity=HUMAN, expect_ok=True).json()["id"]
    assert texto in find_entity(repo, eid).read_text(encoding="utf-8")
    cosmos("inbox", "update", eid, "--field", "status=archived", identity=HUMAN, expect_ok=True)
    for identidade, decisao in ((HUMAN, "ask"), (CLOUD, "deny")):
        env = {**os.environ, **identidade.env()}
        del env["COSMOS_ACTOR"]
        p = subprocess.run([sys.executable, str(repo / ".claude/hooks/guard.py")], text=True, capture_output=True,
                           input=json.dumps({"cwd": str(repo), "tool_name": "Bash", "tool_input": {
                               "command": "bin/cosmos inbox add --text x --allow-secret"}}), cwd=repo, env=env)
        assert json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] == decisao


def test_segredo_escrito_no_editor_para_no_commit_e_no_sync(repo, cosmos):
    eid = cosmos("note", "create", "--title", "Casa", identity=HUMAN, expect_ok=True).json()["id"]
    p = find_entity(repo, eid)
    p.write_text(p.read_text(encoding="utf-8") + "\nsenha: tr0ub4dor\n", encoding="utf-8", newline="\n")
    (repo / "resources/acesso.txt").write_text("PIN: 4821\n", encoding="utf-8")
    for comando in (("commit", "--message", "x"), ("sync",)):
        r = cosmos(*comando, identity=HUMAN)
        assert not r.ok and eid in r.stderr and "acesso.txt" in r.stderr
    assert "tr0ub4dor" in p.read_text(encoding="utf-8"), "o texto da pessoa continua onde ela o pôs"
    cosmos("commit", "--message", "x", "--allow-secret", identity=HUMAN, expect_ok=True)
