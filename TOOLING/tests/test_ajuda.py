"""`cosmos --help` mostra o que se usa no dia; o avançado continua a existir, numa linha só (Acervo §21.2)."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "TOOLING"))

from tools.cosmos import cli  # noqa: E402


def grupos() -> tuple[set[str], set[str], set[str]]:
    ap = cli.construir_parser()
    todos = set(next(a for a in ap._actions if isinstance(a, argparse._SubParsersAction)).choices)
    principal, _, avancado = ap.format_help().partition("avançado")
    return todos, set(re.findall(r"^    ([a-z]+)", principal, re.M)), set(re.findall(r"[a-z]+", avancado)) & todos


def test_todo_comando_aparece_num_grupo_e_so_num():
    todos, do_dia, avancados = grupos()
    assert do_dia | avancados == todos and not do_dia & avancados
    assert len(do_dia) < 40 and {"task", "note", "inbox", "panel", "sync"} <= do_dia
    assert {"trigger", "quota", "delegate", "model", "workflow", "episodic"} <= avancados


def test_o_que_os_guias_mandam_usar_nao_e_avancado():
    _, do_dia, _ = grupos()
    textos = [*RAIZ.glob("TOOLING/commands/*.md"), *RAIZ.glob("TOOLING/skills/*/SKILL.md"),
              *RAIZ.glob("GUIDES/*.md"), *RAIZ.glob("BOOTSTRAP/*.md"), RAIZ / "README.md"]
    citados = {c for p in textos for c in re.findall(r"(?:bin/|`)cosmos ([a-z]+)", p.read_text(encoding="utf-8"))}
    assert citados <= do_dia, citados - do_dia


def test_comando_avancado_explica_o_que_faz(capsys):
    for comando in ("quota", "trigger", "task"):
        try:
            cli.construir_parser().parse_args([comando, "--help"])
        except SystemExit:
            pass
        assert len(capsys.readouterr().out.split("\n\n")) >= 3, comando
