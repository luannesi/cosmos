"""
Entidades canônicas: criação, atualização, leitura (Acervo §7).

Regras que vivem aqui porque são do modelo, não da CLI:
- o ID é imutável e abre o nome do arquivo; o título que vem depois dele é só para a
  pessoa achar, e links e buscas usam o ID (§7.2);
- `migrated_to` preenchido torna a entidade read-only (§7.1);
- supersessão preenche `valid_to` e `authority: superseded` do anterior (§7.1);
- evidências incompatíveis sobre o mesmo campo viram `conflicts`, nunca sobrescrita (§14).
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterator

from . import anexos, areas, campos, gitops, ids, registros, repeticao, yamlio
from .repo import ErroCosmos, cfg_repo, nuvem_alcanca

CAMPOS_COMUNS = ("id", "type", "schema_version", "title", "status",
                 "created_at", "updated_at", "created_by", "updated_by")


ESQUEMA_ITEM = "1.0"      # versão gravada em cada entidade


# Campos com regra própria; por `--field` ela seria contornada.
SO_POR_OPCAO = {"id", "type", "privacy", "execution", "sensitive", "privacy_class"}

# Estes têm regra, e `--field` passa por ela.
COM_REGRA = {"area", "file", "other_areas", "birthday", "status", "repeat", "focus"}


def _numero(versao) -> tuple[int, ...]:
    return tuple(int(x) if x.isdigit() else 0 for x in str(versao or "0").split("."))


def atualizar_item(fm: dict) -> bool:
    """
    Leva uma entidade antiga à versão atual; devolve se mudou. Só acrescenta
    campos: o que já existe, conhecido ou não, fica. Versão mais nova não se toca.
    """
    if _numero(fm.get("schema_version")) >= _numero(ESQUEMA_ITEM):
        return False
    for campo, default in (("authority", "active"), ("valid_from", ""), ("valid_to", ""),
                           ("relations", []), ("conflicts", [])):
        fm.setdefault(campo, list(default) if isinstance(default, list) else default)
    fm["schema_version"] = ESQUEMA_ITEM
    return True


def atualizar_todas(repo: Path, gravar: bool = True, pular=lambda rel: False,
                    renomear_ids: set[str] = frozenset()) -> list[str]:
    mudadas = []
    for path in todas(repo):
        if pular(path.relative_to(repo).as_posix()):
            continue
        try:
            fm, _ = yamlio.ler(path)
        except Exception:
            continue            # ilegível: o validador acusa, a migração não toca
        # Nome só com o ID, mas com título para mostrar: veio do formato 1.
        renomeia = (path.stem == fm.get("id") or fm.get("id") in renomear_ids) \
            and path.stem != nome_base(fm)
        if atualizar_item(fm):
            if gravar:
                yamlio.regravar_frontmatter(path, fm)
        elif not renomeia:
            continue
        if renomeia and gravar:
            renomear(path, fm)
        mudadas.append(ids.id_do_nome(path.name))
    return mudadas


def pasta_de(repo: Path, tipo: str, projeto: str | None = None) -> Path:
    if tipo == "task" and projeto:
        prj = achar(repo, projeto)
        if prj:
            return prj.parent / "tasks"
    return repo / ids.PASTAS[tipo]


# Tipos que a pessoa procura pelo nome. Os do runtime ficam só com o ID.
COM_TITULO = frozenset(t for t, pasta in ids.PASTAS.items() if not pasta.startswith("runtime/"))


def sensivel(fm: dict) -> bool:
    """O título não pode aparecer no nome do arquivo (§7.2)."""
    return (str(fm.get("sensitive") or "").lower() in ("true", "yes")
            or fm.get("privacy") == "local_only")


def presos_a_esta_maquina(repo: Path) -> list[str]:
    """Itens `local_only` num cérebro com remoto fora daqui: publicar os divulgaria (§4.1)."""
    if not nuvem_alcanca(repo):
        return []
    saida = []
    for path in todas(repo):
        try:
            if yamlio.ler(path)[0].get("privacy") == "local_only":
                saida.append(ids.id_do_nome(path.name))
        except Exception:
            continue            # ilegível: o validador acusa
    return saida


def nome_base(fm: dict) -> str:
    """`ID--titulo`, ou só o ID (§7.2). Serve ao arquivo e à pasta de projeto."""
    titulo = ("" if fm.get("type") not in COM_TITULO or sensivel(fm)
              else ids.titulo_no_nome(str(fm.get("title") or "")))
    return f"{fm['id']}--{titulo}" if titulo else str(fm["id"])


def renomear(path: Path, fm: dict, base: str = "") -> Path:
    """Leva o arquivo ao nome que o título pede; devolve onde ele ficou."""
    alvo = path.with_name(f"{base or nome_base(fm)}.md")
    if alvo == path or alvo.exists():
        return path
    path.rename(alvo)
    return alvo


def achar(repo: Path, entity_id: str) -> Path | None:
    hits = sorted(p for p in gitops.arquivos(repo, ".md")
                  if p.name.startswith(entity_id) and ids.id_do_nome(p.name) == entity_id)
    return hits[0] if hits else None


def todas(repo: Path) -> list[Path]:
    return sorted(p for p in gitops.arquivos(repo, ".md") if ids.id_do_nome(p.name))


_avisados: set[str] = set()


def motivo_ilegivel(exc: Exception) -> str:
    return " ".join(str(exc).split())[:160]


def avisar_ilegivel(repo: Path, path: Path, exc: Exception) -> None:
    """Uma vez por arquivo, em stderr: a saída do comando continua sendo só o resultado."""
    rel = path.relative_to(repo).as_posix()
    if rel not in _avisados:
        _avisados.add(rel)
        print(f"[aviso] não consegui ler `{rel}` e segui sem ele: {motivo_ilegivel(exc)}. "
              "Corrija o cabeçalho; `cosmos validate` mostra todos", file=sys.stderr)


def legiveis(repo: Path, caminhos=None) -> Iterator[tuple[Path, dict, str]]:
    """As entidades que dão para ler. Um arquivo com defeito não derruba os outros (§7.1)."""
    for path in todas(repo) if caminhos is None else caminhos:
        try:
            fm, corpo = yamlio.ler(path)
        except Exception as exc:
            avisar_ilegivel(repo, path, exc)
            continue
        yield path, fm, corpo


def _base(tipo: str, entity_id: str, ator: str, titulo: str) -> dict:
    return {
        "id": entity_id,
        "type": tipo,
        "schema_version": ESQUEMA_ITEM,
        "title": titulo,
        "status": _status_inicial(tipo),
        "created_at": ids.agora(),
        "updated_at": ids.agora(),
        "created_by": ator,
        "updated_by": ator,
        "authority": "active",
        "valid_from": "",
        "valid_to": "",
        "relations": [],
        "conflicts": [],
        "provenance": {
            "origin": "human" if ator.startswith("human:") else "agent",
            "source_refs": [],
            "confidence": "unknown",
            "epistemic_status": "unknown",
            "verified_at": "",
            "verified_by": "",
        },
    }


def _status_inicial(tipo: str) -> str:
    if tipo in ids.SITUACOES:
        return ids.SITUACOES[tipo][0]
    return {"automation": "registered", "run": "claimed", "session": "open"}.get(tipo, "active")


def conferir_situacao(tipo: str, valor: str) -> str:
    """§7.7: um valor fora da lista deixaria o item pendente para sempre, sem avisar."""
    validas = ids.SITUACOES.get(tipo)
    if validas and valor not in validas:
        raise ErroCosmos(f"situação inválida: `{valor}`; para {tipo}, use "
                         f"{', '.join(validas)}", "schema")
    return valor


def criar(repo: Path, tipo: str, ator: str, opcoes: dict) -> dict:
    from . import semana
    titulo = opcoes.get("title") or "(sem título)"
    entity_id = ids.novo_id(tipo)
    fm = _base(tipo, entity_id, ator, titulo)

    if tipo == "task":
        fm.update({"priority": "normal", "privacy": "cloud_allowed",
                   "execution": "any", "blocked_reason": "",
                   "project": "", "area": "", "parent_task": "", "claimed_by": "",
                   "lease_until": "", "risk_hint": "", "model_policy": "",
                   "has_conflict": False, "evidence": {}})
    elif tipo == "project":
        fm["area"] = ""
    elif tipo == "decision":
        fm.update({"context": "", "alternatives": [], "decided_by": "",
                   "outcome": "", "approval": ""})
    elif tipo == "approval":
        fm.update({"risk": opcoes.get("risk", "A3"), "action": opcoes.get("action", ""),
                   "decided_by": "", "decision_note": "",
                   "expires_at": "", "run": ""})
    elif tipo == "automation":
        fm.update({"name": opcoes.get("name", titulo), "trigger": opcoes.get("trigger", "time"),
                   "mode": "shadow", "max_risk": opcoes.get("max_risk", "A1"),
                   "enabled": False, "quota": 0})
        fm["title"] = opcoes.get("name") or titulo
    elif tipo == "run":
        fm.update({"task": opcoes.get("task", ""), "mode": "normal",
                   "resumes_run": "", "has_conflict": False,
                   "risk_class": "A1", "checkpoint": {}})
    elif tipo == "handoff":
        fm.update({"from_agent": "", "to_agent": "", "objective": "",
                   "context_refs": [], "constraints": [], "open_questions": [],
                   "task": ""})
    elif tipo == "inbox":
        fm["provenance"]["origin"] = "external_source"
        fm["provenance"]["epistemic_status"] = "unknown"
    elif tipo == "person":
        fm.update({"relationship": "", "birthday": ""})
    elif tipo == "habit":
        fm["times_per_week"] = 7
    elif tipo == "review":
        fm["focus"] = []
        fm["period_start"], fm["period_end"] = semana.periodo(semana.hoje(repo))
        fm["title"] = opcoes.get("title") or semana.titulo(fm["period_start"], fm["period_end"])
    elif tipo == "note":
        # Nota evergreen nasce semente: `draft` -> `active` (broto) -> `canonical` (evergreen).
        fm["authority"] = "draft"

    if (tipo in COM_TITULO and not opcoes.get("privacy")
            and cfg_repo(repo).get("default_privacy") == "local_only"):
        opcoes = {"privacy": "local_only", **{k: v for k, v in opcoes.items() if k != "privacy"}}
    aplicar_opcoes(repo, fm, opcoes, ator, criando=True)
    return fm


def _conferir_nome(fm: dict, campo: str) -> None:
    """§7.8: nome parecido com um campo é engano; outro nome é da pessoa, e fica."""
    if campo in fm or campo in campos.conhecidos(fm["type"]):
        return
    if certo := campos.pretendido(fm["type"], campo):
        raise ErroCosmos(f"`{campo}` não é um campo de {fm['type']}; use `{certo}`", "schema")
    print(f"[aviso] `{campo}` não é um campo que o cosmos use em {fm['type']}; gravei mesmo assim",
          file=sys.stderr)


def _por_area(repo: Path, fm: dict, campo: str, valor) -> None:
    """Só áreas que existem e estão em uso; a principal não se repete nas outras."""
    # Quem já está numa área arquivada continua nela: só o que entra é conferido.
    mapa, ja = areas.mapa(repo, []), {fm.get("area"), *areas.lista(fm.get("other_areas"))}
    slugs = [s if (s := mapa.atual(x)) in ja else areas.exigir(repo, s)
             for x in areas.lista(valor)]
    if campo == "area":
        if len(slugs) > 1:
            raise ErroCosmos("`--area` é a principal, uma só; as demais vão em "
                             "`--other-areas a,b`", "schema")
        fm["area"] = slugs[0] if slugs else ""
        slugs = areas.lista(fm.get("other_areas"))
    fm["other_areas"] = [s for s in dict.fromkeys(slugs) if s != fm.get("area")]
    if not fm["other_areas"]:
        del fm["other_areas"]


def aplicar_opcoes(repo: Path, fm: dict, opcoes: dict, ator: str, criando: bool = False) -> None:
    """Aplica as opções de CLI ao frontmatter, com as regras do modelo."""
    from . import semana
    # `--field` por último: uma regra dele pode depender de outra opção, como o prazo.
    for chave, valor in sorted(opcoes.items(), key=lambda par: par[0] == "field"):
        if valor is None:
            continue
        if chave in ("title",):
            fm["title"] = valor
        elif chave == "privacy":
            if valor == "local_only" and nuvem_alcanca(repo):
                raise ErroCosmos(
                    "§4.1: `privacy: local_only` é proibido em repositório cujo "
                    "remote é alcançável pela nuvem — o clone já levaria o conteúdo. "
                    "A fronteira é a credencial, não o campo.", "privacy")
            fm["privacy"] = campos.conferir(fm["type"], chave, valor)
            if valor == "local_only":
                fm["execution"] = "local"
        elif chave == "sensitive":
            fm["sensitive"] = valor == "yes"
        elif chave == "execution":
            fm["execution"] = campos.conferir(fm["type"], chave, valor)
        elif chave == "authority":
            if valor not in ids.AUTHORITY:
                raise ErroCosmos(
                    f"§6: `authority: {valor}` fora do vocabulário fechado "
                    f"({', '.join(sorted(ids.AUTHORITY))})", "schema")
            fm["authority"] = valor
        elif chave in ("area", "other_areas"):
            _por_area(repo, fm, chave, valor)
        elif chave == "file":
            fm["file"] = anexos.conferir(repo, valor)
        elif chave == "focus":
            fm["focus"] = semana.conferir_focos(repo, valor)
        elif chave == "birthday":
            fm["birthday"] = registros.conferir_aniversario(valor)
        elif chave == "status":
            fm["status"] = conferir_situacao(fm["type"], valor)
        elif chave in ("relationship", "times_per_week", "valid_from", "due_date", "priority", "repeat", "risk_hint", "model_policy", "project",
                       "parent_task", "name", "trigger", "max_risk", "action", "risk"):
            fm[chave] = campos.conferir(fm["type"], chave, valor)
        elif chave == "body":
            fm["_corpo"] = valor
        elif chave == "text":
            fm["title"] = (valor[:80] + "…") if len(valor) > 80 else valor
            fm.setdefault("_corpo", valor)
        elif chave == "field":
            for par in valor if isinstance(valor, list) else [valor]:
                k, igual, v = (x.strip() for x in par.partition("="))
                if not igual or not k:
                    raise ErroCosmos(f"`--field {par}` não diz o que gravar; use campo=valor", "schema")
                if k in SO_POR_OPCAO:
                    raise ErroCosmos(
                        f"`{k}` não se altera por `--field`: as regras de privacidade não "
                        "seriam conferidas. Use a opção própria.", "policy")
                if k in COM_REGRA:
                    aplicar_opcoes(repo, fm, {k: v}, ator)
                    continue
                _conferir_nome(fm, k)
                fm[k] = campos.conferir(fm["type"], k, v)
        elif chave == "source_refs":
            refs = list(valor) if isinstance(valor, list) else [valor]
            for ref in refs:
                if str(ref).startswith("episodic:"):
                    raise ErroCosmos(
                        "§4.2: registro da camada episódica não é fonte primária — "
                        "ele não passou pelo guard e não foi classificado. Promova "
                        "com `cosmos promote` e aponte para a entidade resultante.",
                        "policy")
            fm["provenance"]["source_refs"] = refs

    if "repeat" in opcoes:
        repeticao.ancorar(fm)
    # coerência §8.3: local_only implica execution local
    if fm.get("privacy") == "local_only" and fm.get("execution") not in (None, "", "local"):
        raise ErroCosmos("§8.3: `privacy: local_only` exige `execution: local`", "semantic")

    fm["updated_at"] = ids.agora()
    fm["updated_by"] = ator


def registrar_evidencia(fm: dict, campo: str, valor, fonte: str) -> None:
    """
    §14: duas fontes sustentando valores incompatíveis do mesmo campo não se
    sobrescrevem — o desacordo é registrado e nenhuma some.
    """
    ev = fm.setdefault("evidence", {})
    anterior = ev.get(campo)
    if anterior and anterior.get("value") != valor:
        fm.setdefault("conflicts", []).append({
            "field": campo,
            "values": [anterior.get("value"), valor],
            "sources": [anterior.get("source"), fonte],
            "detected_at": ids.agora(),
        })
    ev[campo] = {"value": valor, "source": fonte}


def fontes(fm: dict) -> list:
    return (fm.get("provenance") or {}).get("source_refs") or []


def pendente_no_inbox(fm: dict, citados: set[str]) -> bool:
    """§13: quem já virou fonte de outro item foi tratado, mesmo sem ser arquivado."""
    return fm.get("status") not in ids.ENCERRADAS and fm.get("id") not in citados


def carregar(repo: Path, entity_id: str) -> tuple[Path, dict, str]:
    path = achar(repo, entity_id)
    if not path:
        raise ErroCosmos(f"entidade `{entity_id}` não encontrada", "reference")
    try:
        fm, corpo = yamlio.ler(path)
    except Exception as exc:
        raise ErroCosmos(f"não consegui ler `{path.relative_to(repo).as_posix()}`: "
                         f"{motivo_ilegivel(exc)}. Corrija o cabeçalho do arquivo", "syntax")
    return path, fm, corpo


def exigir_editavel(fm: dict) -> None:
    if str(fm.get("migrated_to") or "").strip():
        raise ErroCosmos(
            f"§7.1: `{fm['id']}` tem `migrated_to` preenchido e é read-only — "
            "a cópia viva está no repositório de destino", "policy")
