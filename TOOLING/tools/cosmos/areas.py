"""
Áreas (Acervo §9.2, Runtime §23, §27).

Áreas são responsabilidades contínuas: não terminam, ao contrário de projetos.
`areas/<slug>/state.md` é o que o agente dono mantém e o que todo contexto recebe.
O arquivo é conteúdo, não governança (Acervo §4.1), e por isso não é protected path.

Um item tem uma área principal (`area`) e pode ter outras (`other_areas`). A
renomeada guarda os slugs antigos em `previous_slugs`: outra máquina, ou o
registry de agentes, pode ainda usá-los, e eles continuam a valer como apelidos.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import ids, yamlio
from .repo import ErroCosmos

DERIVADOS = ("task_count", "open_tasks", "blocked_tasks", "projects", "habits", "overdue")
ENCERRADAS = ("done", "archived", "cancelled")

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,48}$")


def lista(valor) -> list[str]:
    """Slugs de um campo que pode ter vindo como texto (`a, b`), lista ou vazio."""
    partes = valor if isinstance(valor, list) else str(valor or "").split(",")
    return list(dict.fromkeys(s for p in partes if (s := str(p or "").strip())))


class Mapa:
    """Que áreas existem e a quais cada item pertence. Só faz conta: não lê arquivo."""

    def __init__(self, estados: dict[str, dict], projetos: dict[str, dict]):
        self.estados, self.projetos = estados, projetos
        self.apelidos = {velho: slug for slug, fm in sorted(estados.items())
                         for velho in lista(fm.get("previous_slugs")) if velho not in estados}

    def atual(self, slug) -> str:
        slug = str(slug or "").strip()
        return self.apelidos.get(slug, slug)

    def arquivada(self, slug: str) -> bool:
        return self.estados.get(slug, {}).get("status") == "archived"

    def de(self, fm: dict) -> list[str]:
        """As áreas de um item, a principal primeiro. Sem área própria, valem as do projeto."""
        dono = fm if fm.get("area") else self.projetos.get(str(fm.get("project") or ""), {})
        slugs = [dono.get("area"), *lista(dono.get("other_areas")), *lista(fm.get("other_areas"))]
        return list(dict.fromkeys(s for x in slugs if (s := self.atual(x))))

    def dorme(self, fm: dict) -> bool:
        """Todas as áreas do item estão arquivadas: ele existe, mas não pede atenção."""
        slugs = self.de(fm)
        return bool(slugs) and all(self.arquivada(s) for s in slugs)


def caminho(repo: Path, slug: str) -> Path:
    return repo / "areas" / slug / "state.md"


def listar(repo: Path) -> list[str]:
    base = repo / "areas"
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir()
                  if p.is_dir() and (p / "state.md").exists())


def ler(repo: Path, slug: str) -> dict:
    p = caminho(repo, slug)
    return yamlio.ler(p)[0] if p.exists() else {}


def _estados(repo: Path) -> dict[str, dict]:
    saida = {}
    for slug in listar(repo):
        try:
            saida[slug] = ler(repo, slug)
        except Exception:
            saida[slug] = {}        # cabeçalho quebrado: a área existe, sem dados
    return saida


def mapa(repo: Path, itens: list[dict] | None = None) -> Mapa:
    """`itens`: frontmatters já lidos por quem chama, para não ler tudo de novo."""
    if itens is None:
        itens = _projetos(repo)
    return Mapa(_estados(repo), {str(f.get("id")): f for f in itens if f.get("type") == "project"})


def _projetos(repo: Path) -> list[dict]:
    from . import entidades
    saida = []
    for path in entidades.todas(repo):
        if ids.tipo_de(path.name) != "project":
            continue
        try:
            saida.append(yamlio.ler(path)[0])
        except Exception:
            continue
    return saida


def exigir(repo: Path, slug: str) -> str:
    """O slug atual de uma área em uso, ou erro que diz quais existem."""
    m = Mapa(_estados(repo), {})
    s = m.atual(slug)
    if s not in m.estados:
        em_uso = [x for x in m.estados if not m.arquivada(x)]
        raise ErroCosmos(f"a área `{slug}` não existe. Existem: {', '.join(em_uso) or 'nenhuma'}. "
                         "Para criar: `cosmos area create <slug> --title \"...\"`", "reference")
    if m.arquivada(s):
        raise ErroCosmos(f"a área `{s}` está arquivada; `cosmos area unarchive {s}` a traz "
                         "de volta", "policy")
    return s


def _slug_livre(repo: Path, slug: str, menos: str = "") -> None:
    if not SLUG.match(slug):
        raise ErroCosmos(
            f"slug de área inválido: `{slug}` — minúsculas, dígitos e hífen, "
            "até 49 caracteres (§7.2: o caminho é usado em filesystem "
            "insensível a caso)", "schema")
    m = Mapa(_estados(repo), {})
    if (repo / "areas" / slug).exists():
        raise ErroCosmos(f"área `{slug}` já existe", "reference")
    if m.apelidos.get(slug, menos) != menos:
        raise ErroCosmos(f"`{slug}` é o nome antigo da área `{m.apelidos[slug]}` e ainda "
                         "aponta para ela; use outro", "reference")


def criar(repo: Path, slug: str, titulo: str, ator: str,
          agente: str = "") -> Path:
    _slug_livre(repo, slug)
    p = caminho(repo, slug)
    yamlio.escrever(p, {
        "kind": "canonical",          # o Área State é conteúdo, não view derivada
        "area": slug,
        "title": titulo or slug,
        "status": "active",
        "previous_slugs": [],
        "owner_agent": agente or f"agent.area.{slug}",
        "narrative": "",
        "priorities": [],
        "next_steps": [],
        "risks": [],
        "task_count": 0, "open_tasks": [], "blocked_tasks": [],
        "projects": [], "habits": [], "overdue": [],
        "created_at": ids.agora(), "updated_at": ids.agora(),
        "created_by": ator, "updated_by": ator,
    }, "")
    return p


def sincronizar(repo: Path, slugs, ator: str) -> None:
    """
    Regenera a parte derivada das áreas; o que gente ou agente escreveu fica. Só
    grava quando algo mudou: uma gravação à toa vira conflito em outra máquina.
    """
    from . import entidades
    itens = []
    for path in entidades.todas(repo):
        try:
            itens.append(yamlio.ler(path)[0])
        except Exception:
            continue                # ilegível: o validador acusa
    m, hoje = mapa(repo, itens), ids.agora()[:10]
    for slug in dict.fromkeys(map(m.atual, slugs)):
        p = caminho(repo, slug)
        if not p.exists():
            continue
        fm, corpo = yamlio.ler(p)
        meus = [e for e in itens if slug in m.de(e)]
        tarefas = [e for e in meus if e.get("type") == "task"]
        abertas = [t for t in tarefas if t.get("status") not in ENCERRADAS]
        derivado = {
            "task_count": len(tarefas),
            "open_tasks": sorted(t["id"] for t in abertas),
            "blocked_tasks": sorted(t["id"] for t in tarefas if t.get("status") == "blocked"),
            "projects": sorted(e["id"] for e in meus if e.get("type") == "project"),
            "habits": sorted(e["id"] for e in meus if e.get("type") == "habit"
                             and e.get("status") not in ENCERRADAS),
            "overdue": sorted(t["id"] for t in abertas
                              if "" < str(t.get("due_date") or "") < hoje),
        }
        if any(fm.get(k) != v for k, v in derivado.items()):
            fm.update(derivado, updated_at=ids.agora(), updated_by=ator)
            yamlio.escrever(p, fm, corpo)


def _alterar(repo: Path, slug: str, ator: str, **campos) -> dict:
    p = caminho(repo, slug)
    fm, corpo = yamlio.ler(p)
    fm.update(campos, updated_at=ids.agora(), updated_by=ator)
    yamlio.escrever(p, fm, corpo)
    return fm


def _existente(repo: Path, slug: str) -> str:
    m = Mapa(_estados(repo), {})
    if m.atual(slug) not in m.estados:
        raise ErroCosmos(f"a área `{slug}` não existe", "reference")
    return m.atual(slug)


def mover(repo: Path, de: str, para: str, ator: str) -> None:
    """Leva a pasta ao novo slug e deixa o antigo como apelido."""
    (repo / "areas" / de).rename(repo / "areas" / para)
    fm = ler(repo, para)
    antigos = [s for s in [*lista(fm.get("previous_slugs")), de] if s != para]
    _alterar(repo, para, ator, area=para, previous_slugs=list(dict.fromkeys(antigos)))


def renomear(repo: Path, slug: str, novo: str, titulo: str, ator: str) -> str:
    slug = _existente(repo, slug)
    if novo and novo != slug:
        _slug_livre(repo, novo, menos=slug)
        mover(repo, slug, novo, ator)
        slug = novo
    if titulo:
        _alterar(repo, slug, ator, title=titulo)
    return slug


def arquivar(repo: Path, slug: str, arquivar: bool, ator: str) -> str:
    slug = _existente(repo, slug)
    _alterar(repo, slug, ator, status="archived" if arquivar else "active",
             archived_at=ids.agora() if arquivar else "")
    return slug


def trocar_apelidos(repo: Path, pular=lambda rel: False) -> list[str]:
    """
    Põe o slug atual nos itens que ainda citam um antigo. Não muda `updated_at`: a
    pessoa não mexeu no item, e ele não pode parecer recente por isso.
    """
    from . import entidades
    m, mudados = Mapa(_estados(repo), {}), []
    if not m.apelidos:
        return mudados
    for path in entidades.todas(repo):
        if pular(path.relative_to(repo).as_posix()):
            continue
        try:
            fm, _ = yamlio.ler(path)
        except Exception:
            continue
        if fm.get("migrated_to"):
            continue
        antes = (fm.get("area"), fm.get("other_areas"))
        if fm.get("area"):
            fm["area"] = m.atual(fm["area"])
        if fm.get("other_areas"):
            fm["other_areas"] = list(dict.fromkeys(map(m.atual, lista(fm["other_areas"]))))
        if (fm.get("area"), fm.get("other_areas")) != antes:
            yamlio.regravar_frontmatter(path, fm)
            mudados.append(ids.id_do_nome(path.name))
    return mudados
