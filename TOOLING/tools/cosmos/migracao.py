"""
`cosmos upgrade` (Acervo §18.1): leva um cérebro de qualquer formato já publicado
ao formato deste kit.

O trabalho acontece numa cópia. O cérebro só avança se a cópia passar na
conferência: nenhum arquivo da pessoa alterado, nenhuma entidade com texto ou
campo diferente e nenhuma violação nova no validador.

Para criar um formato: some 1 a `layout.FORMATO`, acrescente uma `Migracao` ao
fim de `MIGRACOES` e guarde em `at-suite/instancias/` um cérebro do formato
anterior. Migração publicada não se edita; o conserto é a migração seguinte. Ela fica
num módulo próprio, `migracao_f<N>.py`, que não usa nada do kit: função que muda com
o kit faria o mesmo cérebro migrar de um jeito a cada versão.
"""
from __future__ import annotations

import fnmatch
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import assinatura, entidades, gitops, ids, indice, layout, ledger, migracao_f2, validador, yamlio
from .repo import ErroCosmos

MARCA = "upgrade: formato"

# Código e esquemas: o cérebro não funciona com versões misturadas, então a
# versão do kit entra sempre. A editada pela pessoa é guardada em `reports/`.
OBRIGATORIOS = ("tools/", "bin/", ".claude/hooks/", "metadata/schemas/")


@dataclass(frozen=True)
class Migracao:
    para: int
    descricao: str
    aplicar: Callable[[Path], None]
    # O que esta migração pode mudar no que é da pessoa. Fora disto, a
    # conferência reprova.
    campos: frozenset = frozenset({"schema_version"})
    corpo: bool = False
    caminhos: tuple[str, ...] = ()
    renomeia: bool = False              # troca o nome de arquivos de entidade
    # O que o `--undo` precisa fazer com o que foi escrito depois do upgrade,
    # para as ferramentas antigas continuarem a enxergar.
    voltar: Callable[[Path], None] | None = None


# O formato 1 é o da primeira versão pública; a cadeia começa no 2: uma
# migração por formato, em ordem.
MIGRACOES: list[Migracao] = [
    Migracao(2, "põe o título no nome dos arquivos, depois do código", migracao_f2.aplicar,
             renomeia=True, voltar=migracao_f2.voltar),
]


def formato(repo: Path) -> int:
    dados = yamlio.ler_yaml(repo / "metadata" / "tooling.yaml") or {}
    return int(dados.get("format_version") or 0)


def suportado(repo: Path) -> bool:
    return formato(repo) <= layout.FORMATO


def exigir_formato_suportado(repo: Path) -> None:
    f = formato(repo)
    if f > layout.FORMATO:
        raise ErroCosmos(
            f"este cérebro está no formato {f} e estas ferramentas só conhecem até o "
            f"{layout.FORMATO}: escrever agora poderia estragá-lo. Leitura continua "
            "permitida; atualize as ferramentas.", "policy")


def _origem_do_kit() -> None:
    if not (Path(__file__).resolve().parents[2] / "commands").is_dir():
        raise ErroCosmos(
            "o upgrade roda pelo kit novo, não pela cópia que está no cérebro: dentro "
            "do cérebro, `python <kit novo>/TOOLING/bin/cosmos upgrade`", "reference")


def _dono(repo: Path) -> str:
    reg = yamlio.ler_yaml(repo / "metadata" / "registries" / "executors.yaml") or {}
    return next((e["id"] for e in reg.get("executors", []) if e.get("kind") == "human"),
                "human:owner")


def _manifesto(repo: Path) -> dict[str, str]:
    """Hash de cada arquivo como o kit o entregou."""
    p = repo / layout.MANIFESTO
    return json.loads(p.read_text(encoding="utf-8")).get("files", {}) if p.exists() else {}


def _sumiu_no_undo(repo: Path, rel: str) -> bool:
    """O arquivo falta porque um upgrade foi desfeito, e não por escolha da pessoa."""
    ultimo = gitops.git(repo, "log", "-1", "--format=%s", "--", rel).stdout
    return ultimo.startswith(f"desfaz {MARCA}")


def _atualizar_kit(repo: Path, guardar: Path) -> dict:
    kit = layout.arquivos_do_kit(_dono(repo))
    manifesto = _manifesto(repo)
    r = {"updated": [], "kept_yours": [], "replaced_yours": [], "removed": []}

    def gravar(rel: str, dados: bytes) -> None:
        alvo = repo / rel
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_bytes(dados)
        if rel.startswith("bin/"):
            alvo.chmod(0o755)

    def copia(pasta: str, rel: str, dados: bytes) -> None:
        alvo = guardar / pasta / rel
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_bytes(dados)

    for rel, novo in kit.items():
        alvo, obrigatorio = repo / rel, rel.startswith(OBRIGATORIOS)
        entregue = manifesto.get(rel)
        if not alvo.exists():
            if entregue and not obrigatorio and not _sumiu_no_undo(repo, rel):
                r["kept_yours"].append(rel)         # a pessoa apagou: continua apagado
                continue
            gravar(rel, novo)
            r["updated"].append(rel)
            continue
        atual = alvo.read_bytes()
        if layout.impressao(atual) == layout.impressao(novo):
            continue
        if entregue == layout.impressao(atual):
            gravar(rel, novo)
            r["updated"].append(rel)
        elif obrigatorio:
            copia("sua-versao", rel, atual)
            gravar(rel, novo)
            r["replaced_yours"].append(rel)
        else:
            copia("versao-do-kit", rel, novo)
            r["kept_yours"].append(rel)

    for rel, h in manifesto.items():
        alvo = repo / rel
        if rel not in kit and alvo.exists() and layout.impressao(alvo.read_bytes()) == h:
            alvo.unlink()
            r["removed"].append(rel)

    layout.gravar_manifesto(repo, kit)
    return r


def _conferir(antes: Path, depois: Path, migracoes: list[Migracao], do_kit: set[str],
              guardar: str) -> list[str]:
    """Tudo o que mudou na cópia tem de estar explicado. Devolve o que não está."""
    problemas = []
    campos = {c for m in migracoes for c in m.campos}
    livres = [c for m in migracoes for c in m.caminhos]
    corpo_livre = any(m.corpo for m in migracoes)
    renomeia = any(m.renomeia for m in migracoes)
    gerados = {"metadata/tooling.yaml", layout.MANIFESTO, "AGENTS.md", "CLAUDE.md"} | do_kit

    gitops.git(depois, "add", "-A")
    mudados = gitops.git(depois, "diff", "--cached", "--name-only", "--no-renames",
                         "-z").stdout.split("\0")
    for rel in filter(None, mudados):
        if rel in gerados or rel.startswith(("indexes/", "graph/", f"{guardar}/")):
            continue
        a, d = antes / rel, depois / rel
        if rel == "audit/events.jsonl":
            if not d.exists() or not d.read_bytes().startswith(a.read_bytes()):
                problemas.append("o registro de eventos foi reescrito")
        elif eid := ids.id_do_nome(Path(rel).name):
            if renomeia and not d.exists():
                # Mesma entidade, na mesma pasta, com outro nome.
                iguais = [p for p in d.parent.glob(f"{eid}*.md")
                          if ids.id_do_nome(p.name) == eid]
                d = iguais[0] if len(iguais) == 1 else d
            elif renomeia and not a.exists() and entidades.achar(antes, eid):
                continue                # o nome novo; conferido pelo antigo
            if not d.exists() or not a.exists():
                problemas.append(f"{rel}: entidade criada ou removida")
                continue
            (fa, ca), (fd, cd) = yamlio.ler(a), yamlio.ler(d)
            if ca != cd and not corpo_livre:
                problemas.append(f"{rel}: o texto mudou")
            perdidos = [k for k, v in fa.items() if k not in campos and fd.get(k) != v]
            if perdidos:
                problemas.append(f"{rel}: campos alterados ({', '.join(perdidos)})")
        elif not any(fnmatch.fnmatch(rel, p) for p in livres):
            problemas.append(f"{rel}: arquivo seu alterado sem a migração declarar")
    return problemas


def _erros(repo: Path) -> set[str]:
    return {str(v) for v in validador.validar(repo) if v.eh_erro}


def _clonar(repo: Path, destino: Path) -> None:
    p = gitops.git(repo, "clone", "-q", "--no-hardlinks", str(repo), str(destino))
    if p.returncode != 0:
        raise ErroCosmos(f"não consegui copiar o cérebro: {p.stderr.strip()}", "integrity")
    # A cópia assina e se identifica como o original.
    cfg = gitops.git(repo, "config", "--local", "--null", "--list").stdout
    for par in filter(None, cfg.split("\0")):
        chave, _, valor = par.partition("\n")
        if chave.startswith(("user.", "gpg.", "commit.")):
            gitops.git(destino, "config", chave, valor)


def _exigir_limpo(repo: Path) -> None:
    if gitops.arquivos_modificados(repo):
        raise ErroCosmos("há mudanças sem commit: rode `cosmos commit -m \"...\"` antes",
                        "integrity")


def atualizar(repo: Path, ident, aplicar: bool = False) -> dict:
    _origem_do_kit()
    exigir_formato_suportado(repo)
    _exigir_limpo(repo)
    de = formato(repo)
    if de < 1:
        raise ErroCosmos("este cérebro não declara `format_version` em "
                         "metadata/tooling.yaml: a linha foi apagada", "policy")
    passos = [m for m in MIGRACOES if m.para > de]
    guardar = f"reports/upgrade-f{layout.FORMATO}-{layout.TAG}"
    com_chave = bool(assinatura.commit_da_primeira_chave_humana(repo))

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        copia = Path(tmp).resolve() / "copia"
        _clonar(repo, copia)

        for m in passos:
            m.aplicar(copia)
        kit = _atualizar_kit(copia, copia / guardar)
        dono = _dono(copia)
        cfg = yamlio.ler_yaml(copia / "metadata" / "repo.yaml") or {}
        layout.escrever_agents_md(copia, cfg.get("privacy_class", ""), dono)

        tooling = yamlio.ler_yaml(copia / "metadata" / "tooling.yaml") or {}
        # Índice é derivado e saiu do histórico (§19); o que um kit antigo gravou, sai agora.
        gitops.git(copia, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "indexes", "graph")
        alvo = {**tooling, "vendored_tag": layout.TAG, "format_version": layout.FORMATO}
        gitops.git(copia, "add", "-A")
        r = {"from": de, "to": layout.FORMATO, "tag": layout.TAG,
             "steps": [f"{m.para}: {m.descricao}" for m in passos], "kit": kit,
             "applied": False, "problems": [], "needs_signature": com_chave}
        if alvo == tooling and not gitops.arquivos_modificados(copia):
            return {**r, "up_to_date": True}

        alvo["vendored_at"] = ids.agora()
        yamlio.escrever_yaml(copia / "metadata" / "tooling.yaml", alvo)
        if (copia / "indexes" / "bm25.json").exists():
            indice.rebuild(copia)
        do_kit = {rel for nomes in kit.values() for rel in nomes}
        r["entities"] = len(entidades.todas(copia))
        r["problems"] = _conferir(repo, copia, passos, do_kit, guardar)
        if r["problems"]:
            return r

        if aplicar:
            ledger.append(copia, actor=ident.ator, surface=ident.surface, action="upgrade",
                          risk_class="A4", policy="owner",
                          summary=f"formato {de} para {layout.FORMATO}, kit {layout.TAG}")
        gitops.git(copia, "add", "-A")
        assinar = ["-S"] if com_chave and aplicar else ["--no-gpg-sign"]
        p = gitops.git(copia, "commit", "-q", *assinar, "-m",
                       f"{MARCA} {de} para {layout.FORMATO}, kit {layout.TAG}")
        if p.returncode != 0:
            raise ErroCosmos(f"o commit do upgrade falhou; nada mudou no cérebro: "
                            f"{p.stderr.strip()}", "integrity")
        sha = gitops.head(copia)
        novos = _erros(copia) - _erros(repo)
        if com_chave and not aplicar:
            # No plano o commit não é assinado; a falta de assinatura é esperada.
            novos = {e for e in novos if f"commit {sha[:8]}" not in e}
        r["problems"] = sorted(novos)
        if r["problems"] or not aplicar:
            return r

        ponto = f"antes-do-upgrade-{gitops.head(repo)[:12]}"
        gitops.git(repo, "tag", "-f", ponto)
        gitops.git(repo, "fetch", "-q", "--no-tags", str(copia), "HEAD", check=True)
        p = gitops.git(repo, "merge", "-q", "--ff-only", sha)
        if p.returncode != 0:
            raise ErroCosmos("o cérebro mudou durante o upgrade; nada foi aplicado, rode "
                            f"de novo ({p.stderr.strip()})", "integrity")
        return {**r, "applied": True, "restore_point": ponto,
                "next": "rode `cosmos sync` para publicar; `cosmos upgrade --undo` desfaz"}


def desfazer(repo: Path, ident) -> dict:
    """
    Reverte o último upgrade num commit novo. O que foi escrito depois continua;
    se as duas coisas se cruzarem, nada muda e o ponto de volta segue marcado.
    """
    _exigir_limpo(repo)
    linhas = gitops.git(repo, "log", "--format=%H %s").stdout.splitlines()
    sha = ""
    for linha in linhas:
        h, _, assunto = linha.partition(" ")
        if assunto.startswith(f"desfaz {MARCA}"):
            break
        if assunto.startswith(MARCA):
            sha = h
            break
    if not sha:
        raise ErroCosmos("não há upgrade para desfazer", "reference")

    # Quem mudou de nome depois do upgrade volta ao nome que ele deu; sem isso o
    # Git veria um arquivo apagado e outro criado, e não a mesma entidade.
    no_upgrade = {i: r for r in gitops.git(repo, "ls-tree", "-r", "-z", "--name-only", sha)
                  .stdout.split("\0") if (i := ids.id_do_nome(Path(r).name))}
    for path in entidades.todas(repo):
        rel = no_upgrade.get(ids.id_do_nome(path.name))
        if rel and (repo / rel).parent == path.parent:
            entidades.renomear(path, {}, base=Path(rel).stem)
    gitops.git(repo, "add", "-A")
    p = gitops.git(repo, "revert", "--no-commit", sha)
    # Ledger só cresce e índices se refazem: nenhum dos dois é revertido.
    gitops.git(repo, "checkout", "HEAD", "--", "audit/events.jsonl")
    for derivado in ("indexes", "graph"):
        if gitops.git(repo, "ls-files", derivado).stdout:
            gitops.git(repo, "checkout", "HEAD", "--", derivado)
    if p.returncode != 0 and gitops.nao_mesclados(repo):
        presos = sorted(gitops.nao_mesclados(repo))
        gitops.git(repo, "reset", "-q", "--hard", "HEAD")
        raise ErroCosmos("mudanças feitas depois do upgrade se cruzam com ele em "
                        f"{', '.join(presos[:5])}; nada foi alterado. O estado anterior "
                        f"está em `antes-do-upgrade-{sha and _pai(repo, sha)}`", "integrity")
    for m in reversed(MIGRACOES):
        if m.para > formato(repo) and m.voltar:
            m.voltar(repo)
    if (repo / "indexes" / "bm25.json").exists():
        indice.rebuild(repo)
    ledger.append(repo, actor=ident.ator, surface=ident.surface, action="upgrade.undo",
                  risk_class="A4", policy="owner")
    gitops.git(repo, "add", "-A")
    assinar = ["-S"] if assinatura.commit_da_primeira_chave_humana(repo) else []
    p = gitops.git(repo, "commit", "-q", *assinar, "-m", f"desfaz {MARCA}")
    if p.returncode != 0:
        erro = p.stderr.strip()
        gitops.git(repo, "reset", "-q", "--hard", "HEAD")
        raise ErroCosmos(f"o commit falhou; nada foi alterado: {erro}", "integrity")
    return {"undone": sha, "format": formato(repo)}


def _pai(repo: Path, sha: str) -> str:
    return gitops.git(repo, "rev-parse", f"{sha}^").stdout.strip()[:12]
