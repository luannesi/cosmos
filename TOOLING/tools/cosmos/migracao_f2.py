"""
Migração para o formato 2, congelada (Acervo §18.1).

Só usa a biblioteca padrão e o PyYAML: é uma cópia das regras como eram quando ela
foi publicada. Se usasse as do kit, um cérebro antigo migraria de um jeito a cada
versão, sem ninguém ter mexido na migração. Não edite: o conserto é a migração
seguinte. `tests/test_migracao_congelada.py` guarda o resultado esperado.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import yaml

_PREFIXOS = ("PRJ", "TSK", "DEC", "SRC", "APV", "AUT", "HND", "RUN", "SES", "DOC", "MTG", "RSK", "MS",
             "DLV", "DEP", "DL", "EVT", "INB", "TEC", "NTE", "PER", "HAB")
_COM_TITULO = {"project", "task", "decision", "source", "document", "meeting", "risk", "milestone",
               "deliverable", "dependency", "deadline", "inbox", "tec", "note", "person", "habit"}
_NOME = re.compile(r"^((" + "|".join(_PREFIXOS) + r")-\d{8}-[A-HJ-NP-Z2-9]{6})(?:--.*)?\.md$")
_CABECALHO = re.compile(r"\ufeff?---[ \t]*\n(.*?)^---[ \t]*(?=\n|\Z)(.*)", re.S | re.M)


def _entidades(repo: Path) -> list[Path]:
    return sorted(p for p in repo.rglob("*.md") if ".git" not in p.parts and _NOME.match(p.name))


def _id(path: Path) -> str:
    return _NOME.match(path.name)[1]


def _titulo(titulo: str) -> str:
    ascii_ = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")
    if len(s) > 50:
        s = s[:51]
        s = s[:s.rindex("-")] if "-" in s else s[:50]
    return s


def _nome_base(fm: dict) -> str:
    sensivel = str(fm.get("sensitive") or "").lower() in ("true", "yes") or fm.get("privacy") == "local_only"
    titulo = "" if fm.get("type") not in _COM_TITULO or sensivel else _titulo(str(fm.get("title") or ""))
    return f"{fm['id']}--{titulo}" if titulo else str(fm["id"])


def _renomear(path: Path, base: str) -> None:
    alvo = path.with_name(f"{base}.md")
    if alvo != path and not alvo.exists():
        path.rename(alvo)


def _completar(fm: dict) -> bool:
    versao = tuple(int(x) if x.isdigit() else 0 for x in str(fm.get("schema_version") or "0").split("."))
    if versao >= (1, 0):
        return False
    for campo, padrao in (("authority", "active"), ("valid_from", ""), ("valid_to", "")):
        fm.setdefault(campo, padrao)
    for campo in ("relations", "conflicts"):
        fm.setdefault(campo, [])
    fm["schema_version"] = "1.0"
    return True


def aplicar(repo: Path) -> None:
    # As pastas de projeto antigas ficam: uma máquina ainda no formato 1 pode
    # estar criando tarefas nelas, e mover a pasta travaria o sync dela.
    for path in _entidades(repo):
        try:
            partes = _CABECALHO.match(path.read_text(encoding="utf-8"))
            fm = yaml.safe_load(partes[1]) or {}
            fm.get("id")
        except Exception:
            continue            # ilegível: o validador acusa, a migração não toca
        renomeia = path.stem == fm.get("id") and path.stem != _nome_base(fm)
        if _completar(fm):
            bloco = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, default_flow_style=False)
            path.write_text(f"---\n{bloco}---{partes[2]}", encoding="utf-8", newline="\n")
        if renomeia:
            _renomear(path, _nome_base(fm))


def voltar(repo: Path) -> None:
    for path in _entidades(repo):
        _renomear(path, _id(path))
