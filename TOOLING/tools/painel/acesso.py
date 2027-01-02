"""
Quem pode abrir o painel de fora do computador (Acervo §21.3).

O computador dá um código que vale uma vez, por cinco minutos. O aparelho que o
apresenta recebe uma chave só dele, que a pessoa retira quando quiser. Tudo fica
dentro do `.git`, fora do histórico: é desta máquina, e não do cérebro. Da chave, só
o resumo criptográfico vai para o disco.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

from .escrita import Recusa

CODIGO_VALE = 5 * 60
ERROS = 5
SEM_USO = 90 * 86400
DIA = 86400
_NOME = re.compile(r"(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]([a-z0-9-]{0,61}[a-z0-9])?")


def conferir_nome(texto: str) -> str:
    """O nome do computador na rede privada, como `meu-pc.rede.ts.net`."""
    nome = re.sub(r"^https://", "", texto.strip().lower()).rstrip("/")
    if not _NOME.fullmatch(nome):
        raise ValueError(f"`{texto}` não é o nome de um computador na rede privada; "
                         "ele se parece com meu-pc.rede.ts.net")
    return nome


def _resumo(chave: str) -> str:
    return hashlib.sha256(chave.encode()).hexdigest()


class Acesso:
    def __init__(self, arquivo: Path, relogio=time.time):
        self.arquivo, self.relogio = arquivo, relogio
        self._trava = threading.RLock()
        self._codigo, self._ate, self._erros = "", 0.0, 0
        self._nome, self._aparelhos = self._ler()

    def _ler(self) -> tuple[str, list[dict]]:
        try:
            dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
            return str(dados.get("nome") or ""), [
                {"id": str(a["id"]), "nome": str(a["nome"]), "chave": str(a["chave"]),
                 "criado": float(a["criado"]), "visto": float(a["visto"])} for a in dados.get("aparelhos", [])]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return "", []           # ilegível: ninguém está autorizado, e parear de novo resolve

    def _gravar(self) -> None:
        novo = self.arquivo.with_name(self.arquivo.name + ".novo")
        fd = os.open(novo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"nome": self._nome, "aparelhos": self._aparelhos}, fh, ensure_ascii=False)
        os.replace(novo, self.arquivo)

    @property
    def nome(self) -> str:
        return self._nome

    @nome.setter
    def nome(self, valor: str) -> None:
        with self._trava:
            if valor != self._nome:
                self._nome = valor
                self._gravar()

    def gerar_codigo(self) -> str:
        with self._trava:
            self._codigo = f"{secrets.randbelow(10 ** 8):08}"
            self._ate, self._erros = self.relogio() + CODIGO_VALE, 0
            return self._codigo

    def entrar(self, codigo: str, nome: str) -> str:
        """Troca o código por uma chave. Errar cinco vezes derruba o código."""
        with self._trava:
            certo = (bool(self._codigo) and self.relogio() < self._ate
                     and hmac.compare_digest(codigo.encode(), self._codigo.encode()))
            if not certo:
                self._erros += 1
                if self._erros >= ERROS:
                    self._codigo = ""
                raise Recusa(403, "este código não vale; gere outro no computador")
            self._codigo = ""
            chave, agora = secrets.token_urlsafe(32), self.relogio()
            self._aparelhos.append({"id": secrets.token_hex(4), "nome": " ".join(nome.split())[:40] or "Aparelho",
                                    "chave": _resumo(chave), "criado": agora, "visto": agora})
            self._gravar()
            return chave

    def quem(self, chave: str) -> dict | None:
        """O aparelho desta chave, ou None. Usar renova o prazo de noventa dias."""
        with self._trava:
            agora = self.relogio()
            em_uso = [a for a in self._aparelhos if agora - a["visto"] < SEM_USO]
            if len(em_uso) != len(self._aparelhos):
                self._aparelhos = em_uso
                self._gravar()
            resumo = _resumo(chave)
            achado = next((a for a in em_uso if hmac.compare_digest(a["chave"], resumo)), None) if chave else None
            if achado and agora - achado["visto"] > DIA:
                achado["visto"] = agora
                self._gravar()
            return achado

    def aparelhos(self) -> list[dict]:
        with self._trava:
            self.quem("")
            return [{k: a[k] for k in ("id", "nome", "criado", "visto")} for a in self._aparelhos]

    def retirar(self, aparelho: str) -> None:
        with self._trava:
            self._aparelhos = [a for a in self._aparelhos if a["id"] != aparelho]
            self._gravar()
