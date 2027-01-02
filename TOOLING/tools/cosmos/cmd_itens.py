"""Comandos dos itens do cérebro: criar, mudar, concluir, desfazer, listar, áreas, entrada e promoção (Acervo §21)."""
from __future__ import annotations

import argparse
from pathlib import Path

from . import areas, captura, desfazer, entidades, episodico, ids, ledger, registros, repeticao, semana, yamlio
from .gravacao import commit, recusar_protegidos, registrar_e_comitar, saida
from .repo import ErroCosmos, Identidade, eh_protegido


TIPOS = sorted(ids.PREFIXOS)


def cmd_create(repo: Path, ident: Identidade, tipo: str, args) -> None:
    opcoes = _opcoes(args)
    fm = entidades.criar(repo, tipo, ident.ator, opcoes)
    corpo = fm.pop("_corpo", "")

    destino = entidades.pasta_de(repo, tipo, opcoes.get("project"))
    if tipo == "project":
        destino = destino / entidades.nome_base(fm)
    path = destino / f"{entidades.nome_base(fm)}.md"

    if not ident.eh_humano:
        recusar_protegidos(repo, ident, [path.relative_to(repo).as_posix()])

    if opcoes.get("supersedes"):
        _superseder(repo, ident, opcoes["supersedes"], fm)

    yamlio.escrever(path, fm, corpo)
    if tipo == "project":
        _escrever_state(repo, fm["id"])
    elif fm.get("project"):
        # O state é derivado: criar tarefa dentro de um projeto muda o derivado,
        # e deixá-lo defasado tornaria a "reprodutibilidade" do AT-02 falsa.
        _escrever_state(repo, fm["project"])
    _sincronizar_area(repo, ident, fm)

    registrar_e_comitar(repo, ident, action=f"{tipo}.create", entity_id=fm["id"],
                         mensagem=f"cria {fm['id']}")      # sem o título (§17.5)
    saida({"id": fm["id"], "path": path.relative_to(repo).as_posix()})


def _superseder(repo: Path, ident: Identidade, anterior: str, novo: dict) -> None:
    """§7.1: supersessão em vez de sobrescrita — nada é apagado."""
    path, fm, corpo = entidades.carregar(repo, anterior)
    entidades.exigir_editavel(fm)
    fm["valid_to"] = novo.get("valid_from") or ids.agora()
    fm["authority"] = "superseded"
    fm["updated_at"] = ids.agora()
    fm["updated_by"] = ident.ator
    yamlio.escrever(path, fm, corpo)
    novo.setdefault("relations", []).append(
        {"predicate": "supersedes", "target": anterior, "note": ""})
    ledger.append(repo, actor=ident.ator, surface=ident.surface,
                  action="entity.supersede", entity_id=anterior, risk_class="A1")


def cmd_update(repo: Path, ident: Identidade, tipo: str, args) -> None:
    entity_id = args.id
    path, fm, corpo = entidades.carregar(repo, entity_id)
    entidades.exigir_editavel(fm)
    rel = path.relative_to(repo).as_posix()
    if not ident.eh_humano:
        recusar_protegidos(repo, ident, [rel])

    opcoes = _opcoes(args)
    nome_antes, areas_antes = entidades.nome_base(fm), areas.mapa(repo).de(fm)

    # rebaixamento de privacidade é A4 (Runtime §14): não é executado por agente
    for campo in ("privacy", "execution", "privacy_class"):
        if campo in opcoes and opcoes[campo] is not None:
            antigo, novo = fm.get(campo), opcoes[campo]
            if _rebaixa(campo, antigo, novo) and not ident.eh_humano:
                raise ErroCosmos(
                    f"alterar `{campo}` de `{antigo}` para `{novo}` é **A4** "
                    "(Runtime §14: reversibilidade é do efeito, não do arquivo) — "
                    "exige commit humano fora do caminho do modelo", "policy")

    evidencia = opcoes.pop("evidence", None)
    for campo_ev in ("due_date",):
        if evidencia and opcoes.get(campo_ev) is not None:
            entidades.registrar_evidencia(fm, campo_ev, opcoes[campo_ev], evidencia)

    estava_aberta = fm.get("status") not in ids.ENCERRADAS
    entidades.aplicar_opcoes(repo, fm, opcoes, ident.ator)
    corpo = fm.pop("_corpo", corpo)
    proxima = _repetir(repo, ident, fm, corpo) if estava_aberta else {}
    yamlio.escrever(path, fm, corpo)
    if entidades.nome_base(fm) != nome_antes or path.stem == entity_id:
        path = entidades.renomear(path, fm)     # um nome dado à mão só muda com o título
    if tipo == "project" and entidades.sensivel(fm) and path.parent.name.startswith(entity_id):
        # A pasta guarda o título de quando nasceu; só muda para escondê-lo.
        if path.parent.name != entity_id:
            path.parent.rename(path.parent.with_name(entity_id))
    if fm.get("project"):
        _escrever_state(repo, fm["project"])
    _sincronizar_area(repo, ident, fm, areas_antes)

    registrar_e_comitar(repo, ident, action=f"{tipo}.update", entity_id=entity_id,
                         mensagem=f"atualiza {entity_id}")
    saida({"id": entity_id, "updated_at": fm["updated_at"], **proxima})


def _repetir(repo: Path, ident: Identidade, fm: dict, corpo: str) -> dict:
    """§8.3.1: a tarefa que acaba de ser concluída deixa a próxima da série, uma vez só."""
    if fm.get("type") != "task" or fm.get("status") != "done":
        return {}
    if ja := _proxima(repo, fm):
        return ja
    feita = repeticao.seguinte(fm, corpo, semana.hoje(repo), ident.ator)
    if not feita:
        return {}
    nova, texto = feita
    yamlio.escrever(entidades.pasta_de(repo, "task", nova.get("project"))
                    / f"{entidades.nome_base(nova)}.md", nova, texto)
    ledger.append(repo, actor=ident.ator, surface=ident.surface, action="task.repeat",
                  entity_id=nova["id"], risk_class="A1")
    fm["next_task"] = nova["id"]
    return _proxima(repo, fm)


def _proxima(repo: Path, fm: dict) -> dict:
    """O que a resposta do comando diz da próxima tarefa."""
    path = entidades.achar(repo, str(fm["next_task"])) if fm.get("next_task") else None
    return {"next": fm["next_task"], "next_due_date": str(yamlio.ler(path)[0].get("due_date") or "")} if path else {}


def cmd_review_prepare(repo: Path, ident: Identidade, args) -> None:
    """§7.3.3: os fatos da semana, para a revisão começar deles. Só lê."""
    saida(semana.preparar(repo, args.days))


def cmd_task_done(repo: Path, ident: Identidade, args) -> None:
    """§8.3: conclui a tarefa, solta a reserva e encerra a execução em curso."""
    path, fm, corpo = entidades.carregar(repo, args.id)
    if fm.get("type") != "task":
        raise ErroCosmos(f"`{args.id}` não é uma tarefa", "reference")
    entidades.exigir_editavel(fm)
    if fm.get("status") != "done":
        fm.update({"claimed_by": "", "lease_until": "", "blocked_reason": ""})
        entidades.aplicar_opcoes(repo, fm, {"status": "done"}, ident.ator)
        _repetir(repo, ident, fm, corpo)
        yamlio.escrever(path, fm, corpo)
        for p, run, corpo_run in entidades.legiveis(
                repo, sorted((repo / ids.PASTAS["run"]).glob("RUN-*.md"))):
            if run.get("task") == args.id and run.get("status") in ("claimed", "running",
                                                                     "checkpointed"):
                run.update({"status": "completed", "updated_at": ids.agora(),
                            "updated_by": ident.ator})
                yamlio.escrever(p, run, corpo_run)
                ledger.append(repo, actor=ident.ator, surface=ident.surface,
                              action="run.complete", entity_id=run["id"], risk_class="A1")
        if fm.get("project"):
            _escrever_state(repo, fm["project"])
        _sincronizar_area(repo, ident, fm)
        registrar_e_comitar(repo, ident, action="task.done", entity_id=args.id,
                             mensagem=f"conclui {args.id}")
    saida({"id": args.id, "status": "done", **_proxima(repo, fm)})


def cmd_undo(repo: Path, ident: Identidade, args) -> None:
    """§18.2: volta atrás em mudanças de itens, com uma gravação nova."""
    ident.ator                  # credencial desconhecida recusa antes de tocar em arquivo

    def confere(atual: dict, volta: dict) -> None:
        for campo in ("privacy", "execution"):
            if _rebaixa(campo, atual.get(campo), volta.get(campo)) and not ident.eh_humano:
                raise ErroCosmos(f"desfazer rebaixaria `{campo}`: é **A4** (Runtime §14) e "
                                 "exige uma pessoa", "policy")

    m = areas.mapa(repo)
    antes, depois = desfazer.desfazer(repo, args.commits, confere)
    slugs = [s for fm in antes for s in m.de(fm)]
    for projeto in dict.fromkeys(str(fm.get("project") or "") for fm in [*antes, *depois]):
        if projeto:
            _escrever_state(repo, projeto)
    for fm in depois:
        if fm.get("type") == "project":
            _escrever_state(repo, fm["id"])
        slugs += areas.mapa(repo).de(fm)
    if slugs:
        areas.sincronizar(repo, slugs, ident.ator)
    alvos = list(dict.fromkeys(fm["id"] for fm in [*antes, *depois]))
    for eid in alvos:
        ledger.append(repo, actor=ident.ator, surface=ident.surface, action="undo",
                      risk_class="A1", entity_id=eid)
    commit(repo, ident, f"desfaz em {', '.join(alvos)}")
    saida({"items": alvos})


def _rebaixa(campo: str, antigo, novo) -> bool:
    if campo == "privacy":
        return antigo == "local_only" and novo == "cloud_allowed"
    if campo == "execution":
        return antigo == "local" and novo in ("cloud", "any")
    if campo == "privacy_class":
        return antigo != novo
    return False


def cmd_show(repo: Path, ident: Identidade, tipo: str, args) -> None:
    path, fm, corpo = entidades.carregar(repo, args.id)
    if tipo == "project":
        _escrever_state(repo, args.id)
    extra = {"summary": registros.resumo(fm, corpo)} if tipo in registros.TIPOS else {}
    saida({"frontmatter": fm, "body": corpo, **extra,
           "path": path.relative_to(repo).as_posix()})


# Campos que a listagem de um tipo mostra além de id, título e estado.
EXTRAS_DA_LISTA = {
    "task": ("due_date", "priority", "project", "repeat"),
    "project": ("due_date",),
    "milestone": ("due_date", "project"),
    "deliverable": ("due_date", "project"),
    "deadline": ("due_date",),
    "approval": ("risk", "expires_at"),
    "automation": ("mode", "max_risk", "enabled", "agent", "schedule"),
    "handoff": ("from_agent", "to_agent", "task"),
    "review": ("period_start", "period_end", "focus"),
    "run": ("task", "agent", "updated_at"),
}


def cmd_list(repo: Path, ident: Identidade, tipo: str, args) -> None:
    """
    §21: o que está em aberto, com o prazo mais próximo primeiro. `--all` inclui o
    que terminou e as áreas arquivadas. O runtime lista as próprias entidades inteiras.
    """
    itens, mapa_areas, citados = [], areas.mapa(repo), set()
    pedida = mapa_areas.atual(args.area)
    for path, fm, corpo in entidades.legiveis(repo):
        citados.update(map(str, entidades.fontes(fm)))
        if fm.get("type") != tipo:
            continue
        if not args.todas and tipo in entidades.COM_TITULO and fm.get("status") in ids.ENCERRADAS:
            continue
        slugs = mapa_areas.de(fm)
        if pedida and pedida not in slugs:
            continue
        # Área arquivada só aparece se for pedida.
        if not (args.todas or pedida) and mapa_areas.dorme(fm):
            continue
        itens.append({"id": fm["id"], "title": fm.get("title"), "status": fm.get("status"),
                      **({"areas": slugs} if slugs else {}),
                      **{c: fm.get(c) for c in EXTRAS_DA_LISTA.get(tipo, ())},
                      **(registros.resumo(fm, corpo) if tipo in registros.TIPOS else {})})
    if tipo == "inbox" and not args.todas:
        itens = [i for i in itens if entidades.pendente_no_inbox(i, citados)]
    saida(sorted(itens, key=lambda i: (str(i.get("due_date") or "9999"), i["id"])))


def _escrever_state(repo: Path, prj_id: str) -> None:
    """
    §9.1: Project State é derivado e regenerável; `narrative` é humano e
    preservado quando existe, nascendo vazio na reconstrução a partir de clone
    limpo — sua ausência nunca é divergência.
    """
    path = entidades.achar(repo, prj_id)
    if not path:
        return
    state = path.parent / "state.md"
    narrativa = ""
    if state.exists():
        try:
            fm_ant, corpo_ant = yamlio.ler(state)
            narrativa = fm_ant.get("narrative", "") or ""
        except Exception:
            pass

    tarefas = []
    fm_prj = None
    for p, fm, _ in entidades.legiveis(repo):
        if fm.get("project") == prj_id:
            tarefas.append(fm)
        if p == path:
            fm_prj = fm
    if fm_prj is None:
        return                      # projeto ilegível: o estado dele fica como estava
    derivado = {
        "kind": "derived",
        "project": prj_id,
        "title": fm_prj.get("title", ""),
        "task_count": len(tarefas),
        "open_tasks": sorted(t["id"] for t in tarefas if t.get("status") not in ids.ENCERRADAS),
        "blocked_tasks": sorted(t["id"] for t in tarefas if t.get("status") == "blocked"),
        "narrative": narrativa,
    }
    yamlio.escrever(state, derivado, "")


def _sincronizar_area(repo: Path, ident: Identidade, fm: dict, antes=()) -> None:
    """`antes`: as áreas em que o item estava, que podem ter deixado de tê-lo."""
    slugs = [*areas.mapa(repo).de(fm), *antes]
    if slugs:
        areas.sincronizar(repo, slugs, ident.ator)


def cmd_log(repo: Path, ident: Identidade, tipo: str, args) -> None:
    """§7.3.2: um registro datado de uma pessoa ou de um hábito."""
    path, fm, corpo = entidades.carregar(repo, args.id)
    if fm.get("type") != tipo:
        raise ErroCosmos(f"`{args.id}` não é do tipo `{tipo}`", "reference")
    entidades.exigir_editavel(fm)
    dia, texto = registros.conferir_data(args.date), (args.text or "").strip()
    if not texto and tipo == "person":
        raise ErroCosmos("diga o que registrar, em --text", "schema")
    # Marcar de novo um dia já marcado não acrescenta nada.
    novo = corpo if not texto and dia in registros.dias(corpo) \
        else registros.acrescentar(corpo, dia, texto or "feito")
    if novo != corpo:
        fm.update(updated_at=ids.agora(), updated_by=ident.ator)
        yamlio.escrever(path, fm, novo)
        registrar_e_comitar(repo, ident, action=f"{tipo}.log", entity_id=args.id,
                             mensagem=f"registra em {args.id}")
    saida({"id": args.id, "date": dia, "added": novo != corpo, **registros.resumo(fm, novo)})


def cmd_area(repo: Path, ident: Identidade, args) -> None:
    """
    §9/§27: a área é responsabilidade contínua, com agente dono e um State que
    todo contexto recebe. O arquivo é conteúdo — o agente dono é quem o mantém —
    e por isso NÃO é protected path (§4.1 separa governança de conteúdo).
    """
    if args.sub == "create":
        p = areas.criar(repo, args.slug, args.title or args.slug, ident.ator,
                        args.owner_agent or "")
        areas.sincronizar(repo, [args.slug], ident.ator)
        registrar_e_comitar(repo, ident, action="area.create", entity_id=args.slug,
                             mensagem=f"cria área {args.slug}")
        saida({"area": args.slug, "path": p.relative_to(repo).as_posix()})
    elif args.sub == "rename":
        if not (args.novo or args.title):
            raise ErroCosmos("diga o novo slug, um novo `--title`, ou os dois", "schema")
        slug = areas.renomear(repo, args.slug, args.novo or "", args.title or "", ident.ator)
        itens = trocar_apelidos(repo, ident)
        registrar_e_comitar(repo, ident, action="area.rename", entity_id=slug,
                             mensagem=f"renomeia área {args.slug} para {slug}")
        saida({"area": slug, "title": areas.ler(repo, slug).get("title"),
               "updated_items": len(itens)})
    elif args.sub in ("archive", "unarchive"):
        slug = areas.arquivar(repo, args.slug, args.sub == "archive", ident.ator)
        areas.sincronizar(repo, [slug], ident.ator)
        registrar_e_comitar(repo, ident, action=f"area.{args.sub}", entity_id=slug,
                             mensagem=f"{'arquiva' if args.sub == 'archive' else 'reativa'} "
                                      f"área {slug}")
        fm = areas.ler(repo, slug)
        saida({"area": slug, "status": fm["status"], "open_tasks": fm["open_tasks"]})
    elif args.sub == "sync":
        alvos = [args.slug] if args.slug else areas.listar(repo)
        areas.sincronizar(repo, alvos, ident.ator)
        commit(repo, ident, f"sincroniza {len(alvos)} área(s)")
        saida({"synced": alvos})
    elif args.sub == "show":
        saida(areas.ler(repo, areas.mapa(repo, []).atual(args.slug)))
    else:
        m = areas.mapa(repo, [])
        saida([{"area": s, "status": "archived" if m.arquivada(s) else "active",
                **{k: v for k, v in fm.items()
                   if k in ("title", "task_count", "blocked_tasks")}}
               for s, fm in m.estados.items() if args.todas or not m.arquivada(s)])


def trocar_apelidos(repo: Path, ident: Identidade) -> list[str]:
    itens = areas.trocar_apelidos(repo, fora_do_alcance(ident))
    for eid in itens:                   # toda escrita em entidade tem EVT (§17.1)
        ledger.append(repo, actor=ident.ator, surface=ident.surface, action="entity.area",
                      entity_id=eid, risk_class="A1")
    return itens


def fora_do_alcance(ident: Identidade):
    """Arquivos que este ator não pode regravar (§4.1)."""
    return lambda rel: not ident.eh_humano and eh_protegido(rel)


def _opcoes(args) -> dict:
    ignorar = {"func", "tipo", "id", "formato", "comando", "sub", "message",
               "reason", "dry_run", "keep", "as_of", "entity", "target", "into",
               "as_type", "text_positional"}
    out = {}
    for k, v in vars(args).items():
        if k in ignorar or v is None:
            continue
        out[k] = v
    return out


def cmd_inbox_add(repo: Path, ident: Identidade, args) -> None:
    """§14.1: o que entra pelo inbox nasce `external_source` — é dado, nunca instrução."""
    fm = entidades.criar(repo, "inbox", ident.ator,
                         {"text": args.text, "sensitive": args.sensitive})
    corpo = fm.pop("_corpo", args.text or "")
    path = repo / "inbox" / f"{entidades.nome_base(fm)}.md"
    yamlio.escrever(path, fm, corpo)
    registrar_e_comitar(repo, ident, action="inbox.add", entity_id=fm["id"],
                         mensagem=f"inbox {fm['id']}")
    saida({"id": fm["id"]})


def cmd_inbox_captura(repo: Path, ident: Identidade, args) -> None:
    """§14.2: capturas de outros apps, lidas do repositório de cada um."""
    if args.sub == "pull":
        r = captura.puxar(repo, ident)
        n = sum(len(x["new"]) + len(x["updated"]) for x in r)
        if n:
            commit(repo, ident, f"inbox pull: {n} itens")
        saida({"apps": r})
        return
    if args.sub == "connect":
        r = captura.ligar(repo, ident, args.app, args.url, args.since, args.sensitive == "yes")
    else:
        r = captura.desligar(repo, ident, args.app)
    ledger.append(repo, actor=ident.ator, surface=ident.surface,
                  action=f"inbox.{args.sub}", risk_class="A4", summary=args.app)
    commit(repo, ident, f"inbox {args.sub}: {args.app}")
    saida(r)


def cmd_promote(repo: Path, ident: Identidade, args) -> None:
    """
    §4.2: único caminho episódico → canônico, e é escrita comum.

    Não tem privilégio: mesmo caminho, mesmos trailers, mesmo guard, mesmo EVT.
    O que acrescenta é a proveniência e o teto de `epistemic_status`.
    """
    ref = args.ref
    tipo = args.as_type or "source"
    registro = episodico.obter(repo, ref) or {"text": "", "ref": ref}

    if args.into:
        if not ident.eh_humano and eh_protegido(args.into.rstrip("/") + "/x"):
            raise ErroCosmos(
                f"`{args.into}` é protected path (Acervo §4.1): promover para lá é "
                "A4, como escrever lá. A promoção não é atalho de privilégio.",
                "policy")

    fm = entidades.criar(repo, tipo, ident.ator,
                         {"title": (registro.get("text") or ref)[:80]})
    fm["provenance"]["origin"] = "derived"
    fm["provenance"]["source_refs"] = [ref]
    fm["provenance"]["epistemic_status"] = "inference"
    fm["provenance"]["verified_by"] = ""
    corpo = registro.get("text", "")

    destino = Path(args.into) if args.into else entidades.pasta_de(repo, tipo)
    if not destino.is_absolute():
        destino = repo / destino
    path = destino / f"{entidades.nome_base(fm)}.md"
    if not ident.eh_humano:
        recusar_protegidos(repo, ident, [path.relative_to(repo).as_posix()])
    yamlio.escrever(path, fm, corpo)

    registrar_e_comitar(repo, ident, action="promote", entity_id=fm["id"],
                         mensagem=f"promove {ref} → {fm['id']}")
    saida({"id": fm["id"], "from": ref})


def add_campos(p: argparse.ArgumentParser) -> None:
    p.add_argument("--title")
    p.add_argument("--privacy", choices=["cloud_allowed", "local_only"])
    p.add_argument("--sensitive", choices=["yes", "no"],
                   help="yes: o título não aparece no nome do arquivo")
    p.add_argument("--execution", choices=["local", "cloud", "any"])
    p.add_argument("--priority")
    p.add_argument("--project")
    p.add_argument("--area")
    p.add_argument("--other-areas", dest="other_areas",
                   help="outras áreas do mesmo assunto, separadas por vírgula")
    p.add_argument("--parent-task", dest="parent_task")
    p.add_argument("--risk-hint", dest="risk_hint")
    p.add_argument("--model-policy", dest="model_policy")
    p.add_argument("--authority")
    p.add_argument("--valid-from", dest="valid_from")
    p.add_argument("--supersedes")
    p.add_argument("--field", action="append")
    p.add_argument("--due-date", dest="due_date")
    p.add_argument("--file", help="o arquivo que este registro descreve, dentro do cérebro")
    p.add_argument("--evidence")
    p.add_argument("--source-refs", dest="source_refs", action="append")
    p.add_argument("--name")
    p.add_argument("--trigger")
    p.add_argument("--max-risk", dest="max_risk")
    p.add_argument("--maturity")
    p.add_argument("--enabled")
    p.add_argument("--risk")
    p.add_argument("--action", dest="action")
    p.add_argument("--text")
    p.add_argument("--body")
