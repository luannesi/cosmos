"""
Localização do repositório, identidade e caminhos protegidos.

A derivação de ator (§17.1) está isolada neste módulo. Ela é atribuição: a
sessão na nuvem pode escolher a própria identidade Git, e por isso a raiz de
confiança é a assinatura (`assinatura.py`).
"""
from __future__ import annotations

import fnmatch
import os
import re
import subprocess
from pathlib import Path

from . import yamlio


class ErroCosmos(Exception):
    """Erro de contrato: sai com código != 0 e mensagem categorizada."""

    def __init__(self, mensagem: str, categoria: str = "policy"):
        super().__init__(mensagem)
        self.categoria = categoria


# §4.1 — protected paths derivados do critério: todo arquivo que governa o
# comportamento de agentes futuros. A lista é a instanciação do critério; um
# arquivo que o satisfaça e não esteja aqui é defeito da lista, não permissão.
PROTECTED = [
    "metadata/policies/**", "metadata/registries/**", "metadata/schemas/**",
    "metadata/tooling.yaml", "metadata/kit-manifest.json",
    "runtime/policies/**", "runtime/agents/**", "runtime/automations/**", "runtime/PAUSED",
    "AGENTS.md", "CLAUDE.md",
    "workflows/**",
    ".claude/**", "tools/**", "bin/**", ".github/**", ".gitattributes", ".gitignore",
    ".ai-memory.toml",
    "audit/**",
]


def eh_protegido(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    for padrao in PROTECTED:
        if fnmatch.fnmatch(rel, padrao):
            return True
        if padrao.endswith("/**") and rel.startswith(padrao[:-2]):
            return True
    return False


def achar_repo(inicio: Path | None = None) -> Path:
    p = (inicio or Path.cwd()).resolve()
    for cand in [p, *p.parents]:
        if (cand / "metadata" / "repo.yaml").exists() or (cand / ".git").exists():
            return cand
    raise ErroCosmos("nenhum repositório do COSMOS encontrado a partir de "
                    f"{p} — rode `cosmos init` primeiro", "reference")


class Identidade:
    """
    Ator e superfície da invocação corrente.

    §17.1: o `Actor:` é DERIVADO da credencial Git via executors.yaml, nunca
    declarado. O que o ambiente traz é uma *pretensão*; o registry decide se a
    credencial pode sustentá-la. Sem isso, "commit humano = sem trailer" vira
    afirmação negativa sobre algo que o próprio modelo controla.
    """

    def __init__(self, repo: Path):
        self.repo = repo
        self.email = (os.environ.get("GIT_AUTHOR_EMAIL")
                      or self._git_config("user.email") or "").strip().lower()
        self.pretendido = (os.environ.get("COSMOS_ACTOR") or "").strip()
        # O Claude Code marca os comandos que roda. Com a credencial da pessoa, é o que
        # mostra no registro que quem escreveu foi a IA. É sinal, não prova.
        pela_ia = os.environ.get("CLAUDECODE") and os.environ.get("CLAUDE_CODE_REMOTE") != "true"
        self.surface = (os.environ.get("COSMOS_SURFACE")
                        or ("local:claude-code" if pela_ia else "local:editor")).strip()

    def _git_config(self, chave: str) -> str:
        p = subprocess.run(["git", "config", "--get", chave], cwd=self.repo,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        return p.stdout.strip()

    def _registry(self) -> list[dict]:
        dados = yamlio.ler_yaml(self.repo / "metadata" / "registries" / "executors.yaml")
        return (dados or {}).get("executors", []) if isinstance(dados, dict) else []

    def entrada(self) -> dict | None:
        for e in self._registry():
            if str(e.get("git_identity", "")).strip().lower() == self.email:
                return e
        return None

    @property
    def ator(self) -> str:
        """O ator efetivo — derivado, nunca o pretendido cru."""
        e = self.entrada()
        if not e:
            raise ErroCosmos(
                f"credencial `{self.email or '(vazia)'}` não consta em "
                "metadata/registries/executors.yaml — §17.1: o ator vem da "
                "credencial, e credencial desconhecida não tem ator", "integrity")

        permitidos = e.get("allowed_actors") or [e["id"]]
        if not self.pretendido:
            return e["id"]
        for padrao in permitidos:
            if fnmatch.fnmatch(self.pretendido, padrao):
                return self.pretendido
        raise ErroCosmos(
            f"a credencial `{self.email}` não pode agir como `{self.pretendido}` "
            f"(§17.1; permitidos: {', '.join(permitidos)})", "integrity")

    @property
    def eh_humano(self) -> bool:
        try:
            return self.ator.startswith("human:")
        except ErroCosmos:
            return False

    @property
    def eh_agente(self) -> bool:
        try:
            return self.ator.startswith("agent:")
        except ErroCosmos:
            return False

    def exigir_nao_agente(self, rel: str) -> None:
        """§4.1: agente não escreve em protected path."""
        if eh_protegido(rel) and not self.eh_humano:
            raise ErroCosmos(
                f"`{rel}` é protected path (Acervo §4.1): governa o comportamento "
                f"de agentes futuros e só humano escreve. Ator: {self.pretendido or '?'}",
                "policy")


def cfg_repo(repo: Path) -> dict:
    return yamlio.ler_yaml(repo / "metadata" / "repo.yaml") or {}


# URL com esquema (menos `file://`) ou a forma `servidor:caminho` do SSH. Uma
# letra só antes dos dois-pontos é unidade do Windows (`D:/copia`).
_FORA_DESTA_MAQUINA = re.compile(r"(?!file://)(?:[a-z][a-z0-9+.-]*://|[^/\\:]{2,}:)", re.I)


def nuvem_alcanca(repo: Path) -> bool:
    """
    §4.1: `local_only` é proibido onde a nuvem tem credencial. Vale o remoto
    declarado em `repo.yaml` e também os que o Git realmente tem: esquecer de
    declarar não pode liberar a combinação.
    """
    if str(cfg_repo(repo).get("remote") or "").strip():
        return True
    p = subprocess.run(["git", "remote", "-v"], cwd=repo, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    urls = {l.split("\t", 1)[1] for l in p.stdout.splitlines() if "\t" in l}
    return any(_FORA_DESTA_MAQUINA.match(u) for u in urls)
