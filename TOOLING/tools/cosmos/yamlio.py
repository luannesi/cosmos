"""
Leitura e escrita de entidades (Acervo §7.1): Markdown com frontmatter YAML.

O frontmatter é YAML puro entre duas linhas que têm só `---`. Três hifens no meio
de uma linha, como num título, são texto.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

# O leitor em C faz o mesmo que o em Python, umas oito vezes mais rápido. Nem toda
# instalação do PyYAML o traz.
_LEITOR = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def _yaml(texto: str):
    return yaml.load(texto, Loader=_LEITOR)

# O primeiro grupo é o YAML; o segundo, tudo o que vem depois do fechamento.
_FRONTMATTER = re.compile(r"\ufeff?---[ \t]*\n(.*?)^---[ \t]*(?=\n|\Z)(.*)", re.S | re.M)


def _separar(texto: str) -> tuple[str, str]:
    m = _FRONTMATTER.match(texto)
    if not m:
        raise ValueError("o arquivo não começa com um cabeçalho entre duas linhas `---` (§7.1)")
    return m[1], m[2]


def ler(path: Path) -> tuple[dict, str]:
    return partir(path.read_text(encoding="utf-8"))


def escrever(path: Path, fm: dict, corpo: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    bloco = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, default_flow_style=False)
    corpo = corpo.rstrip("\n")
    # Recuado, para as ferramentas de um cérebro ainda não atualizado.
    corpo = "\n".join("  " + l if l.strip() == "---" else l for l in corpo.splitlines())
    texto = f"---\n{bloco}---\n{corpo}\n" if corpo else f"---\n{bloco}---\n"
    path.write_text(texto, encoding="utf-8", newline="\n")


def ler_yaml(path: Path):
    if not path.exists():
        return None
    return _yaml(path.read_text(encoding="utf-8"))


def escrever_yaml(path: Path, dados) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(dados, allow_unicode=True, sort_keys=False),
                    encoding="utf-8", newline="\n")


def ler_texto(texto: str) -> dict:
    """Frontmatter a partir de texto em memória (usado na resolução de conflito)."""
    return partir(texto)[0]


def partir(texto: str) -> tuple[dict, str]:
    """Frontmatter e corpo a partir de texto em memória."""
    bloco, corpo = _separar(texto)
    fm = _yaml(bloco) or {}
    if not isinstance(fm, dict):
        raise ValueError("o cabeçalho não é uma lista de campos (§7.1)")
    return fm, corpo.lstrip("\n")


def regravar_frontmatter(path: Path, fm: dict) -> None:
    """Troca só o frontmatter; o corpo fica exatamente como estava."""
    _, resto = _separar(path.read_text(encoding="utf-8"))
    bloco = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, default_flow_style=False)
    path.write_text(f"---\n{bloco}---{resto}", encoding="utf-8", newline="\n")
