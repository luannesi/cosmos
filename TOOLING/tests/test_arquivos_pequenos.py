"""Cada arquivo do kit trata de um assunto: o que cresce demais é dividido, não continuado."""
from pathlib import Path

FERRAMENTAS = Path(__file__).resolve().parents[1] / "tools"
LIMITE = 950


def test_nenhum_arquivo_python_passa_do_limite():
    grandes = {p.relative_to(FERRAMENTAS).as_posix(): n for p in FERRAMENTAS.rglob("*.py")
               if (n := len(p.read_text(encoding="utf-8").splitlines())) > LIMITE}
    assert not grandes, f"divida por assunto: {grandes}"
