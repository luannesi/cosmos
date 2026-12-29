#!/usr/bin/env python3
"""Hook `SessionEnd` — encerramento; HND se houver trabalho aberto (Runtime §30)."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys


def _cli(cwd: pathlib.Path) -> pathlib.Path:
    """
    A CLI vem do REPOSITÓRIO, não da árvore do hook.

    O repositório vendoriza `tools/` e `bin/` por tag (Integração §4.3): é o código
    que ele declara que tem de rodar, e é isso que `cosmos health` verifica.
    """
    for cand in (cwd / "bin" / "cosmos",
                 pathlib.Path(__file__).resolve().parents[2] / "bin" / "cosmos"):
        if cand.exists():
            return cand
    return cwd / "bin" / "cosmos"


def main() -> None:
    try:
        evento = json.load(sys.stdin)
    except Exception:
        evento = {}
    cwd = pathlib.Path(evento.get("cwd") or ".")
    subprocess.run([sys.executable, str(_cli(cwd)), "session", "close"],
                   cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    sys.exit(0)


if __name__ == "__main__":
    main()
