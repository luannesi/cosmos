"""Lançador portátil de bin/cosmos, e allowlist do guard para `bin/...`."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from tools.cosmos.guarda import avaliar_comando


@pytest.mark.parametrize("cmd,permitido", [
    ("cosmos note list", True),
    ("bin/cosmos note list", True),
    ("./bin/cosmos status", True),
    ("bin/cosmos.cmd validate", True),
    ("python bin/cosmos note list", False),
    ("python -c print(1)", False),
    ("git commit -m x", False),
    ("bin/ls", False),
    ("bin/cosmosx", False),
    ("rm -rf x", False),
])
def test_guard_aceita_bin_cosmos_e_nega_o_resto(cmd, permitido):
    assert avaliar_comando(cmd.split())[0] is permitido


@pytest.mark.parametrize("nome", ["cosmos", "cosmos-worker"])
def test_wrapper_continua_valido_em_python(nome):
    p = subprocess.run([sys.executable, str(RAIZ / "bin" / nome), "--help"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert p.returncode == 0 and "usage" in p.stdout.lower()


@pytest.mark.skipif(shutil.which("sh") is None, reason="sh não disponível")
@pytest.mark.parametrize("nome", ["cosmos", "cosmos-worker"])
def test_wrapper_executa_direto_pelo_shell(nome):
    """No Windows com Git Bash, `python3` costuma ser o stub da Store: o lançador cai para `python`/`py`."""
    p = subprocess.run(["sh", str(RAIZ / "bin" / nome), "--help"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert p.returncode == 0 and "usage" in p.stdout.lower(), p.stderr


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("sh") is None, reason="precisa de sh POSIX")
def test_wrapper_prefere_o_python_com_as_dependencias(tmp_path):
    """Com mais de um Python na máquina, vale o que tem as bibliotecas do kit, não o primeiro."""
    (tmp_path / "python3").write_text('#!/bin/sh\n[ "$2" = "import yaml" ] && exit 1\necho errado\n')
    (tmp_path / "python").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    for f in ("python3", "python"):
        (tmp_path / f).chmod(0o755)
    p = subprocess.run([shutil.which("sh"), str(RAIZ / "bin" / "cosmos"), "--help"],
                       capture_output=True, text=True, encoding="utf-8",
                       env={"PATH": f"{tmp_path}:/usr/bin:/bin"})
    assert p.returncode == 0 and "usage" in p.stdout.lower(), p.stdout + p.stderr
