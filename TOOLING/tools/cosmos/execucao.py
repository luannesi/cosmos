"""O que todos os comandos do runtime usam: kill-switch, políticas, agentes registrados, eventos e mudança de ferramenta."""
from __future__ import annotations

from pathlib import Path

from . import entidades, ids, ledger, operacao, saude, yamlio
from .gravacao import commit
from .repo import ErroCosmos, Identidade


def pausado(repo: Path) -> bool:
    return (repo / "runtime" / "PAUSED").exists()


def exigir_ativo(repo: Path) -> None:
    if pausado(repo):
        raise ErroCosmos("`runtime/PAUSED` existe: o kill-switch está acionado e "
                        "nada autônomo roda (§19)", "policy")


def policies(repo: Path, nome: str) -> dict:
    return yamlio.ler_yaml(repo / "runtime" / "policies" / nome) or {}


def registry(repo: Path) -> list[dict]:
    d = yamlio.ler_yaml(repo / "runtime" / "agents" / "registry.yaml") or {}
    return d.get("agents", [])


def evt(repo: Path, ident: Identidade, **kw) -> None:
    ledger.append(repo, actor=ator_do_evento(ident), surface=ident.surface, **kw)


def ator_do_evento(ident: Identidade) -> str:
    try:
        return ident.ator
    except ErroCosmos:
        return ident.pretendido or "desconhecido"


def estado_toolchain(repo: Path) -> dict:
    return saude.avaliar(repo)


def aplicar_drift(repo: Path, ident: Identidade) -> dict:
    """
    §31: `drift` rebaixa automações a `propose` reutilizando o freio de cota.

    Parar tudo puniria o usuário por um descompasso de versão, e o desfecho
    previsível é ele contornar a verificação.
    """
    estado = estado_toolchain(repo)
    if estado["status"] == "ok":
        return estado
    with operacao.Operacao(repo):
        _rebaixar_por_drift(repo, ident, estado)
    return estado


def _rebaixar_por_drift(repo: Path, ident: Identidade, estado: dict) -> None:
    mudou = []
    for p, fm, corpo in entidades.legiveis(
            repo, sorted((repo / "runtime" / "automations").glob("AUT-*.md"))):
        if fm.get("mode") not in ("propose", "shadow"):
            fm["mode"] = "propose"
            fm["updated_at"] = ids.agora()
            yamlio.escrever(p, fm, corpo)
            mudou.append(p.relative_to(repo).as_posix())
    if mudou:
        evt(repo, ident, action="toolchain.drift", risk_class="A1", level="warning",
            summary=f"toolchain {estado['status']}: executando "
                    f"{estado.get('running_tag')}, declarado {estado.get('vendored_tag')}")
        commit(repo, ident, "rebaixa automações por drift de toolchain", freio=mudou)


def rebaixar_automacoes(repo: Path, ident: Identidade, motivo: str) -> None:
    mudou = []
    for p, fm, corpo in entidades.legiveis(
            repo, sorted((repo / "runtime" / "automations").glob("AUT-*.md"))):
        if fm.get("mode") != "propose":
            fm["mode"] = "propose"
            yamlio.escrever(p, fm, corpo)
            mudou.append(p.relative_to(repo).as_posix())
    evt(repo, ident, action=f"{motivo}.degrade", risk_class="A1", level="warning",
        summary=f"automações rebaixadas a propose por {motivo}")
    if mudou:
        commit(repo, ident, f"rebaixa automações: {motivo}", freio=mudou)


def executor_local(ident: Identidade) -> bool:
    return "local" in (ident.surface or "") or ator_do_evento(ident).startswith("executor:")
