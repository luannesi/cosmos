"""Juntar o que foi feito em mais de um lugar: sincronizar, resolver diferenças e entregar execuções (Acervo §12)."""
from __future__ import annotations

from pathlib import Path

from . import areas, entidades, gitops, ids, indice, ledger, mescla, registros, yamlio
from .cmd_itens import fora_do_alcance, trocar_apelidos
from .gravacao import commit, registrar_e_comitar, saida
from .repo import ErroCosmos, Identidade, eh_protegido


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
        repo, pular=fora_do_alcance(ident), renomear_ids=movidas)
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
    trocar_apelidos(repo, ident)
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
    registrar_e_comitar(repo, ident, action="conflict.resolve", entity_id=args.id,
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

    registrar_e_comitar(repo, ident, action=f"run.{args.sub}", entity_id=args.id,
                         risk="A4" if args.sub in ("reset", "repair") else "A2",
                         mensagem=f"run {args.sub} {args.id}")
    saida({"id": args.id, "action": args.sub, "checkpoint": fm.get("checkpoint")})
