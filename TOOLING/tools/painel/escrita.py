"""
O que o painel grava, sempre pela CLI do próprio cérebro: mesmas regras, mesmo
registro e mesmo histórico de quem usa o terminal ou o Claude.

A página pede uma ação pelo nome, nunca um comando. Cada ação devolve um recibo,
que vale para um só desfazer (`cosmos undo`).
"""
from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import threading
from pathlib import Path

from ..cosmos import gitops, ids, repeticao
from .leitura import Leitor

acervo = Path(__file__).resolve().parents[2] / "bin" / "cosmos"
CAMPOS = {"situacao": "--field=status=", "prazo": "--due-date=", "prioridade": "--priority=", "area": "--area=",
          "repete": "--repeat="}
PRIORIDADES = ("critical", "high", "normal", "low")
DESTINOS = ("task", "note", "source", "archive")
MAX_TITULO = 200


class Recusa(Exception):
    def __init__(self, codigo: int, mensagem: str):
        super().__init__(mensagem)
        self.codigo = codigo


def rodar(repo: Path, *args: str) -> dict:
    # Sem terminal, um pedido de senha do Git ficaria esperando para sempre.
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "GIT_TERMINAL_PROMPT": "0"}
    try:
        p = subprocess.run([sys.executable, str(acervo), *args], cwd=repo, env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=90)
    except subprocess.TimeoutExpired:
        raise Recusa(500, "a gravação demorou demais; confira o item antes de tentar de novo")
    if p.returncode != 0:
        linhas = p.stderr.strip().splitlines()
        # A CLI escreve `[categoria] motivo`; a categoria não ajuda quem está na página.
        raise Recusa(409, linhas[-1].split("] ", 1)[-1].replace("`", "") if linhas else "o cosmos não gravou")
    return json.loads(p.stdout)


def capturar(repo: Path, texto: str) -> str:
    return rodar(repo, "inbox", "add", f"--text={texto}")["id"]


class Escritor:
    def __init__(self, repo: Path, leitor: Leitor | None = None, trava: threading.Lock | None = None):
        self.repo = repo
        self.leitor = leitor or Leitor(repo)
        self.trava = trava or threading.Lock()       # uma gravação por vez: cada uma é um commit
        self._recibos: dict[str, list[str]] = {}

    def capturar(self, texto: str) -> str:
        with self.trava:
            return capturar(self.repo, texto)

    def criar_tarefa(self, texto: str, prazo: str = "") -> str:
        """A primeira linha é o título; texto com mais do que ela vai inteiro para o corpo."""
        titulo = texto.splitlines()[0].strip()
        if len(titulo) > MAX_TITULO:
            titulo = titulo[:MAX_TITULO - 1].rstrip() + "…"
        args = ["task", "create", f"--title={titulo}", *([f"--due-date={prazo}"] if prazo else []),
                *([f"--body={texto}"] if texto != titulo else [])]
        with self.trava:
            return rodar(self.repo, *args)["id"]

    def cerebro(self, acao: str) -> None:
        """O que vale para o cérebro inteiro, e não para um item."""
        with self.trava:
            if acao == "gravar":
                rodar(self.repo, "commit", "--message=grava edições feitas fora do painel")
            elif acao == "sincronizar":
                feito = rodar(self.repo, "sync")
                if not feito.get("synced") or not feito.get("pushed"):
                    raise Recusa(409, str(feito.get("reason") or feito.get("push_reason") or "nada foi publicado"))
            else:
                raise Recusa(400, "pedido inválido")

    def agir(self, eid: str, acao: str, dados: dict) -> str:
        """Faz a ação e devolve o recibo que a desfaz."""
        it = self.leitor.item(eid)
        if not it:
            raise Recusa(404, "este item não existe mais")
        passos = self._passos(it, acao, dados)
        with self.trava:
            # O que foi escrito num editor vai num commit próprio: desfazer não o leva junto.
            if gitops.git(self.repo, "status", "--porcelain").stdout.strip():
                rodar(self.repo, "commit", "--message=grava edições feitas fora do painel")
            antes = gitops.head(self.repo)
            alvos = {eid}
            for args in passos:
                alvos.add(rodar(self.repo, *args).get("id", eid))
            feitos = [c.partition(" ") for c in gitops.git(
                self.repo, "log", "--reverse", "--format=%H %s", f"{antes}..HEAD").stdout.splitlines()]
            # Outro programa pode ter gravado no meio: só entra no recibo o que fala destes itens.
            recibo = secrets.token_hex(8)
            self._recibos[recibo] = [sha for sha, _, assunto in feitos if any(a in assunto for a in alvos)]
        return recibo

    def desfazer(self, recibo) -> None:
        with self.trava:
            commits = self._recibos.pop(recibo, None) if isinstance(recibo, str) else None
            if commits is None:
                raise Recusa(404, "não há mais o que desfazer aqui")
            if commits:
                rodar(self.repo, "undo", *commits)

    # ------------------------------------------------------------------ ações

    def _passos(self, it: dict, acao: str, dados: dict) -> list[list[str]]:
        """A ação em comandos do cosmos. Texto livre vai com `=`, para nunca virar opção."""
        eid, tipo = it["id"], it["tipo"]
        for v in dados.values():
            if not isinstance(v, str):
                raise Recusa(400, "pedido inválido")
        if acao == "concluir" and tipo == "task":
            return [["task", "done", eid]]
        if acao == "registrar" and tipo == "habit":
            return [["habit", "log", eid]]
        if acao in ("aceitar", "recusar") and tipo == "run":
            if set(dados) != {"numeros"} or not re.fullmatch(r"\d{1,2}(,\d{1,2})*", dados["numeros"]):
                raise Recusa(400, "pedido inválido")
            return [["run", "accept" if acao == "aceitar" else "decline", eid, *dados["numeros"].split(",")]]
        if acao == "mudar" and tipo in ids.PREFIXOS and not it["caminho"].startswith("runtime/"):
            campos = self._campos(dados)
            if tipo == "task" and dados == {"situacao": "done"}:
                return [["task", "done", eid]]          # solta a reserva e encerra a execução
            if it["situacao"] == "blocked" and "situacao" in dados:
                campos.append("--field=blocked_reason=")
            return [[tipo, "update", eid, *campos]]
        if acao == "triar" and tipo == "inbox":
            return self._triagem(it, dados)
        raise Recusa(400, "esta ação não vale para este item")

    @staticmethod
    def _campos(dados: dict) -> list[str]:
        if not dados or set(dados) - set(CAMPOS) or dados.get("prioridade", "normal") not in PRIORIDADES:
            raise Recusa(400, "pedido inválido")
        if dados.get("repete") and dados["repete"] not in repeticao.PERIODOS:
            raise Recusa(400, "pedido inválido")
        return [CAMPOS[k] + v for k, v in dados.items()]

    def _triagem(self, it: dict, dados: dict) -> list[list[str]]:
        destino, titulo = dados.get("destino"), dados.get("titulo", "").strip()
        if destino not in DESTINOS:
            raise Recusa(400, "escolha para onde vai a captura")
        arquivar = ["inbox", "update", it["id"], "--field=status=archived"]
        if destino == "archive":
            return [arquivar]
        if not titulo or len(titulo) > MAX_TITULO:
            raise Recusa(400, f"dê um título de até {MAX_TITULO} caracteres")
        campos = {k: dados[k] for k in ("area", *(["prazo"] if destino == "task" else [])) if dados.get(k)}
        criar = [destino, "create", f"--title={titulo}", f"--source-refs={it['id']}",
                 *(self._campos(campos) if campos else [])]
        if it["corpo"].strip() != titulo:       # o texto da captura vai inteiro para o item novo
            criar.append(f"--body={it['corpo'].strip()}")
        if it["local"]:
            criar.append("--privacy=local_only")
        return [criar, arquivar]
