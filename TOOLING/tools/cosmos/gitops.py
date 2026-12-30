"""Operações Git — o único caminho de commit e sincronização de agentes (§21)."""
from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path


def git(repo: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p


def arquivos_modificados(repo: Path) -> list[str]:
    saida = git(repo, "status", "--porcelain").stdout
    rels = []
    for linha in saida.splitlines():
        if not linha.strip():
            continue
        caminho = linha[3:].strip()
        if " -> " in caminho:
            caminho = caminho.split(" -> ", 1)[1]
        rels.append(caminho.strip('"'))
    return rels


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
    SEP, FIM = "\x1f", "\x1e"
    fmt = SEP.join(["%H", "%ae", "%s", "%b"]) + FIM
    args = ["log", f"--format={fmt}"]
    if limite:
        args += [f"-{limite}"]
    bruto = git(repo, *args).stdout
    saida = []
    for bloco in bruto.split(FIM):
        if not bloco.strip():
            continue
        h, email, assunto, corpo = bloco.lstrip("\n").split(SEP)
        saida.append({"hash": h, "email": email.lower(), "assunto": assunto,
                      "corpo": corpo, "trailers": trailers_de(corpo)})
    return saida


def arquivos_do_commit(repo: Path, sha: str) -> list[str]:
    return [l for l in git(repo, "show", "--name-only", "--format=", sha)
            .stdout.splitlines() if l.strip()]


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
