"""Como tudo chega ao Git: confere o que não pode ser escrito, assina quando é preciso e comita."""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import gitops, ids, ledger, operacao, segredos, yamlio
from .repo import ErroCosmos, Identidade, eh_protegido


def saida(dados, formato: str = "json") -> None:
    if formato == "json" or isinstance(dados, (dict, list)):
        print(json.dumps(dados, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(dados)


def _apenas_append(repo: Path, rel: str) -> bool:
    """A versão em disco começa com a versão comitada? Então só cresceu."""
    atual = (repo / rel)
    if not atual.exists():
        return False
    p = gitops.git(repo, "show", f"HEAD:{rel}")
    anterior = p.stdout if p.returncode == 0 else ""
    return atual.read_text(encoding="utf-8").startswith(anterior)


def recusar_protegidos(repo: Path, ident: Identidade, rels: list[str]) -> None:
    if ident.eh_humano:
        return
    for rel in rels:
        if rel == "audit/events.jsonl":
            # O ledger cresce pelo adapter, que qualquer executor invoca (§4.1).
            # O que se recusa é REESCRITA: perder ou alterar linha é o dano que
            # "append-only" existe para impedir, e isso é verificável aqui.
            if _apenas_append(repo, rel):
                continue
            raise ErroCosmos(
                "`audit/events.jsonl` só cresce (§17.1): esta mudança reescreve "
                "ou remove linha já gravada, o que nenhum ator pode fazer",
                "integrity")
        if eh_protegido(rel):
            raise ErroCosmos(
                f"`{rel}` é protected path (Acervo §4.1): governa o comportamento de "
                f"agentes futuros. Ator `{ident.pretendido}` não escreve aqui — "
                "abra uma tarefa A4 para o humano.", "policy")


def commit(repo: Path, ident: Identidade, mensagem: str, tudo: bool = False,
           freio=()) -> str | None:
    """
    Grava o que esta operação mudou, com os trailers, ou recusa. `tudo` leva também o
    que já estava pendente na pasta: é o `cosmos commit` e o início do `sync`. `freio` são
    as automações que o próprio sistema rebaixou (Runtime §20, §31), e só elas.
    """
    ledger.recolher(repo)
    op = operacao.ativa(repo)
    rels = gitops.arquivos_modificados(repo) if tudo or not op else op.mudados()
    if not rels:
        return None
    recusar_protegidos(repo, ident, [r for r in rels if r not in freio])

    corpo = mensagem
    if not ident.eh_humano:
        corpo += f"\n\nActor: {ident.ator}\nSurface: {ident.surface}"
    gravar(repo, rels, corpo, _args_de_assinatura(repo, ident))
    return gitops.head(repo)


def _recusar_segredos(repo: Path, rels: list[str]) -> None:
    """§17.7: o que entra no histórico não sai mais. O valor nunca aparece no aviso."""
    op = operacao.ativa(repo)
    if not op or op.aceita_segredo:
        return
    achados = []
    for rel, n, linha in gitops.linhas_novas(repo, rels):
        if not eh_protegido(rel) and (tipo := segredos.tipo(linha)):
            # Só o código: o título, no nome do arquivo, pode ser o próprio segredo.
            achados.append(f"{tipo} em `{ids.id_do_nome(Path(rel).name) or rel}`, linha {n}")
    if achados:
        gitops.com_caminhos(repo, rels, "reset", "-q")
        mais = f" e mais {len(achados) - 5}" if len(achados) > 5 else ""
        raise ErroCosmos(
            f"parece haver {'; '.join(achados[:5])}{mais}. Nada foi gravado, porque o histórico do "
            "Git não esquece. Guarde o valor num gerenciador de senhas e escreva aqui só onde ele "
            "está. Se não for segredo, repita com `--allow-secret`", "privacy")


def gravar(repo: Path, rels: list[str], mensagem: str, config=()) -> None:
    """Um commit só com estes arquivos; o que mais estiver separado no Git fica como está."""
    p = gitops.com_caminhos(repo, rels, "add", "-A")
    if p.returncode == 0:
        _recusar_segredos(repo, rels)
        p = gitops.com_caminhos(repo, rels, *config, "commit", "-q", "--only", "-m", mensagem)
    if p.returncode != 0 and "nothing to commit" not in (p.stdout + p.stderr):
        raise ErroCosmos(f"commit falhou: {p.stderr.strip()}", "integrity")
    if op := operacao.ativa(repo):
        op.gravou(rels)


def _args_de_assinatura(repo: Path, ident: Identidade) -> list[str]:
    """
    Marca de PROCEDÊNCIA do worker (Runtime §18).

    O worker assina para dizer "esta ação veio da máquina do usuário", nunca
    "uma pessoa autorizou" — são principais distintos e a verificação é por
    principal, não por presença de assinatura. Assinar por padrão porque
    procedência só é verificável se gravada no momento: um commit antigo sem
    assinatura é indistinguível de um que veio da nuvem.

    Quem NÃO assina aqui: a nuvem (não tem chave) e o humano
    (a chave dele tem frase-secreta e é acionada pelo Git dele, não por este
    caminho; assinar A4 em nome dele a partir de um comando de CLI seria
    exatamente o oráculo que §17.6 recusa).
    """
    if not ident.ator.startswith("executor:"):
        return []
    cfg = yamlio.ler_yaml(repo / "runtime" / "policies" / "worker.yaml") or {}
    if cfg.get("signature_mode", "always") != "always":
        return []
    chave = os.environ.get("COSMOS_WORKER_SIGNING_KEY", "").strip()
    if not chave or not Path(chave).exists():
        # Ausência de chave não impede o commit: procedência é informação
        # adicional, não portão. O portão é a assinatura HUMANA, e a falta
        # dela já nega A4 no caminho de aprovação.
        return []
    return ["-c", "gpg.format=ssh", "-c", f"user.signingkey={chave}", "-c",
            "commit.gpgsign=true"]


def registrar_e_comitar(repo: Path, ident: Identidade, *, action: str,
                         entity_id: str, risk: str = "A1", mensagem: str,
                         level: str = "info", summary: str = "") -> None:
    ledger.append(repo, actor=ident.ator, surface=ident.surface, action=action,
                  risk_class=risk, entity_id=entity_id, level=level, summary=summary)
    commit(repo, ident, mensagem)
