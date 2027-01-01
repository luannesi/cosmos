"""Operações Git — o único caminho de commit e sincronização de agentes (§21)."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Iterator


def git(repo: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p


def arquivos_modificados(repo: Path) -> list[str]:
    """Arquivo por arquivo; o renomeado aparece com o nome antigo e com o novo."""
    saida = git(repo, "status", "--porcelain", "-z", "--no-renames", "-uall").stdout
    return [item[3:] for item in saida.split("\0") if item]


def com_caminhos(repo: Path, rels: list[str], *args: str) -> subprocess.CompletedProcess:
    """Um comando do Git sobre uma lista de arquivos, sem limite de tamanho de linha."""
    return subprocess.run(["git", "--literal-pathspecs", *args, "--pathspec-from-file=-",
                           "--pathspec-file-nul"], cwd=repo, input="\0".join(rels),
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def linhas_novas(repo: Path, rels: list[str]) -> Iterator[tuple[str, int, str]]:
    """(arquivo, número, linha) do que está separado para o commit e ainda não existia."""
    quais, rel, n, no_trecho = set(rels), "", 0, False
    for l in git(repo, "-c", "core.quotepath=off", "diff", "--cached", "-U0", "--no-color", "--no-ext-diff",
                 "--no-textconv", "--no-renames").stdout.split("\n"):
        if l.startswith("diff --git "):
            no_trecho = False
        elif m := re.match(r"@@ -\S+ \+(\d+)", l):
            no_trecho, n = True, int(m[1])
        elif not no_trecho and l.startswith("+++ "):
            rel = l[4:].strip('"\t').removeprefix("b/")
        elif no_trecho and l.startswith("+"):
            if rel in quais:
                yield rel, n, l[1:]
            n += 1


def existem_em_head(repo: Path, rels: list[str]) -> set[str]:
    if not rels:
        return set()
    return set(rels) & set(git(repo, "ls-tree", "-r", "-z", "--name-only", "HEAD").stdout.split("\0"))


def pasta_interna(repo: Path) -> Path | None:
    """O `.git` desta pasta de trabalho."""
    interno = repo / ".git"
    if interno.is_file():           # `git worktree`: o `.git` é um ponteiro
        interno = repo / interno.read_text(encoding="utf-8").partition("gitdir:")[2].strip()
    return interno if interno.is_dir() else None


def arquivos(repo: Path, sufixo: str = "") -> Iterator[Path]:
    """Os arquivos da pasta, sem entrar em `.git`, que logo tem mais arquivos que o resto."""
    for pasta, subpastas, nomes in os.walk(repo):
        subpastas[:] = [s for s in subpastas if s != ".git"]
        for nome in nomes:
            if nome.endswith(sufixo) and nome != ".git":
                yield Path(pasta, nome)


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def trailers_de(mensagem: str) -> dict:
    achados = {}
    for linha in mensagem.splitlines():
        for chave in ("Actor", "Surface"):
            if linha.strip().startswith(f"{chave}:"):
                achados[chave] = linha.split(":", 1)[1].strip()
    return achados


def commits(repo: Path, limite: int | None = None) -> list[dict]:
    SEP = "\x1f"
    args = ["log", "-z", f"--format={SEP.join(['%H', '%ae', '%s', '%b'])}"]
    if limite:
        args += [f"-{limite}"]
    saida = []
    for bloco in git(repo, *args).stdout.split("\0"):
        if not bloco.strip():
            continue
        h, email, assunto, corpo = bloco.lstrip("\n").split(SEP, 3)
        saida.append({"hash": h, "email": email.lower(), "assunto": assunto,
                      "corpo": corpo, "trailers": trailers_de(corpo)})
    return saida


def arquivos_por_commit(repo: Path) -> dict[str, list[str]]:
    """O que cada commit mudou, do histórico inteiro, numa chamada só."""
    partes = git(repo, "log", "--cc", "--name-only", "-z", "--format=%x00%H").stdout.split("\0")
    saida: dict[str, list[str]] = {}
    atual: list[str] = []
    for anterior, parte in zip(partes, partes[1:]):
        if not anterior and re.fullmatch(r"[0-9a-f]{40,64}", parte):
            atual = saida[parte] = []
        elif parte.strip():
            atual.append(parte.removeprefix("\n"))
    return saida


def so_acrescentou(repo: Path, rel: str) -> set[str]:
    """
    Os commits em que `rel` só ganhou linhas no fim, lidos numa chamada só. O que não
    se reconhece de pronto, como uma união de ramos, fica de fora para quem chama conferir.
    """
    certos = set()
    for bloco in git(repo, "log", "-p", "-U1", "--no-color", "--no-ext-diff", "--no-textconv",
                     "--format=%x00%H", "--", rel).stdout.split("\0")[1:]:
        sha, _, diff = bloco.partition("\n")
        _, _, trechos = diff.partition("\n@@ ")
        linhas = trechos.splitlines()[1:]
        sinais = "".join(l[:1] or " " for l in linhas)
        if re.fullmatch(r" ?\++", sinais):
            certos.add(sha)
    return certos


def ramo_principal(repo: Path) -> str | None:
    """
    O ramo principal de `origin`. `origin/HEAD` só existe em clone comum; a sessão
    na nuvem costuma não ter, e aí quem responde é o próprio remoto.
    """
    ref = git(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD").stdout.strip()
    if ref:
        return ref.removeprefix("origin/")
    m = re.match(r"ref: refs/heads/(\S+)\tHEAD", git(repo, "ls-remote", "--symref", "origin", "HEAD").stdout)
    return m[1] if m else None


def repositorio_remoto(repo: Path) -> str:
    """`dono/nome` de `origin`, ou vazio."""
    m = re.search(r"([^/:\\]+/[^/:\\]+?)(?:\.git)?/?$", git(repo, "remote", "get-url", "origin").stdout.strip())
    return m[1] if m else ""


def ramo_remoto(repo: Path) -> str | None:
    """O ramo principal do remoto; sem ele, o ramo atual no remoto."""
    atual = git(repo, "branch", "--show-current").stdout.strip()
    for ref in (f"origin/{ramo_principal(repo)}", f"origin/{atual}"):
        if git(repo, "rev-parse", "--verify", "--quiet", ref).returncode == 0:
            return ref
    return None


def nao_mesclados(repo: Path) -> dict[str, set[int]]:
    """Arquivos em conflito e os estágios presentes (1 = base, 2 = nosso, 3 = deles)."""
    achados: dict[str, set[int]] = {}
    for linha in git(repo, "ls-files", "-u", "-z").stdout.split("\0"):
        if linha:
            meta, rel = linha.split("\t", 1)
            achados.setdefault(rel, set()).add(int(meta.split()[2]))
    return achados


def lados_do_conflito(repo: Path, rel: str) -> tuple[str, str]:
    """
    O arquivo inteiro como cada lado o deixaria, mantendo o que o Git já uniu.

    Parte dos estágios do índice, não dos marcadores: uma linha `=======` no
    texto da nota não pode ser confundida com separador de conflito.
    """
    with tempfile.TemporaryDirectory() as tmp:
        nomes = []
        for estagio in (2, 1, 3):
            p = Path(tmp) / str(estagio)
            p.write_text(git(repo, "show", f":{estagio}:{rel}").stdout,
                         encoding="utf-8", newline="\n")
            nomes.append(str(p))
        return tuple(git(repo, "merge-file", "-p", lado, *nomes).stdout
                     for lado in ("--ours", "--theirs"))


def versoes_do_conflito(repo: Path, rel: str) -> tuple[str, str, str]:
    """A versão em comum (vazia, se não houve), a nossa e a deles."""
    return tuple(git(repo, "show", f":{e}:{rel}").stdout for e in (1, 2, 3))


def mesmo_upgrade(repo: Path, rel: str) -> bool:
    """Duas máquinas fizeram o mesmo upgrade: só o horário difere."""
    lados = [[l for l in git(repo, "show", f":{e}:{rel}").stdout.splitlines()
              if not l.startswith("vendored_at:")] for e in (2, 3)]
    return bool(lados[0]) and lados[0] == lados[1]
