"""
Arquivos que não são Markdown: o PDF, a foto, a planilha (Acervo §8.8).

Um arquivo largado numa pasta não tem título nem data, e nada o acha. O registro é um
`document` ou `source` com o campo `file`; citar o nome dele numa nota também vale.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from . import gitops
from .repo import ErroCosmos

# Pastas do sistema, onde arquivo que não é Markdown é o esperado.
_DO_SISTEMA = {"tools", "bin", "metadata", "reports", "indexes", "graph", "audit", "runtime", "workflows",
               "node_modules"}
_DO_COMPUTADOR = {"thumbs.db", "desktop.ini"}


def conferir(repo: Path, valor: str) -> str:
    """O caminho dentro do cérebro, com `/`, de um arquivo que existe."""
    if not valor:
        return valor
    p = Path(valor)
    try:
        rel = (p if p.is_absolute() else repo / p).resolve().relative_to(repo.resolve())
    except ValueError:
        raise ErroCosmos(f"`{valor}` está fora do cérebro: copie para `resources/` e aponte para a cópia",
                         "reference")
    if not (repo / rel).is_file():
        raise ErroCosmos(f"o arquivo `{rel.as_posix()}` não existe no cérebro", "reference")
    return rel.as_posix()


def soltos(repo: Path, itens: list[tuple[dict, str]]) -> list[str]:
    """Os que nenhum item registra nem cita. `itens`: cabeçalho e corpo já lidos."""
    rels = []
    for p in gitops.arquivos(repo):
        partes = p.relative_to(repo).parts
        if (len(partes) > 1 and partes[0] not in _DO_SISTEMA and p.suffix.lower() != ".md"
                and not any(x.startswith(".") for x in partes) and p.name.lower() not in _DO_COMPUTADOR):
            rels.append("/".join(partes))
    if not rels:
        return []
    registrados = {str(fm.get("file") or "") for fm, _ in itens}
    textos = "\n".join(corpo for _, corpo in itens)
    return sorted(r for r in rels if r not in registrados
                  and not any(n in textos for n in {r.rsplit("/", 1)[-1], quote(r.rsplit("/", 1)[-1])}))
