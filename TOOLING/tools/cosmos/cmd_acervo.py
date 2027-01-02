"""
Comandos do acervo — Acervo §21 é o contrato completo.

Um binding pode acrescentar comandos do seu perfil, mas MUST NOT declarar lista
paralela nem renomear estes.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import subprocess
import sys
from pathlib import Path

from . import (areas, assinatura, captura, contexto, desfazer, entidades, episodico, gitops,
               ids, indice, layout, ledger, mapa, mescla, migracao, onboarding, operacao,
               registros, repeticao, saude, segredos, semana, validador, yamlio)
from .repo import ErroCosmos, Identidade, cfg_repo, eh_protegido

TIPOS = sorted(ids.PREFIXOS)


def saida(dados, formato: str = "json") -> None:
    if formato == "json" or isinstance(dados, (dict, list)):
        print(json.dumps(dados, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(dados)


# --------------------------------------------------------------------------- #
# commit e sincronização — o único caminho de agentes (§21)                    #
# --------------------------------------------------------------------------- #

def _apenas_append(repo: Path, rel: str) -> bool:
    """A versão em disco começa com a versão comitada? Então só cresceu."""
    atual = (repo / rel)
    if not atual.exists():
        return False
    p = gitops.git(repo, "show", f"HEAD:{rel}")
    anterior = p.stdout if p.returncode == 0 else ""
    return atual.read_text(encoding="utf-8").startswith(anterior)


def _recusar_protegidos(repo: Path, ident: Identidade, rels: list[str]) -> None:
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
    _recusar_protegidos(repo, ident, [r for r in rels if r not in freio])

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


def _registrar_e_comitar(repo: Path, ident: Identidade, *, action: str,
                         entity_id: str, risk: str = "A1", mensagem: str,
                         level: str = "info", summary: str = "") -> None:
    ledger.append(repo, actor=ident.ator, surface=ident.surface, action=action,
                  risk_class=risk, entity_id=entity_id, level=level, summary=summary)
    commit(repo, ident, mensagem)


# --------------------------------------------------------------------------- #
# entidades                                                                     #
# --------------------------------------------------------------------------- #

def cmd_create(repo: Path, ident: Identidade, tipo: str, args) -> None:
    opcoes = _opcoes(args)
    fm = entidades.criar(repo, tipo, ident.ator, opcoes)
    corpo = fm.pop("_corpo", "")

    destino = entidades.pasta_de(repo, tipo, opcoes.get("project"))
    if tipo == "project":
        destino = destino / entidades.nome_base(fm)
    path = destino / f"{entidades.nome_base(fm)}.md"

    if not ident.eh_humano:
        _recusar_protegidos(repo, ident, [path.relative_to(repo).as_posix()])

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

    _registrar_e_comitar(repo, ident, action=f"{tipo}.create", entity_id=fm["id"],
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
        _recusar_protegidos(repo, ident, [rel])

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

    _registrar_e_comitar(repo, ident, action=f"{tipo}.update", entity_id=entity_id,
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
        _registrar_e_comitar(repo, ident, action="task.done", entity_id=args.id,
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


def cmd_map(repo: Path, args) -> None:
    """Mapa visual derivado do cérebro; escreve só fora de protected paths."""
    destino = Path(args.saida_html) if args.saida_html else repo / "reports" / "mapa-do-cerebro.html"
    if not destino.is_absolute():
        destino = repo / destino
    try:
        rel = destino.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        raise ErroCosmos("o mapa só escreve dentro do cérebro", "policy")
    if eh_protegido(rel):
        raise ErroCosmos(f"`{rel}` é protected path: o mapa não escreve ali", "policy")
    saida(mapa.gerar(repo, destino))


def cmd_panel(repo: Path, ident: Identidade, args) -> int:
    """
    `cosmos panel`: o painel próprio do COSMOS (`tools/painel`), servido só para
    este computador e sem dependência além das da CLI. Fica até Ctrl+C. Abrir para o
    celular (§21.3) é decisão da pessoa.
    """
    if args.phone is not None and not ident.eh_humano:
        raise ErroCosmos("§21.3: só a pessoa abre o painel para outros aparelhos", "policy")
    try:
        from ..painel import servidor
    except ImportError as exc:
        raise ErroCosmos(f"o painel não está neste cérebro (tools/painel): {exc}", "policy")
    try:
        return servidor.servir(repo, args.port, abrir=not args.no_open, celular=args.phone)
    except ValueError as exc:
        raise ErroCosmos(str(exc), "policy")
    except (OSError, OverflowError) as exc:
        raise ErroCosmos(f"a porta {args.port} não está disponível ({exc}): "
                        "escolha outra com --port", "policy")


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
        _registrar_e_comitar(repo, ident, action=f"{tipo}.log", entity_id=args.id,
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
        _registrar_e_comitar(repo, ident, action="area.create", entity_id=args.slug,
                             mensagem=f"cria área {args.slug}")
        saida({"area": args.slug, "path": p.relative_to(repo).as_posix()})
    elif args.sub == "rename":
        if not (args.novo or args.title):
            raise ErroCosmos("diga o novo slug, um novo `--title`, ou os dois", "schema")
        slug = areas.renomear(repo, args.slug, args.novo or "", args.title or "", ident.ator)
        itens = _trocar_apelidos(repo, ident)
        _registrar_e_comitar(repo, ident, action="area.rename", entity_id=slug,
                             mensagem=f"renomeia área {args.slug} para {slug}")
        saida({"area": slug, "title": areas.ler(repo, slug).get("title"),
               "updated_items": len(itens)})
    elif args.sub in ("archive", "unarchive"):
        slug = areas.arquivar(repo, args.slug, args.sub == "archive", ident.ator)
        areas.sincronizar(repo, [slug], ident.ator)
        _registrar_e_comitar(repo, ident, action=f"area.{args.sub}", entity_id=slug,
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


def _trocar_apelidos(repo: Path, ident: Identidade) -> list[str]:
    itens = areas.trocar_apelidos(repo, _fora_do_alcance(ident))
    for eid in itens:                   # toda escrita em entidade tem EVT (§17.1)
        ledger.append(repo, actor=ident.ator, surface=ident.surface, action="entity.area",
                      entity_id=eid, risk_class="A1")
    return itens


def _fora_do_alcance(ident: Identidade):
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


# --------------------------------------------------------------------------- #
# comandos de repositório                                                       #
# --------------------------------------------------------------------------- #

def cmd_init(args) -> None:
    """
    §17.6: o `init` é o único momento em que `allowed_signers` é escrito sem
    assinatura prévia — não há chave ainda. A janela é fechada aqui, do único
    jeito possível: `init` recusa rodar sob ator que não seja humano.

    Não é defesa forte, e não pretende ser: quem controla a variável de
    ambiente controla a declaração. É defesa contra o caso realista — uma
    sessão de agente que, por instrução embutida ou por engano, rode `cosmos
    init` num diretório e se registre como a primeira chave humana. Contra
    adversário com shell na máquina do usuário, a barreira é a frase-secreta,
    não esta linha.
    """
    ator_declarado = (os.environ.get("COSMOS_ACTOR") or "").strip()
    if ator_declarado and not ator_declarado.startswith("human:"):
        raise ErroCosmos(
            f"`cosmos init` cria a raiz de confiança do repositório e recusa "
            f"rodar como `{ator_declarado}` (§17.6). Quem escreve a primeira "
            "linha do allowed_signers define quem é humano — esse commit é o "
            "único isento de assinatura, e por isso acontece no Onboarding, "
            "antes de existir agente.", "policy")
    repo = Path.cwd()
    if (repo / "metadata" / "repo.yaml").exists():
        raise ErroCosmos(
            f"`{repo}` já é um cérebro: `cosmos init` de novo devolveria políticas, "
            "agentes e identidades ao padrão. Nada foi alterado.", "policy")
    (repo / ".git").exists() or gitops.git(repo, "init", "-q", "-b", "main")
    layout.init(repo, args.privacy_class, args.owner)
    gitops.git(repo, "add", "-A")
    gitops.git(repo, "commit", "-q", "-m", f"cosmos init: classe {args.privacy_class}")
    _configurar_verificacao_local(repo)
    saida({"repo": str(repo), "privacy_class": args.privacy_class,
           "owner": args.owner, "tag": layout.TAG})


def _configurar_verificacao_local(repo: Path) -> None:
    """
    Configuração Git LOCAL do repositório para verificar assinatura (§17.6).

    Não é versionada e não é segurança — as ferramentas passam `-c` em toda
    verificação justamente para não depender dela. Existe para o humano: sem
    isto, `git log --show-signature` na máquina não verifica nada, e o usuário
    vê `N` num commit assinado, que é a leitura mais enganosa possível.

    Um clone novo não herda config local. Quem clona roda `cosmos bootstrap
    sync`, que chama isto de novo.
    """
    gitops.git(repo, "config", "gpg.format", "ssh")
    gitops.git(repo, "config", "gpg.ssh.allowedSignersFile",
               str(repo / "metadata" / "registries" / "allowed_signers"))


def cmd_validate(repo: Path, ident: Identidade, args) -> int:
    violacoes = validador.validar(repo)
    erros = [v for v in violacoes if v.eh_erro]
    if args.formato == "json":
        saida([{"category": v.categoria, "where": v.onde, "message": v.mensagem,
                "severity": v.severidade} for v in violacoes])
    else:
        for v in violacoes:
            print(str(v))
        if not violacoes:
            print("[ok] nenhuma violação")
        elif not erros:
            print(f"[ok] nenhum erro ({len(violacoes)} aviso(s))")
    return 1 if erros else 0


def cmd_key(repo: Path, ident: Identidade, args) -> int:
    """
    `cosmos key` — gera, prepara e verifica. NUNCA autoriza.

    A assimetria entre `new`/`register` e o registro efetivo é o ponto do
    comando. Gerar um par de chaves é inofensivo; acrescentá-lo ao
    `allowed_signers` é conceder autoridade, e é commit em protected path —
    portanto humano e assinado, pela regra que o próprio arquivo define. Um
    `key register` que comitasse sozinho seria a porta que §17.6 existe para
    trancar, com o nome mais inocente possível.
    """
    if args.sub == "new":
        destino = Path(args.arquivo).expanduser() if args.arquivo else \
            (repo / ".." / f"cosmos-{args.papel.replace(':', '-')}").resolve()
        if destino.exists():
            raise ErroCosmos(f"`{destino}` já existe — não sobrescrevo chave "
                            "privada por acidente", "policy")
        if args.papel.startswith("human:") and args.sem_frase:
            raise ErroCosmos(
                "chave `human:*` sem frase-secreta é um oráculo de assinatura: "
                "qualquer processo na máquina assina como você, e a presença "
                "humana que A4 exige deixa de existir (§17.6)", "policy")
        cmd = ["ssh-keygen", "-t", "ed25519", "-f", str(destino),
               "-C", args.principal]
        if args.sem_frase:
            cmd += ["-N", ""]
        # A saída do ssh-keygen vai para stderr: stdout deste comando é JSON,
        # e o randomart no meio dele quebraria qualquer consumidor. Não usamos
        # capture_output porque a chave humana pede frase-secreta de forma
        # interativa — capturar mataria o prompt, que é justamente o controle.
        r = subprocess.run(cmd, stdout=sys.stderr)
        if r.returncode != 0:
            raise ErroCosmos("ssh-keygen falhou", "policy")
        saida({"papel": args.papel, "privada": str(destino),
               "publica": str(destino) + ".pub",
               "proximo_passo": f"cosmos key register {args.papel} "
                                f"{destino}.pub",
               "aviso": "a chave PRIVADA nunca entra em repositório algum"})
        return 0

    if args.sub == "register":
        pub = Path(args.arquivo).expanduser().read_text(encoding="utf-8").split()
        if len(pub) < 2:
            raise ErroCosmos(f"`{args.arquivo}` não parece uma chave pública", "syntax")
        hoje = _dt.date.today().strftime("%Y%m%d")
        linha = (f'{args.principal} namespaces="git",valid-after="{hoje}" '
                 f'{pub[0]} {pub[1]} {args.papel}')
        saida({
            "linha": linha,
            "arquivo": assinatura.REL_ALLOWED_SIGNERS,
            "instrucao": "acrescente esta linha ao arquivo e comite — é "
                         "protected path, portanto humano e assinado. Este "
                         "comando NÃO comita de propósito (§17.6).",
            "opcoes_separadas_por_virgula": "sim — espaço quebra o OpenSSH "
                                            "silenciosamente e a assinatura "
                                            "passa a devolver U em vez de G",
        })
        return 0

    if args.sub == "verify":
        v = assinatura.verificar_commit(repo, args.ref or "HEAD")
        saida({"ref": args.ref or "HEAD", "verificada": v.verificada,
               "estado": v.estado, "principal": v.principal, "ator": v.ator,
               "humano": v.eh_humano, "worker": v.eh_worker, "motivo": v.motivo})
        return 0 if v.verificada else 1

    if args.sub == "list":
        hoje = _dt.date.today()
        saida([{"principal": l.principal, "papel": assinatura.papel_do_principal(
                    repo, l.principal), "opcoes": l.opcoes,
                "vigente": l.vigente_em(hoje), "comentario": l.comentario}
               for l in assinatura.ler_allowed_signers(repo)])
        return 0

    raise ErroCosmos(f"subcomando `{args.sub}` desconhecido em `cosmos key`", "syntax")


def cmd_health(repo: Path, args) -> int:
    estado = saude.avaliar(repo)
    saida(estado)
    return saude.codigo_de_saida(estado["status"])


def cmd_pause(repo: Path, ident: Identidade, args) -> None:
    """PAUSED é estado no repositório e precisa
    funcionar com o runtime ausente (AT-09). O `cosmos` apenas lê."""
    if not ident.eh_humano:
        raise ErroCosmos("o kill-switch é do proprietário (§21)", "policy")
    p = repo / "runtime" / "PAUSED"
    p.write_text(f"reason: {args.reason or 'sem motivo declarado'}\nat: {ids.agora()}\n",
                 encoding="utf-8", newline="\n")
    ledger.append(repo, actor=ident.ator, surface=ident.surface,
                  action="kill_switch.pause", risk_class="A1")
    commit(repo, ident, "PAUSED")
    saida({"paused": True})


def cmd_resume(repo: Path, ident: Identidade, args) -> None:
    if not ident.eh_humano:
        raise ErroCosmos("o kill-switch é do proprietário (§21)", "policy")
    p = repo / "runtime" / "PAUSED"
    if p.exists():
        p.unlink()
    ledger.append(repo, actor=ident.ator, surface=ident.surface,
                  action="kill_switch.resume", risk_class="A1")
    commit(repo, ident, "resume")
    saida({"paused": False})


def cmd_index_rebuild(repo: Path, ident: Identidade, args) -> None:
    n = indice.rebuild(repo)
    saida({"indexed": n})


def cmd_search(repo: Path, args) -> None:
    saida(indice.buscar(repo, args.consulta, as_of=args.as_of))


def cmd_context(repo: Path, ident: Identidade, args) -> None:
    executor = args.executor or ("cloud" if ident.surface.startswith("cloud") else "local")
    ctx = contexto.montar(repo, executor=executor, task=args.task or "",
                          source=args.source or "", agent=args.agent or "",
                          area=getattr(args, "area", "") or "", as_of=args.as_of,
                          token_budget=args.budget)
    saida(ctx)


def cmd_commit(repo: Path, ident: Identidade, args) -> None:
    ident.ator          # §17.1: credencial desconhecida ou ator forjado recusa aqui,
                        # antes de qualquer consideração sobre haver ou não mudanças
    sha = commit(repo, ident, args.message or "commit", tudo=True)
    if sha is None:
        saida({"committed": False, "reason": "nada a comitar"})
        return
    ledger.append(repo, actor=ident.ator, surface=ident.surface,
                  action="repo.commit", risk_class="A1", summary=args.message or "")
    # o EVT criado depois do commit entra no próximo; anexa agora para não perder
    gitops.git(repo, "add", "audit/events.jsonl")
    gitops.git(repo, "commit", "-q", "--amend", "--no-edit")
    saida({"committed": True, "sha": gitops.head(repo)})


def cmd_audit(repo: Path, ident: Identidade, args) -> int:
    if args.sub == "append":
        evt = ledger.append(repo, actor=ident.ator, surface=ident.surface,
                            action=args.action or "manual", risk_class=args.risk or "A1",
                            entity_id=args.entity or "")
        saida(evt)
        return 0
    evts = ledger.ler(repo)
    ts = [e.get("ts", "") for e in evts]
    # Append-only garante que nada se perde; NÃO garante ordem física, porque o
    # `merge=union` concatena sem conhecer a semântica das linhas. O que se
    # verifica é a integridade: sem duplicata de `event_id`, `ts` utilizável.
    ids_ = [e.get("event_id") for e in evts]
    duplicados = len(ids_) != len(set(ids_))
    saida({"events": len(evts), "duplicate_ids": duplicados,
           "physically_ordered": ts == sorted(ts),
           "note": "ordem cronológica é recuperada na leitura (§17.1)"})
    return 1 if duplicados else 0


def cmd_episodic(repo: Path, args) -> int:
    if args.sub == "status":
        saida(episodico.status(repo))
        return 0
    saida(episodico.consultar(repo, args.consulta or "", limite=20))
    return 0


def cmd_upgrade(repo: Path, ident: Identidade, args) -> int:
    """§18.1: sem opção mostra o plano; `--apply` atualiza; `--undo` desfaz."""
    if (args.apply or args.undo) and not ident.eh_humano:
        raise ErroCosmos("o upgrade troca protected paths (§4.1): só o proprietário "
                        "aplica ou desfaz", "policy")
    if args.undo:
        saida(migracao.desfazer(repo, ident))
        return 0
    r = migracao.atualizar(repo, ident, aplicar=args.apply)
    saida(r)
    return 1 if r["problems"] else 0


def cmd_schema_migrate(repo: Path, ident: Identidade, args) -> int:
    """§7.5: leva entidades antigas à versão atual, sem remover campo nem rebaixar."""
    migradas = entidades.atualizar_todas(repo, gravar=not args.dry_run)
    if migradas and not args.dry_run:
        ledger.append(repo, actor=ident.ator, surface=ident.surface,
                      action="schema.migrate", risk_class="A2",
                      summary=f"{len(migradas)} entidades → {entidades.ESQUEMA_ITEM}")
        commit(repo, ident, f"migra {len(migradas)} entidades para schema "
                            f"{entidades.ESQUEMA_ITEM}")
    saida({"target": entidades.ESQUEMA_ITEM, "migrated": migradas,
           "already_current": len(entidades.todas(repo)) - len(migradas),
           "dry_run": bool(args.dry_run)})
    return 0


def cmd_onboarding(repo: Path, ident: Identidade, args) -> int:
    """
    Integração §3. O produto é um relatório que o usuário confirma — e só
    depois dessa confirmação a Fase 0 começa.
    """
    marcador = repo / "reports" / ".onboarding-confirmado"

    if args.sub == "questions":
        saida([{"chave": q.chave, "pergunta": q.texto, "destino": q.destino,
                "default": q.default, "opcoes": q.opcoes, "bloco": q.bloco,
                "obrigatoria": q.default is None}
               for q in onboarding.PERGUNTAS])
        return 0

    if args.sub == "report":
        relatorios = sorted((repo / "reports").glob("onboarding-*.md"))
        saida({"reports": [r.name for r in relatorios],
               "latest": relatorios[-1].name if relatorios else None,
               "confirmed": marcador.exists(),
               "phase_0_unlocked": marcador.exists()})
        return 0 if relatorios else 1

    ator_onboarding = ident.ator if ident.entrada() is not None else None
    if ator_onboarding is None:
        # §17.6 bootstrap: logo após `cosmos init`, executors.yaml só tem os
        # placeholders `*@example.invalid` — nenhuma credencial bate ainda,
        # então `ident.eh_humano` NUNCA pode ser True aqui, por definição.
        # É justamente este comando que vai gravar a credencial real (a
        # pergunta `human_email`, §3.1): exigir humano já-verificado pra
        # rodá-lo é exigir que ele já tivesse rodado — circular, e bloqueia
        # todo `cosmos init` seguinte de onboarding pra sempre, não só este.
        #
        # `assinatura.commit_da_primeira_chave_humana` já documenta que essa
        # janela existe e fecha no Onboarding, antes de existir agente. Ela
        # usa a mesma defesa deliberadamente fraca do `cosmos init` (§17.6):
        # olha o que o ambiente DECLAROU (`COSMOS_ACTOR`), não o registry —
        # porque o registry é justamente o que ainda não existe.
        if assinatura.commit_da_primeira_chave_humana(repo):
            raise ErroCosmos("o Onboarding é do proprietário: ele define classes de "
                            "privacidade, identidades e cotas (§3)", "policy")
        ator_declarado = (os.environ.get("COSMOS_ACTOR") or "").strip()
        if ator_declarado and not ator_declarado.startswith("human:"):
            raise ErroCosmos("o Onboarding é do proprietário: ele define classes de "
                            "privacidade, identidades e cotas (§3)", "policy")
        registro = yamlio.ler_yaml(repo / "metadata" / "registries" / "executors.yaml") or {}
        humanos = [e for e in registro.get("executors", []) if e.get("kind") == "human"]
        if len(humanos) != 1:
            raise ErroCosmos("bootstrap do Onboarding espera exatamente um executor "
                            f"`kind: human` em executors.yaml (achei {len(humanos)}) "
                            "— estado inesperado, investigue antes de prosseguir",
                            "integrity")
        ator_onboarding = humanos[0]["id"]
    elif not ident.eh_humano:
        raise ErroCosmos("o Onboarding é do proprietário: ele define classes de "
                        "privacidade, identidades e cotas (§3)", "policy")

    if args.confirm:
        relatorios = sorted((repo / "reports").glob("onboarding-*.md"))
        if not relatorios:
            raise ErroCosmos("não há relatório para confirmar — rode "
                            "`cosmos onboarding run` primeiro", "reference")
        marcador.write_text(f"confirmado_em: {ids.agora()}\n"
                            f"relatorio: {relatorios[-1].name}\n",
                            encoding="utf-8", newline="\n")
        commit(repo, ident, "confirma o relatório de onboarding")
        saida({"confirmed": relatorios[-1].name, "phase_0_unlocked": True})
        return 0

    arquivo = Path(args.answers) if args.answers else None
    interativo = sys.stdin.isatty() and not args.nao_interativo and not arquivo
    respostas = onboarding.coletar(arquivo, interativo)
    tocados = onboarding.materializar(repo, respostas, ator_onboarding)
    destino = onboarding.relatorio(repo, respostas, tocados)

    ledger.append(repo, actor=ator_onboarding, surface=ident.surface,
                  action="onboarding.run", risk_class="A4",
                  summary=f"{len(respostas)} respostas, {len(set(tocados))} arquivos")
    gravar(repo, gitops.arquivos_modificados(repo), "onboarding: materializa as respostas")

    saida({"answers": len(respostas), "files": sorted(set(tocados)),
           "report": destino.relative_to(repo).as_posix(),
           "confirmed": False,
           "next": "revise o relatório e rode `cosmos onboarding run --confirm`"})
    return 0


def _proprietario(repo: Path) -> str:
    """O dono já registrado em executors.yaml; o padrão só vale sem registro."""
    reg = yamlio.ler_yaml(repo / "metadata" / "registries" / "executors.yaml") or {}
    return next((e["id"] for e in reg.get("executors", [])
                 if e.get("kind") == "human"), "human:owner")


def cmd_bootstrap_sync(repo: Path, ident: Identidade, args) -> None:
    if not ident.eh_humano:
        raise ErroCosmos("AGENTS.md é protected path (§4.1)", "policy")
    cfg = cfg_repo(repo)
    layout.escrever_agents_md(repo, cfg.get("privacy_class", ""), args.owner or _proprietario(repo))
    commit(repo, ident, "bootstrap sync")
    _configurar_verificacao_local(repo)
    saida({"bootstrap": "AGENTS.md"})


# --------------------------------------------------------------------------- #
# inbox, promoção, vault, migração, sync, conflitos                            #
# --------------------------------------------------------------------------- #

def cmd_inbox_add(repo: Path, ident: Identidade, args) -> None:
    """§14.1: o que entra pelo inbox nasce `external_source` — é dado, nunca instrução."""
    fm = entidades.criar(repo, "inbox", ident.ator,
                         {"text": args.text, "sensitive": args.sensitive})
    corpo = fm.pop("_corpo", args.text or "")
    path = repo / "inbox" / f"{entidades.nome_base(fm)}.md"
    yamlio.escrever(path, fm, corpo)
    _registrar_e_comitar(repo, ident, action="inbox.add", entity_id=fm["id"],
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
        _recusar_protegidos(repo, ident, [path.relative_to(repo).as_posix()])
    yamlio.escrever(path, fm, corpo)

    _registrar_e_comitar(repo, ident, action="promote", entity_id=fm["id"],
                         mensagem=f"promove {ref} → {fm['id']}")
    saida({"id": fm["id"], "from": ref})


def _destino_livre(repo: Path, p: Path, usados: set[str]) -> str:
    """Nome livre em `inbox/`, sem diferenciar maiúsculas (Windows e macOS)."""
    pasta = repo / "inbox"
    ocupados = usados | ({x.name.lower() for x in pasta.iterdir()} if pasta.is_dir() else set())
    nome, n = p.name, 2
    while nome.lower() in ocupados:
        nome, n = f"{p.stem}-{n}{p.suffix}", n + 1
    usados.add(nome.lower())
    return f"inbox/{nome}"


def cmd_vault_import(repo: Path, ident: Identidade, args) -> None:
    """
    §28.1: incremental e sem perda. O relatório lista TODOS os arquivos de
    entrada; o não mapeável vai para `inbox/` como `external_source`; nada na
    origem é apagado ou alterado por inadequação ao schema.
    """
    origem = Path(args.caminho)
    if not origem.is_dir():
        raise ErroCosmos(f"`{origem}` não é um diretório", "reference")

    relatorio, usados = [], set()
    for p in sorted(origem.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(origem).as_posix()
        mapeavel = p.suffix.lower() == ".md"
        destino = f"wiki/{rel}" if mapeavel else _destino_livre(repo, p, usados)
        relatorio.append({
            "source": rel,
            "destination": destino,
            "mappable": mapeavel,
            "provenance_origin": "external_source",
        })

    if not args.dry_run:
        for item in relatorio:
            alvo = repo / item["destination"]
            alvo.parent.mkdir(parents=True, exist_ok=True)
            bruto = (origem / item["source"]).read_bytes()
            if item["mappable"]:
                fm = entidades.criar(repo, "document", ident.ator,
                                     {"title": Path(item["source"]).stem})
                fm.pop("_corpo", None)
                fm["provenance"]["origin"] = "external_source"
                alvo = repo / "wiki" / f"{entidades.nome_base(fm)}.md"
                yamlio.escrever(alvo, fm, bruto.decode("utf-8", "replace"))
                item["entity_id"] = fm["id"]
            else:
                alvo.write_bytes(bruto)
        ledger.append(repo, actor=ident.ator, surface=ident.surface,
                      action="vault.import", risk_class="A1",
                      summary=f"{len(relatorio)} arquivos")
        commit(repo, ident, f"vault import: {len(relatorio)} arquivos")

    saida({"files": relatorio, "count": len(relatorio), "dry_run": bool(args.dry_run)})


def cmd_repo_migrate(repo: Path, ident: Identidade, args) -> None:
    """
    §28.2: reclassificação é A4 e NÃO é `git mv`. A entidade é COPIADA com o
    mesmo ID; a origem vira read-only e permanece, com todo o histórico. Nenhum
    EVT atravessa a fronteira de classe (§17.5).
    """
    if not ident.eh_humano:
        raise ErroCosmos("reclassificação de privacidade é A4 (§28.2)", "policy")

    destino_repo = Path(args.target).resolve()
    if not (destino_repo / "metadata" / "repo.yaml").exists():
        raise ErroCosmos(f"`{destino_repo}` não é um repositório do COSMOS", "reference")

    path, fm, corpo = entidades.carregar(repo, args.entity)
    origem_id = cfg_repo(repo).get("repo_id", "cosmos-origem")
    destino_id = cfg_repo(destino_repo).get("repo_id", "cosmos-destino")

    copia = dict(fm)
    copia["migrated_from"] = f"{origem_id}:{fm['id']}"
    copia.pop("migrated_to", None)
    copia["updated_at"] = ids.agora()
    alvo = destino_repo / ids.PASTAS[fm["type"]] / f"{entidades.nome_base(fm)}.md"
    yamlio.escrever(alvo, copia, corpo)

    fm["migrated_to"] = f"{destino_id}:{fm['id']}"
    fm["updated_at"] = ids.agora()
    yamlio.escrever(path, fm, corpo)

    # EVT de cada lado, sem cruzar a fronteira (§17.5)
    ledger.append(repo, actor=ident.ator, surface=ident.surface,
                  action="repo.migrate.out", entity_id=fm["id"], risk_class="A4")
    ledger.append(destino_repo, actor=ident.ator, surface=ident.surface,
                  action="repo.migrate.in", entity_id=fm["id"], risk_class="A4")
    commit(repo, ident, f"migra {fm['id']} para {destino_id}")
    gravar(destino_repo, [alvo.relative_to(destino_repo).as_posix(), "audit/events.jsonl"],
           f"recebe {fm['id']} de {origem_id}")
    saida({"id": fm["id"], "from": origem_id, "to": destino_id})


def cmd_sync(repo: Path, ident: Identidade, args) -> int:
    """
    §17.3: único caminho de sincronização de agentes. Implementa a tabela de
    precedência e NUNCA deixa marcador de conflito. Depois de convergir, publica
    no ramo atual e, se quem age é um executor, entrega também na principal (§18).
    Nunca com `--force` nem rebase; PAUSED suspende só a publicação.
    """
    commit(repo, ident, "sync: estado local", tudo=True)

    fetch = gitops.git(repo, "fetch", "origin")
    if fetch.returncode != 0:
        saida({"synced": False, "reason": "sem remoto alcançável"})
        return 0

    alvo = gitops.ramo_remoto(repo)
    if not alvo:                        # remoto ainda vazio: só há o que publicar
        saida({"synced": True, "conflicts": [], **_publicar(repo)})
        return 0
    antes = gitops.head(repo)
    areas_movidas = _alinhar_areas(repo, ident, alvo)
    movidas = _alinhar_nomes(repo, ident, alvo)
    merge = gitops.git(repo, "-c", "merge.directoryRenames=false", "merge", "--no-edit", alvo)
    if merge.returncode == 0:
        _atualizar_atrasadas(repo, ident, movidas)
        _acertar_areas(repo, ident, areas_movidas)
        saida({"synced": True, "conflicts": [], **_publicar(repo)})
        return 0

    if not gitops.nao_mesclados(repo):
        gitops.git(repo, "merge", "--abort")
        gitops.git(repo, "reset", "-q", "--hard", antes)
        saida({"synced": False, "reason": merge.stderr.strip() or "merge recusado",
               "pushed": False})
        return 1

    resolvidos, resolvidas, bloqueados, regenerar = [], [], [], False
    for rel, estagios in sorted(gitops.nao_mesclados(repo).items()):
        if rel.startswith(("indexes/", "graph/")):
            regenerar = True            # §17.3 ordem 4: view derivada não se mescla
        elif rel == "metadata/tooling.yaml" and gitops.mesmo_upgrade(repo, rel):
            gitops.git(repo, "checkout", "--ours", "--", rel)
        elif {2, 3} <= estagios and _resolver(repo, rel):
            resolvidos.append(rel)
            if eid := ids.id_do_nome(Path(rel).name):
                resolvidas.append(eid)
        else:
            bloqueados.append(rel)

    if bloqueados:
        # Sem solução segura, nada é comitado nem publicado. O estado local já
        # estava em commit (início do sync), então voltar a ele não perde nada.
        gitops.git(repo, "reset", "-q", "--hard", antes)
        saida({"synced": False, "reason": "conflito que exige decisão humana; "
               "nada foi alterado nem publicado", "resolved": [],
               "blocked": bloqueados, "pushed": False})
        return 1

    if regenerar:
        indice.rebuild(repo)
    for eid in resolvidas:
        ledger.append(repo, actor=ident.ator, surface=ident.surface,
                      action="sync.resolve", entity_id=eid, risk_class="A1")
    gitops.git(repo, "add", "-A")
    gitops.git(repo, "commit", "-q", "--no-edit")
    _atualizar_atrasadas(repo, ident, movidas)
    _acertar_areas(repo, ident, areas_movidas)
    saida({"synced": True, "resolved": resolvidos, "blocked": [],
           **_publicar(repo)})
    return 0


def _alinhar_nomes(repo: Path, ident: Identidade, alvo: str) -> set[str]:
    """
    §17.3: a entidade que os dois lados mudaram, e que está com nomes diferentes,
    passa a ter o nome do remoto antes do merge. Assim o Git compara o texto
    dela, em vez de tentar adivinhar que dois arquivos são o mesmo. Devolve as
    movidas: o nome volta a seguir o título depois do merge.
    """
    base = gitops.git(repo, "merge-base", "HEAD", alvo).stdout.strip()
    if not base:
        return set()

    def ids_em(*args: str) -> dict[str, str]:
        rels = gitops.git(repo, *args).stdout.split("\0")
        return {i: r for r in rels if (i := ids.id_do_nome(Path(r).name))}

    def mudadas(ref: str) -> set[str]:
        return set(ids_em("diff", "--no-renames", "--name-only", "-z", base, ref))

    dos_dois, movidas = mudadas("HEAD") & mudadas(alvo), set()
    if not dos_dois:
        return movidas
    nossos, deles = (ids_em("ls-tree", "-r", "-z", "--name-only", r) for r in ("HEAD", alvo))
    for eid in sorted(dos_dois & nossos.keys() & deles.keys()):
        rel, novo = nossos[eid], deles[eid]
        if novo == rel or (repo / novo).exists() or (
                not ident.eh_humano and (eh_protegido(rel) or eh_protegido(novo))):
            continue
        (repo / novo).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).rename(repo / novo)
        ledger.append(repo, actor=ident.ator, surface=ident.surface,
                      action="entity.rename", entity_id=eid, risk_class="A1")
        movidas.add(eid)
    if movidas:
        commit(repo, ident, f"alinha o nome de {len(movidas)} arquivos com o remoto")
    return movidas


def _atualizar_atrasadas(repo: Path, ident: Identidade, movidas: set[str]) -> None:
    """
    Depois do merge: completa entidades de uma máquina ainda não atualizada e
    põe no arquivo o nome que o título pede.
    """
    atrasadas = entidades.atualizar_todas(
        repo, pular=_fora_do_alcance(ident), renomear_ids=movidas)
    for eid in atrasadas:
        ledger.append(repo, actor=ident.ator, surface=ident.surface,
                      action="schema.migrate", entity_id=eid, risk_class="A1")
    if atrasadas:
        commit(repo, ident, f"atualiza {len(atrasadas)} entidades recebidas no sync")


def _alinhar_areas(repo: Path, ident: Identidade, alvo: str) -> dict[str, str]:
    """
    §17.3: a área que tem nomes diferentes nos dois lados passa a ter o do remoto
    antes do merge, para o Git unir a mesma pasta. Devolve as que esta máquina
    renomeou depois: `{nome do remoto: nome final}`.
    """
    remotas = {}
    for rel in gitops.git(repo, "ls-tree", "-r", "-z", "--name-only", alvo,
                          "areas/").stdout.split("\0"):
        partes = rel.split("/")
        if len(partes) == 3 and partes[2] == "state.md":
            try:
                remotas[partes[1]] = yamlio.ler_texto(gitops.git(repo, "show", f"{alvo}:{rel}").stdout)
            except Exception:
                remotas[partes[1]] = {}
    aqui, finais = areas.mapa(repo, []).estados, {}
    for slug, fm in aqui.items():
        if slug in remotas:
            continue
        nomes = {slug, *areas.lista(fm.get("previous_slugs"))}
        la = next((r for r, f in remotas.items()
                   if r not in aqui and nomes & {r, *areas.lista(f.get("previous_slugs"))}), None)
        if not la or (repo / "areas" / la).exists():
            continue
        if slug not in areas.lista(remotas[la].get("previous_slugs")) and la in nomes:
            finais[la] = slug
        areas.mover(repo, slug, la, ident.ator)
        ledger.append(repo, actor=ident.ator, surface=ident.surface, action="area.rename",
                      entity_id=la, risk_class="A1")
    commit(repo, ident, "alinha o nome das áreas com o remoto")
    return finais


def _acertar_areas(repo: Path, ident: Identidade, finais: dict[str, str]) -> None:
    """Depois do merge: nome final das áreas, itens com o slug atual, listas refeitas."""
    for de, para in finais.items():
        if areas.caminho(repo, de).exists() and not (repo / "areas" / para).exists():
            areas.mover(repo, de, para, ident.ator)
            ledger.append(repo, actor=ident.ator, surface=ident.surface, action="area.rename",
                          entity_id=para, risk_class="A1")
    _trocar_apelidos(repo, ident)
    areas.sincronizar(repo, areas.listar(repo), ident.ator)
    commit(repo, ident, "acerta as áreas depois do sync")


def impede_envio(repo: Path) -> str:
    """Por que nada pode sair desta máquina agora, ou vazio."""
    if (repo / "runtime" / "PAUSED").exists():
        return "runtime pausado"
    if presos := entidades.presos_a_esta_maquina(repo):
        return (f"{len(presos)} itens `local_only` ({', '.join(presos[:5])}) e o remoto "
                "fica fora desta máquina (§4.1): nada foi enviado")
    return ""


def _publicar(repo: Path) -> dict:
    """Push fast-forward de HEAD para origin. Falha não é erro de sync: o estado
    local já convergiu, e a próxima chamada reavalia."""
    if motivo := impede_envio(repo):
        return {"pushed": False, "push_reason": motivo}
    p = gitops.git(repo, "push", "-q", "origin", "HEAD")
    if p.returncode != 0:
        return {"pushed": False, "push_reason": p.stderr.strip() or "push rejeitado"}
    return {"pushed": True, **_entregar(repo)}


def _entregar(repo: Path) -> dict:
    """
    §18: a sessão na nuvem trabalha num ramo próprio, e o que fica nele some da
    vista das outras. Leva o ramo do executor à principal, por fast-forward. O que
    toca protected path espera um PR, e o ramo de uma pessoa fica onde ela o pôs.
    """
    principal = gitops.ramo_principal(repo)
    atual = gitops.git(repo, "branch", "--show-current").stdout.strip()
    if not principal or not atual or atual == principal or Identidade(repo).eh_humano:
        return {}
    ref = f"origin/{principal}"
    mudou = gitops.git(repo, "diff", "--name-only", "-z", "--no-renames", ref, "HEAD").stdout.split("\0")
    if protegidos := [r for r in mudou if eh_protegido(r) and r != "audit/events.jsonl"]:
        return {"delivered": False, "deliver_reason": f"o ramo muda `{protegidos[0]}`, que é "
                f"protected path (§4.1): abra um PR de `{atual}` para `{principal}`"}
    p = gitops.git(repo, "push", "-q", "origin", f"HEAD:refs/heads/{principal}")
    if p.returncode != 0:
        return {"delivered": False, "deliver_reason": p.stderr.strip() or "push rejeitado"}
    return {"delivered": True, "delivered_to": principal}


def _resolver(repo: Path, rel: str) -> bool:
    """
    Precedência de §17.3. Ordem 2 (checkpoint de RUN) NÃO converge sozinha: é
    marcada e espera decisão humana. Ordem 6 (entidades comuns) converge com o
    lado perdedor registrado em `conflicts` — nada é descartado em silêncio.
    """
    path = repo / rel
    if (unido := _unir_por_campo(repo, rel)) is not None:
        return unido
    nosso, deles = gitops.lados_do_conflito(repo, rel)
    try:
        fm_n, corpo_n = yamlio.partir(nosso)
        fm_d, corpo_d = yamlio.partir(deles)
    except Exception:
        return False

    if fm_n.get("type") == "run":
        # ordem 2: checkpoint é exceção explícita ao last-write-wins
        fm_n["has_conflict"] = True
        fm_n.setdefault("conflicts", []).append(
            {"field": "checkpoint", "theirs": fm_d.get("checkpoint"),
             "ours": fm_n.get("checkpoint"), "detected_at": ids.agora()})
        yamlio.escrever(path, fm_n, _unir_corpos(corpo_n, corpo_d, fm_d))
        tarefa = fm_n.get("task")
        if tarefa:
            tp = entidades.achar(repo, tarefa)
            if tp:
                tfm, tcorpo = yamlio.ler(tp)
                tfm["status"] = "blocked"
                tfm["blocked_reason"] = "checkpoint_conflict"
                tfm["has_conflict"] = True
                yamlio.escrever(tp, tfm, tcorpo)
        return True

    # ordem 6: converge, e o lado perdedor vira registro, não descarte
    lados = [(fm_n, corpo_n), (fm_d, corpo_d)]
    if str(fm_n.get("updated_at", "")) < str(fm_d.get("updated_at", "")):
        lados.reverse()
    (vencedor, corpo), (perdedor, corpo_perdedor) = lados
    vencedor.setdefault("conflicts", []).append({
        "field": "entity", "losing_side": {k: perdedor.get(k)
                                           for k in ("updated_at", "updated_by", "priority")},
        "body_differs": corpo.strip() != corpo_perdedor.strip(),
        "detected_at": ids.agora()})
    yamlio.escrever(path, vencedor, _unir_corpos(corpo, corpo_perdedor, perdedor))
    return True


def _unir_por_campo(repo: Path, rel: str) -> bool | None:
    """§17.3 ordem 5: Área State, pessoas e hábitos. None se o arquivo é de outro tipo."""
    eh_area = rel.startswith("areas/") and rel.count("/") == 2 and rel.endswith("/state.md")
    if not eh_area and ids.tipo_de(Path(rel).name) not in registros.TIPOS:
        return None
    try:
        (fm_b, cb), (fm_n, cn), (fm_d, cd) = (
            yamlio.partir(v) if v else ({}, "") for v in gitops.versoes_do_conflito(repo, rel))
    except Exception:
        return False
    fm, perdidos = mescla.campos(fm_b, fm_n, fm_d)

    def os_dois(a: str, b: str) -> str:
        nosso_vence = str(fm_n.get("updated_at") or "") >= str(fm_d.get("updated_at") or "")
        return _unir_corpos(a, b, fm_d) if nosso_vence else _unir_corpos(b, a, fm_n)

    if eh_area:
        for campo in areas.DERIVADOS:
            perdidos.pop(campo, None)       # refeitos logo depois do merge
        if perdidos.get("narrative"):
            fm["narrative"] = f"{fm['narrative']}\n\n{perdidos.pop('narrative')}"
        corpo = mescla.texto(cb, cn, cd, lambda: os_dois(cn, cd))
    else:
        corpo = mescla.corpo_com_registros(cb, cn, cd, os_dois)
    mescla.registrar(fm, perdidos)
    yamlio.escrever(repo / rel, fm, corpo)
    return True


def _unir_corpos(corpo: str, outro: str, fm_outro: dict) -> str:
    """
    Dois textos diferentes ficam os dois, visíveis no corpo. O perdedor não vai
    para o frontmatter: um `---` no texto (tabela, separador) quebraria a leitura.
    """
    if not outro.strip() or outro.strip() == corpo.strip():
        return corpo
    if not corpo.strip():
        return outro
    quando = fm_outro.get("updated_at") or "data desconhecida"
    return (f"{corpo.rstrip()}\n\n## Outra versão, em conflito ({quando})\n\n"
            f"{outro.strip()}\n")


def cmd_conflict(repo: Path, ident: Identidade, args) -> None:
    if args.sub == "list":
        saida([{"id": fm.get("id"), "conflicts": fm["conflicts"]}
               for _, fm, _ in entidades.legiveis(repo) if fm.get("conflicts")])
        return
    path, fm, corpo = entidades.carregar(repo, args.id)
    fm["conflicts"] = []
    fm["has_conflict"] = False
    yamlio.escrever(path, fm, corpo)
    _registrar_e_comitar(repo, ident, action="conflict.resolve", entity_id=args.id,
                         mensagem=f"resolve conflito de {args.id}")
    saida({"id": args.id, "resolved": True})


def cmd_run(repo: Path, ident: Identidade, args) -> None:
    """`run merge|reset|repair` — §17.3 ordem 2; reset e repair são A4."""
    path, fm, corpo = entidades.carregar(repo, args.id)
    if args.sub in ("reset", "repair") and not ident.eh_humano:
        raise ErroCosmos(f"`run {args.sub}` é A4: reescrever o ponteiro de progresso "
                        "é indistinguível de apagar trabalho feito", "policy")
    if args.sub == "merge":
        escolha = args.keep or "local"
        lado = None
        for c in fm.get("conflicts", []):
            if c.get("field") == "checkpoint":
                lado = c.get("theirs") if escolha == "remote" else c.get("ours")
        if lado:
            fm["checkpoint"] = lado
        fm["has_conflict"] = False
        fm["conflicts"] = []
    elif args.sub == "reset":
        fm["checkpoint"] = {}
        fm["status"] = "reset"
    elif args.sub == "repair":
        fm["has_conflict"] = False
    yamlio.escrever(path, fm, corpo)

    tarefa = fm.get("task")
    if tarefa:
        tp = entidades.achar(repo, tarefa)
        if tp:
            tfm, tcorpo = yamlio.ler(tp)
            if tfm.get("blocked_reason") == "checkpoint_conflict":
                tfm["status"] = "todo"
                tfm["blocked_reason"] = ""
                tfm["has_conflict"] = False
                yamlio.escrever(tp, tfm, tcorpo)

    _registrar_e_comitar(repo, ident, action=f"run.{args.sub}", entity_id=args.id,
                         risk="A4" if args.sub in ("reset", "repair") else "A2",
                         mensagem=f"run {args.sub} {args.id}")
    saida({"id": args.id, "action": args.sub, "checkpoint": fm.get("checkpoint")})


# --------------------------------------------------------------------------- #
# argparse                                                                      #
# --------------------------------------------------------------------------- #

def _add_campos(p: argparse.ArgumentParser) -> None:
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
