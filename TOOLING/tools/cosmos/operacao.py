"""
A gravação de um comando (Acervo §17.1): só o que ele mudou, tudo ou nada, e um
comando de cada vez.

A pasta é da pessoa também: ela pode estar com uma nota aberta no editor. Por isso o
comando anota o que já estava pendente quando começou, grava só o que mudou depois
disso e, se não conseguir gravar, devolve a pasta a como a encontrou.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from . import gitops
from .repo import ErroCosmos

ESPERA = 60                     # segundos até desistir de quem está gravando
GUARDA_ATE = 5 * 1024 * 1024    # pendência maior que isto é conferida, mas não copiada
_HERDADA = "COSMOS_GRAVANDO"    # um comando que outro comando abriu usa a vez dele

_ativa: "Operacao | None" = None


def ativa(repo: Path) -> "Operacao | None":
    return _ativa if _ativa and _ativa.repo == repo.resolve() else None


def _travar(fh) -> bool:
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


class Operacao:
    """`with Operacao(repo):` em volta do que grava. Dentro de outra, não faz nada."""

    def __init__(self, repo: Path, devolver: bool = True):
        self.repo, self._devolver = repo.resolve(), devolver
        self._trava, self._dentro_de_outra = None, False
        self.pendentes: dict[str, tuple] = {}
        self._levadas: dict[str, tuple] = {}        # pendências que entraram num commit desta operação
        self.aceita_segredo = False                 # a pessoa disse que não é segredo (§17.7)
        self.eventos = ""                           # eventos que esperavam e vieram para o ledger

    def __enter__(self) -> "Operacao":
        global _ativa
        if _ativa:
            self._dentro_de_outra = True
            return _ativa
        self._esperar_a_vez()
        self.pendentes = {rel: self._foto(rel) for rel in gitops.arquivos_modificados(self.repo)}
        _ativa = self
        return self

    def __exit__(self, tipo, exc, tb) -> None:
        global _ativa
        if self._dentro_de_outra:
            return
        try:
            if tipo and self._devolver:
                self._voltar()
        finally:
            _ativa = None
            if self._trava:
                os.environ.pop(_HERDADA, None)
                self._trava.close()         # fechar solta a trava, e o sistema a solta se o processo morrer

    # ------------------------------------------------------------------ a vez

    def _esperar_a_vez(self) -> None:
        interna = gitops.pasta_interna(self.repo)
        if not interna or os.environ.get(_HERDADA) == str(self.repo):
            return
        fh = (interna / "cosmos.lock").open("a+b")
        limite = time.monotonic() + ESPERA
        while not _travar(fh):
            if time.monotonic() > limite:
                fh.close()
                raise ErroCosmos(f"outro comando do cosmos está gravando há mais de {ESPERA} "
                                 "segundos; tente de novo quando ele terminar", "integrity")
            time.sleep(0.05)
        self._trava = fh
        os.environ[_HERDADA] = str(self.repo)

    # --------------------------------------------------------------- o que mudou

    def _foto(self, rel: str) -> tuple:
        """(tamanho, data, conteúdo). O conteúdo de arquivo grande não é guardado."""
        p = self.repo / rel
        try:
            s = p.lstat()
            return (s.st_size, s.st_mtime_ns,
                    p.read_bytes() if s.st_size <= GUARDA_ATE and not p.is_symlink() else None)
        except OSError:
            return ()                       # apagado, ou uma pasta

    def _mudou(self, rel: str) -> bool:
        antes, agora = self.pendentes[rel], self._foto(rel)
        if antes and agora and antes[2] is not None:
            return antes[2] != agora[2]
        return antes[:2] != agora[:2]

    def mudados(self) -> list[str]:
        return [rel for rel in gitops.arquivos_modificados(self.repo)
                if rel not in self.pendentes or self._mudou(rel)]

    # ------------------------------------------------------------ gravar e voltar

    def gravou(self, rels: list[str]) -> None:
        self._levadas.update({r: self.pendentes.pop(r) for r in rels if r in self.pendentes})
        self.eventos = ""

    def descartar_commit(self, anterior: str) -> None:
        """Desfaz o commit desta operação; o que a pessoa tinha pendente continua pendente."""
        gitops.git(self.repo, "reset", "-q", "--keep", anterior, check=True)
        for rel, foto in self._levadas.items():
            self._repor(rel, foto)
        self.pendentes.update(self._levadas)
        self._levadas = {}

    def _repor(self, rel: str, foto: tuple) -> None:
        p = self.repo / rel
        if not foto:
            p.unlink(missing_ok=True)
        elif foto[2] is not None:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(foto[2])

    def _voltar(self) -> None:
        mudados = self.mudados()
        if mudados:
            gitops.com_caminhos(self.repo, mudados, "reset", "-q")
        for rel in mudados:
            if rel in self.pendentes:
                self._repor(rel, self.pendentes[rel])
        novos = [r for r in mudados if r not in self.pendentes]
        no_git = gitops.existem_em_head(self.repo, novos)
        if no_git:
            gitops.com_caminhos(self.repo, sorted(no_git), "checkout", "-q", "HEAD")
        for rel in set(novos) - no_git:
            p = self.repo / rel
            p.unlink(missing_ok=True)
            # A pasta criada com ele some; as de primeiro nível são do cérebro.
            while p.parent.parent != self.repo and p.parent != self.repo and not any(p.parent.iterdir()):
                p = p.parent
                p.rmdir()
        if self.eventos:
            espera = gitops.pasta_interna(self.repo) / "cosmos-eventos.jsonl"
            with espera.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(self.eventos)
