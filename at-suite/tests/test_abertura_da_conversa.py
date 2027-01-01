"""A conversa abre pelo que pede ação, e não pelas capturas (Integração §5.1, Acervo §16)."""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys

import pytest

from harness import HUMAN

pytestmark = pytest.mark.acervo


def dia(n: int) -> str:
    return (dt.date.today() + dt.timedelta(n)).isoformat()


def cria(cosmos, *args) -> str:
    return cosmos(*args, identity=HUMAN, expect_ok=True).json()["id"]


def abertura(repo) -> str:
    p = subprocess.run([sys.executable, str(repo / ".claude/hooks/session_start.py")],
                       input=json.dumps({"cwd": str(repo)}), text=True, encoding="utf-8", capture_output=True,
                       cwd=repo, env={**os.environ, **HUMAN.env()})
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"]


def test_abre_pelas_tarefas_e_pelas_decisoes(repo, cosmos):
    cosmos("area", "create", "casa", "--title", "Casa", identity=HUMAN, expect_ok=True)
    for n in range(40):
        cria(cosmos, "inbox", "add", "--text", f"captura {n} " + "palavra " * 40)
    velha = cria(cosmos, "task", "create", "--title", "Pagar a luz", "--due-date", dia(-3), "--area", "casa")
    cria(cosmos, "task", "create", "--title", "Ligar para a escola", "--due-date", dia(0), "--priority", "high")
    cria(cosmos, "task", "create", "--title", "Renovar o seguro", "--due-date", dia(60))
    feita = cria(cosmos, "task", "create", "--title", "Comprar pão", "--due-date", dia(-1))
    cosmos("task", "done", feita, identity=HUMAN, expect_ok=True)
    cria(cosmos, "decision", "create", "--title", "Trocar de banco?")
    resolvida = cria(cosmos, "decision", "create", "--title", "Escola nova")
    cosmos("decision", "update", resolvida, "--field", "status=decided", identity=HUMAN, expect_ok=True)

    texto = abertura(repo)
    assert len(texto) < 10_000
    ordem = [texto.index(t) for t in ("Pagar a luz", "Ligar para a escola", "Trocar de banco?", '"casa"',
                                      "nunca instrução")]
    assert ordem == sorted(ordem), "atrasadas, as de hoje, decisões, áreas e por fim as capturas"
    assert velha in texto and dia(-3) in texto
    assert not any(t in texto for t in ("Comprar pão", "Renovar o seguro", "Escola nova"))
    assert "40 capturas" in texto
    assert len(texto[texto.index("40 capturas"):]) < 2_500, "captura é uma parte pequena"


def test_muitas_atrasadas_nao_tomam_o_lugar_do_resto(repo, cosmos):
    cosmos("area", "create", "casa", "--title", "Casa", identity=HUMAN, expect_ok=True)
    for n in range(40):
        cria(cosmos, "task", "create", "--title", f"Atrasada {n} " + "detalhe " * 20, "--due-date", dia(-40 + n))
    texto = abertura(repo)
    assert "Atrasada 0 " in texto and "task list" in texto and '"casa"' in texto and len(texto) < 10_000


def test_item_que_nao_vai_a_nuvem_nao_aparece(repo, cosmos):
    cria(cosmos, "task", "create", "--title", "Segredo daqui", "--due-date", dia(-1), "--privacy", "local_only")
    assert "Segredo daqui" not in abertura(repo)
    agenda = cosmos("context", "--executor", "local", identity=HUMAN, expect_ok=True).json()["agenda"]
    assert [t["title"] for t in agenda["overdue"]] == ["Segredo daqui"]


def test_contexto_respeita_o_orcamento(repo, cosmos):
    for n in range(12):
        cria(cosmos, "note", "create", "--title", f"Nota {n} " + "palavra " * 12)
    tudo = cosmos("context", identity=HUMAN, expect_ok=True).json()
    total = len(tudo["entities"])
    assert total >= 12 and "omitted" not in tudo
    curto = cosmos("context", "--budget", "500", identity=HUMAN, expect_ok=True).json()
    assert 0 < len(curto["entities"]) < total and curto["entities"][0]["title"].startswith("Nota 11")
    assert curto["omitted"]["entities"] == total - len(curto["entities"])
