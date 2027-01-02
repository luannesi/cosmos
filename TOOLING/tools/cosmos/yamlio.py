"""
Leitura e escrita de entidades (Acervo §7.1): Markdown com frontmatter YAML.

O frontmatter é YAML puro entre duas linhas que têm só `---`. Três hifens no meio
de uma linha, como num título, são texto.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import threading
import time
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
    return _memoria.ler(path) if _memoria else partir(path.read_text(encoding="utf-8"))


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


# --------------------------------------------------------- o que já foi interpretado

class _Memoria:
    """
    O que cada arquivo dizia da última vez, para não interpretar de novo o que não mudou
    (Acervo §15). Fica dentro de `.git`, fora do histórico e só nesta máquina; apagá-la não
    perde nada. Vale enquanto data e tamanho do arquivo forem os mesmos. Quem chama recebe
    sempre uma cópia, e o que o JSON não devolveria igual fica de fora.
    """

    VERSAO = f"1 yaml {yaml.__version__}"
    RECENTE = 2_000_000_000         # ns: gravado há menos que isto pode mudar de novo sem mudar de data

    def __init__(self, repo: Path, a_partir_de: int, minimo: int):
        self.base = str(repo) + os.sep
        self.arquivo = repo / ".git" / "cosmos-lidos.jsonl"
        self.espera, self.minimo, self.novos = a_partir_de, minimo, 0
        self.itens: dict[str, tuple[str, str]] | None = None

    def _abrir(self) -> dict[str, tuple[str, str]]:
        try:
            cabeca, *linhas = self.arquivo.read_text(encoding="utf-8").split("\n")
        except (OSError, ValueError):
            return {}
        if cabeca != self.VERSAO:
            return {}
        partes = (l.split("\t", 2) for l in linhas if l)
        return {p[0]: (p[1], p[2]) for p in partes if len(p) == 3}

    def ler(self, path: Path) -> tuple[dict, str]:
        nome = str(path)
        if self.espera > 0 or not nome.startswith(self.base):
            self.espera -= 1        # quem lê poucos arquivos não precisa dela
            return partir(path.read_text(encoding="utf-8"))
        if self.itens is None:
            self.itens = self._abrir()
        rel, s = nome[len(self.base):], os.stat(path)
        marca = f"{s.st_mtime_ns} {s.st_size} {s.st_ctime_ns}"
        guardado = self.itens.get(rel)
        if guardado and guardado[0] == marca:
            try:
                fm, corpo = json.loads(guardado[1], object_hook=_de_json)
                return fm, corpo
            except ValueError:
                pass
        self.itens.pop(rel, None)
        lido = partir(path.read_text(encoding="utf-8"))
        if time.time_ns() - s.st_mtime_ns > self.RECENTE and "\t" not in rel and "\n" not in rel:
            try:
                texto = json.dumps(lido, ensure_ascii=False, default=_para_json)
                fm, corpo = json.loads(texto, object_hook=_de_json)
                if (fm, corpo) == lido:
                    self.itens[rel] = (marca, texto)
                    self.novos += 1
            except (TypeError, ValueError):
                pass
        return lido

    def guardar(self) -> None:
        if self.novos < self.minimo or not self.arquivo.parent.is_dir():
            return
        # Cópia da lista: o painel do computador e o do celular leem ao mesmo tempo.
        linhas = [f"{rel}\t{marca}\t{texto}" for rel, (marca, texto) in list(self.itens.items()) if os.path.exists(self.base + rel)]
        novo = self.arquivo.with_name(f"{self.arquivo.name}.{os.getpid()}-{threading.get_ident()}")
        try:
            novo.write_text("\n".join([self.VERSAO, *linhas, ""]), encoding="utf-8", newline="\n")
            os.replace(novo, self.arquivo)
            self.novos = 0
        except OSError:             # outro processo a está lendo, ou não há espaço: fica para a próxima
            novo.unlink(missing_ok=True)


def _para_json(v):
    if isinstance(v, _dt.datetime):
        return {"$hora": v.isoformat()}
    if isinstance(v, _dt.date):
        return {"$data": v.isoformat()}
    raise TypeError


def _de_json(d: dict):
    if len(d) == 1:
        if "$data" in d:
            return _dt.date.fromisoformat(d["$data"])
        if "$hora" in d:
            return _dt.datetime.fromisoformat(d["$hora"])
    return d


_memoria: _Memoria | None = None


def ligar_cache(repo: Path, a_partir_de: int = 30, minimo: int = 50) -> None:
    global _memoria
    _memoria = _Memoria(repo, a_partir_de, minimo)


def guardar_cache() -> None:
    if _memoria:
        _memoria.guardar()


def desligar_cache() -> None:
    global _memoria
    _memoria = None
