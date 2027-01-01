#!/usr/bin/env python3
"""
Hook `PreToolUse` — a primeira das três camadas de enforcement (Integração §9.1).

Recebe o JSON do Claude Code em stdin e devolve a decisão em
`hookSpecificOutput.permissionDecision`. Saída 2 sempre bloqueia, mesmo que o
JSON diga o contrário — usamos as duas formas para não depender de uma só.

É o MESMO código que o worker chama em processo (`cosmos guard`): é isso que dá
sentido a "o worker nega as mesmas ações que o hook nega na nuvem" (AT-22). Um
hook que reimplementasse a regra divergiria do worker no primeiro ajuste.

O que falha nega: erro, demora ou resposta estranha viram recusa. O `hook.sh`, que
acha o Python, recusa se não houver nenhum (Integração §9).
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys


def decidir(negar: bool, motivo: str, perguntar: bool = False) -> None:
    saida = {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny" if negar else "ask" if perguntar else "allow",
        "permissionDecisionReason": motivo or "permitido pelo guard do cosmos",
    }}
    # ensure_ascii: o stdout do hook no Windows costuma ser cp1252; um caractere fora dele
    # derrubaria o print e o hook sairia com código 1 (não bloqueia) em vez de 2.
    print(json.dumps(saida))
    sys.exit(2 if negar else 0)


# Verbos com que os conectores nomeiam o que envia ou muda alguma coisa lá fora.
ENVIA_OU_MUDA = set("""accept add apply approve archive assign book cancel close comment commit copy
    create delete duplicate edit execute forward insert invite merge message modify move pay
    post publish purchase push react reject remove rename reply request resolve respond restore
    revoke run schedule send set share submit transfer trash update upload write""".split())


def conector(ferramenta: str) -> None:
    """Integração §9: enviar ou mudar algo por um conector pede o sim da pessoa."""
    nome = ferramenta.rsplit("__", 1)[-1]
    palavras = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", nome).lower().replace("-", "_").split("_")
    if palavras[0] not in ("get", "list", "search", "read", "fetch", "find") \
            and ENVIA_OU_MUDA & set(palavras):
        decidir(False, f"O conector vai enviar ou mudar algo fora do cérebro (`{nome}`). "
                "Confirme só se foi você quem pediu.", perguntar=True)
    sys.exit(0)             # sem decisão: vale a permissão da própria plataforma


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
        decidir(True, "a proteção não entendeu o pedido do Claude Code")

    cwd = pathlib.Path(evento.get("cwd") or ".")
    ferramenta = evento.get("tool_name", "")
    entrada = evento.get("tool_input") or {}
    if ferramenta.startswith("mcp__"):
        conector(ferramenta)
    cosmos = _cli(cwd)

    # Numa sessão do Claude Code quem escreve é o MODELO. O ator nunca é humano
    # aqui, mesmo que a credencial Git da máquina seja a do proprietário — é
    # exatamente essa confusão que a derivação de ator (§17.1) existe para evitar.
    ator = os.environ.get("COSMOS_ACTOR") or "cloud:claude-code"
    argv: list[str] = ["--actor", ator]
    if ferramenta in ("Bash", "PowerShell"):
        comando = entrada.get("command") or ""
        # A linha vai inteira: quebra de linha e aspas decidem onde cada comando termina.
        argv += ["--tool", ferramenta, "--ask", "--", comando]
    elif ferramenta in ("Write", "Edit", "NotebookEdit"):
        alvo = entrada.get("file_path") or entrada.get("path") or ""
        try:
            alvo = str(pathlib.Path(alvo).resolve().relative_to(cwd.resolve()))
        except Exception:
            pass
        argv += ["--resource", alvo, "--action", "write"]
    else:
        decidir(False, "ferramenta fora do escopo do guard")

    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, str(cosmos), "guard", *argv],
                       cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", 
                       timeout=int(os.environ.get("COSMOS_GUARD_TIMEOUT") or 30), env=env)
    if p.returncode != 0:
        decidir(True, (p.stderr or p.stdout).strip().splitlines()[-1]
                if (p.stderr or p.stdout).strip() else "negado pelo guard")
    try:
        pergunta = json.loads(p.stdout).get("ask", "")
    except (ValueError, AttributeError):
        decidir(True, "resposta do guard que o hook não entende")
    # "ask" abre a confirmação do próprio Claude Code, que o modelo não responde.
    decidir(False, pergunta, perguntar=bool(pergunta))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Qualquer saída diferente de 2 deixaria o comando seguir.
        decidir(True, f"a proteção falhou e, na dúvida, negou ({type(exc).__name__}). "
                      "Rode `cosmos health` num terminal")
