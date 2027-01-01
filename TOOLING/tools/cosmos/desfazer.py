"""
`cosmos undo` (Acervo §18.2): devolve itens ao que eram antes de um commit.

Não reescreve histórico: é uma gravação nova, com o próprio evento. Só alcança
itens, e só os que ninguém mudou desde então. Os estados de projeto e de área
são derivados, então quem chama os refaz em vez de restaurá-los.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import entidades, gitops, ids, yamlio
from .repo import ErroCosmos, eh_protegido

_SHA = re.compile(r"[0-9a-f]{7,64}")


def _mudancas(repo: Path, sha: str) -> dict[str, str]:
    """Caminho -> `A` (nasceu), `M` (mudou) ou `D` (saiu dali), só do que é item."""
    if not _SHA.fullmatch(sha) or gitops.git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode:
        raise ErroCosmos(f"`{sha}` não é um commit deste cérebro", "reference")
    if gitops.git(repo, "merge-base", "--is-ancestor", sha, "HEAD").returncode:
        raise ErroCosmos(f"`{sha}` não faz parte do histórico atual", "reference")
    pais = gitops.git(repo, "rev-list", "--parents", "-n", "1", sha).stdout.split()[1:]
    if len(pais) != 1:
        raise ErroCosmos("só dá para desfazer uma mudança de item, não a criação do cérebro "
                         "nem uma união de versões", "semantic")
    partes = gitops.git(repo, "diff-tree", "-r", "-z", "--no-renames", "--no-commit-id",
                        "--name-status", sha).stdout.split("\0")
    achadas = {}
    for situacao, rel in zip(partes[::2], partes[1::2]):
        nome = rel.rsplit("/", 1)[-1]
        if rel == "audit/events.jsonl" or (nome == "state.md" and rel.startswith(("projects/", "areas/"))):
            continue
        eid = ids.id_do_nome(nome)
        # A execução encerrada junto com a tarefa volta com ela; a reservada, não.
        execucao = eid and ids.tipo_de(eid) == "run" and situacao == "M"
        if not eid or eh_protegido(rel) or (rel.startswith("runtime/") and not execucao):
            raise ErroCosmos(f"`{rel}` não é um item que se desfaça por aqui", "policy")
        achadas[rel] = situacao
    if not achadas:
        raise ErroCosmos(f"`{sha[:12]}` não mudou nenhum item", "semantic")
    return achadas


def desfazer(repo: Path, shas: list[str], confere) -> tuple[list[dict], list[dict]]:
    """
    Restaura os itens dos commits, do último informado para o primeiro. Confere
    tudo antes de tocar em qualquer arquivo. `confere(atual, volta)` recebe os dois
    cabeçalhos e pode recusar. Devolve os cabeçalhos de antes e os de depois.
    """
    passos: list[tuple[str, str, str]] = []
    volta_a: dict[str, str] = {}            # o commit cujo pai é o estado final do arquivo
    for sha in reversed(shas):
        for rel, situacao in _mudancas(repo, sha).items():
            if rel not in volta_a and gitops.git(repo, "diff", "--quiet", sha, "--", rel).returncode:
                raise ErroCosmos(f"`{ids.id_do_nome(Path(rel).name)}` mudou depois disso; "
                                 "corrija o item em vez de desfazer", "semantic")
            volta_a[rel] = sha
            passos.append((sha, situacao, rel))
    final = {rel: situacao for _, situacao, rel in passos}
    restam = {ids.id_do_nome(Path(r).name) for r, s in final.items() if s != "A"}
    saem = {ids.id_do_nome(Path(r).name) for r in final} - restam

    antes, depois = [], []
    for rel in final:
        if (repo / rel).exists():
            antes.append(yamlio.ler(repo / rel)[0])
    for rel, situacao in final.items():
        if situacao != "A":
            depois.append(yamlio.ler_texto(gitops.git(repo, "show", f"{volta_a[rel]}^:{rel}").stdout))
    atuais = {fm["id"]: fm for fm in antes}
    for fm in depois:
        confere(atuais.get(fm["id"], {}), fm)
    if saem:
        for p in entidades.todas(repo):
            if ids.id_do_nome(p.name) in saem | restam:
                continue
            texto = p.read_text(encoding="utf-8")
            if usado := next((eid for eid in saem if eid in texto), None):
                raise ErroCosmos(f"`{usado}` já é usado por `{ids.id_do_nome(p.name)}`; "
                                 "arquive o item em vez de desfazer", "semantic")

    for sha, situacao, rel in passos:
        if situacao == "A":
            (repo / rel).unlink()
        else:
            gitops.git(repo, "checkout", "-q", f"{sha}^", "--", rel, check=True)
    for eid in saem:                        # projeto que não existe mais leva o estado dele
        if ids.tipo_de(eid) == "project":
            for estado in (repo / "projects").glob(f"{eid}*/state.md"):
                estado.unlink()
                if not any(estado.parent.iterdir()):
                    estado.parent.rmdir()
    return antes, depois
