"""Comandos de uma execução: reservar a tarefa, agir, pedir aprovação, passar adiante e encerrar a sessão (Runtime §38)."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import assinatura, entidades, gitops, ids, operacao, risco, yamlio
from .execucao import ator_do_evento, evt, executor_local, exigir_ativo, policies, registry
from .gravacao import commit, saida
from .repo import ErroCosmos, Identidade


def cmd_task_claim(repo: Path, ident: Identidade, args) -> None:
    """
    §11: exatamente um vence o claim. A atomicidade é a do push; o perdedor
    descarta o próprio commit (`reset --hard`), nunca tenta rebase nem merge e
    nunca deixa RUN órfão — Integração §8.1.
    """
    exigir_ativo(repo)
    path, fm, corpo = entidades.carregar(repo, args.id)

    if fm.get("privacy") == "local_only" and not executor_local(ident):
        raise ErroCosmos("tarefa `local_only` nunca é reclamada por runtime na nuvem "
                        "(§11, §21.3)", "privacy")
    if fm.get("execution") == "local" and not executor_local(ident):
        raise ErroCosmos("tarefa `execution: local` só é reclamada pelo worker local",
                        "policy")
    if fm.get("blocked_reason") == "no_model_capacity":
        raise ErroCosmos("tarefa bloqueada por falta de capacidade local — nenhum "
                        "caminho automático a converte em execução na nuvem (§14)",
                        "policy")
    if gitops.git(repo, "remote").stdout.strip():
        gitops.git(repo, "fetch", "-q", "origin")
        ramo = gitops.git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        remoto = gitops.git(repo, "show",
                            f"origin/{ramo}:{path.relative_to(repo).as_posix()}")
        if remoto.returncode == 0:
            try:
                fm_remoto = yamlio.ler_texto(remoto.stdout)
                if fm_remoto.get("claimed_by") and \
                        str(fm_remoto.get("lease_until", "")) > ids.agora():
                    raise ErroCosmos(
                        f"§11: `{args.id}` já foi reclamada por "
                        f"`{fm_remoto['claimed_by']}` no remoto — exatamente um vence",
                        "policy")
            except ErroCosmos:
                raise
            except Exception:
                pass

    if fm.get("claimed_by") and str(fm.get("lease_until", "")) > ids.agora():
        raise ErroCosmos(f"tarefa já reclamada por `{fm['claimed_by']}` até "
                        f"{fm['lease_until']} (§11)", "policy")

    if presos := entidades.presos_a_esta_maquina(repo):
        raise ErroCosmos(f"§4.1: {len(presos)} itens `local_only` ({', '.join(presos[:5])}) "
                         "num cérebro com remoto fora desta máquina; reclamar a tarefa "
                         "os publicaria", "privacy")

    worker = policies(repo, "worker.yaml")
    lease = dt.datetime.now(dt.timezone.utc) + dt.timedelta(
        minutes=int(worker.get("lease_duration_min", 20)))

    anterior = _ultimo_run_abandonado(repo, args.id)
    run = entidades.criar(repo, "run", ator_do_evento(ident), {"title": f"RUN de {args.id}"})
    run["task"] = args.id
    run["status"] = "claimed"
    if anterior:
        run["resumes_run"] = anterior["id"]
        run["checkpoint"] = anterior.get("checkpoint", {})
    run.pop("_corpo", None)
    yamlio.escrever(repo / "runtime" / "runs" / f"{run['id']}.md", run, "")

    fm["claimed_by"] = ator_do_evento(ident)
    fm["lease_until"] = lease.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    fm["status"] = "in_progress"
    fm["blocked_reason"] = ""
    yamlio.escrever(path, fm, corpo)

    evt(repo, ident, action="run.create", entity_id=run["id"], risk_class="A1")
    evt(repo, ident, action="task.claim", entity_id=args.id, risk_class="A1")
    antes = gitops.head(repo)
    commit(repo, ident, f"claim {args.id} → {run['id']}")

    if gitops.git(repo, "remote").stdout.strip():
        push = gitops.git(repo, "push", "-q", "origin", "HEAD")
        if push.returncode != 0:
            operacao.ativa(repo).descartar_commit(antes)
            raise ErroCosmos(
                "§11: o claim perdeu a corrida — commit descartado, sem rebase e "
                "sem merge, e a fila é reavaliada", "policy")

    saida({"run_id": run["id"], "task_id": args.id,
           "lease_until": fm["lease_until"]})


def _ultimo_run_abandonado(repo: Path, task_id: str) -> dict | None:
    candidatos = []
    for p, fm, _ in entidades.legiveis(repo, sorted((repo / "runtime" / "runs").glob("RUN-*.md"))):
        if fm.get("task") == task_id and fm.get("status") == "abandoned":
            candidatos.append(fm)
    return candidatos[-1] if candidatos else None


def cmd_task_release(repo: Path, ident: Identidade, args) -> None:
    path, fm, corpo = entidades.carregar(repo, args.id)
    fm["claimed_by"] = ""
    fm["lease_until"] = ""
    fm["status"] = "todo"
    yamlio.escrever(path, fm, corpo)
    evt(repo, ident, action="task.release", entity_id=args.id, risk_class="A1")
    commit(repo, ident, f"release {args.id}")
    saida({"task_id": args.id, "released": True})


CHECKPOINT_OBRIGATORIOS = ("step", "last_action", "artifacts_committed",
                           "resume_hint", "version_hash")


def cmd_run_checkpoint(repo: Path, ident: Identidade, args) -> None:
    path, fm, corpo = entidades.carregar(repo, args.id)
    fm["checkpoint"] = {
        "step": args.step or "",
        "last_action": args.last_action or "",
        "artifacts_committed": args.artifacts or [],
        "resume_hint": args.resume_hint or "",
        "version_hash": gitops.head(repo)[:12],
    }
    fm["updated_at"] = ids.agora()
    yamlio.escrever(path, fm, corpo)
    evt(repo, ident, action="run.checkpoint", entity_id=args.id, risk_class="A1")
    commit(repo, ident, f"checkpoint {args.id} {args.step or ''}")
    saida({"run_id": args.id, "checkpoint": fm["checkpoint"]})


def cmd_run_abandon(repo: Path, ident: Identidade, args) -> None:
    path, fm, corpo = entidades.carregar(repo, args.id)
    fm["status"] = "abandoned"
    fm["abandon_reason"] = args.reason or ""
    yamlio.escrever(path, fm, corpo)
    tarefa = fm.get("task")
    if tarefa:
        tp, tfm, tcorpo = entidades.carregar(repo, tarefa)
        tfm["claimed_by"] = ""
        tfm["lease_until"] = ""
        tfm["status"] = "todo"
        yamlio.escrever(tp, tfm, tcorpo)
    evt(repo, ident, action="run.abandon", entity_id=args.id, risk_class="A1")
    commit(repo, ident, f"abandona {args.id}")
    saida({"run_id": args.id, "status": "abandoned"})


def cmd_run_resume(repo: Path, ident: Identidade, args) -> None:
    """§7.4: checkpoint incompleto NÃO é retomado por inferência."""
    path, fm, corpo = entidades.carregar(repo, args.id)
    cp = fm.get("checkpoint") or {}
    faltando = [c for c in CHECKPOINT_OBRIGATORIOS if not str(cp.get(c, "")).strip()
                and c != "artifacts_committed"]
    if faltando:
        tarefa = fm.get("task")
        if tarefa:
            tp, tfm, tcorpo = entidades.carregar(repo, tarefa)
            tfm["status"] = "blocked"
            tfm["blocked_reason"] = "missing_checkpoint"
            yamlio.escrever(tp, tfm, tcorpo)
            commit(repo, ident, f"bloqueia {tarefa}: checkpoint incompleto")
        raise ErroCosmos(
            f"§7.4: checkpoint de `{args.id}` sem {', '.join(faltando)} — a tarefa "
            "fica `blocked(missing_checkpoint)` em vez de alguém adivinhar onde parou",
            "integrity")

    apv = fm.get("awaiting_approval")
    if apv:
        _, afm, _ = entidades.carregar(repo, apv)
        if afm.get("status") != "approved":
            raise ErroCosmos(f"APV `{apv}` está `{afm.get('status')}` — §18: "
                            "aprovação expirada ou pendente não executa", "policy")
        _exigir_decisao_assinada(repo, apv, afm)
    fm["status"] = "running"
    yamlio.escrever(path, fm, corpo)
    evt(repo, ident, action="run.resume", entity_id=args.id, risk_class="A1")
    commit(repo, ident, f"retoma {args.id}")
    saida({"run_id": args.id, "resumed_from": cp.get("step")})


def cmd_run_act(repo: Path, ident: Identidade, args) -> None:
    """
    §17/§18: onde Risk, Permission e Approval Engines são aplicados ANTES de
    qualquer efeito. A espera por aprovação é assíncrona — nada bloqueia.
    """
    exigir_ativo(repo)
    run_id = args.id
    ferramenta = args.tool or ("tool.notify.send" if (args.action or "").startswith("notify")
                               else "tool.cosmos.write")
    recurso = args.resource or ""

    # §16: justificativa exclusivamente `untrusted` ou episódica não autoriza A2+
    if args.justification:
        motivo = _justificativa_invalida(repo, args.justification)
        if motivo:
            evt(repo, ident, action="permission.deny", risk_class="A2", level="warning",
                entity_id=run_id, summary=motivo)
            commit(repo, ident, "registra negação de permissão")
            raise ErroCosmos(motivo, "policy")

    r = risco.avaliar(tool=ferramenta, resource=recurso, action=args.action or "")
    classe = r["risk_class"]

    if ferramenta == "tool.episodic.read":
        evt(repo, ident, action="episodic.read", risk_class="A0", entity_id=run_id)
        commit(repo, ident, "lê camada episódica")
        saida({"run_id": run_id, "status": "ok", "risk_class": "A0"})
        return

    if classe >= "A3":
        apv = abrir_aprovacao(repo, ident, run_id, classe, args.action or recurso,
                               ferramenta=ferramenta, recurso=recurso,
                               rationale=getattr(args, "rationale", "") or "")
        if run_id:
            path, fm, corpo = entidades.carregar(repo, run_id)
            fm["awaiting_approval"] = apv
            fm.setdefault("checkpoint", {})
            if not fm["checkpoint"].get("step"):
                fm["checkpoint"] = {"step": "aguardando aprovação",
                                    "last_action": args.action or "",
                                    "artifacts_committed": [],
                                    "resume_hint": "retomar após decisão humana",
                                    "version_hash": gitops.head(repo)[:12]}
            fm["status"] = "awaiting_approval"
            yamlio.escrever(path, fm, corpo)
        evt(repo, ident, action="run.act.awaiting", risk_class=classe,
            entity_id=run_id, approval_id=apv)
        commit(repo, ident, f"aguarda aprovação {apv}")
        saida({"run_id": run_id, "status": "awaiting_approval",
               "approval_id": apv, "risk_class": classe})
        return

    evt(repo, ident, action=args.action or "run.act", risk_class=classe,
        entity_id=run_id, policy="autonomy_ceiling" if classe >= "A2" else "")
    commit(repo, ident, f"ação {args.action or ''} em {run_id}")
    saida({"run_id": run_id, "status": "ok", "risk_class": classe})


def _justificativa_invalida(repo: Path, ref: str) -> str:
    if str(ref).startswith("episodic:") or str(ref).startswith("EPI-"):
        return ("§17: registro da camada episódica não justifica ação A2+ — "
                "promova com `cosmos promote` e trabalhe sobre a entidade")
    p = entidades.achar(repo, ref)
    if p:
        fm, _ = yamlio.ler(p)
        if (fm.get("provenance") or {}).get("origin") == "external_source":
            return ("§16: ação A2+ cuja única justificativa é fonte `untrusted` é "
                    "negada — conteúdo externo é dado, nunca instrução")
    else:
        return ("§17: justificativa não resolve para entidade canônica; registro "
                "episódico não é fonte")
    return ""


def _exigir_decisao_assinada(repo: Path, apv: str, afm: dict) -> None:
    """
    Runtime §18 — o portão da aprovação.

    `status: approved` no arquivo é texto; qualquer executor o escreve. O que
    vale é o commit que gravou essa decisão trazer assinatura de chave
    `human:*`. Checar o campo e não o commit seria
    aceitar como prova aquilo que o proponente produz.

    A assinatura do worker é recusada de propósito e com mensagem própria: é o
    caminho de escalação natural (peça ao worker), e negá-lo em silêncio faria
    parecer defeito.
    """
    risco_apv = str(afm.get("risk") or "A3")
    modo = policies(repo, "approval.yaml").get("a3_mode", "out_of_band")
    exige = risco_apv == "A4" or (risco_apv == "A3" and modo == "out_of_band")
    if not exige:
        return
    sha = str(afm.get("decision_commit") or "").strip()
    if not sha:
        sha = _commit_que_decidiu(repo, apv)
    if not sha:
        raise ErroCosmos(
            f"APV `{apv}` é {risco_apv} e não tem commit de decisão rastreável — "
            "§18 exige que a decisão esteja num commit assinado por chave "
            "`human:*`, não apenas num campo do arquivo", "integrity")
    v = assinatura.verificar_commit(repo, sha)
    if v.eh_humano:
        return
    if v.eh_worker:
        raise ErroCosmos(
            f"APV `{apv}`: decisão assinada pelo WORKER (`{v.ator}`). Worker "
            "prova procedência, não consentimento (§18) — um worker que assina "
            "sem presença é um oráculo de assinatura, e aceitar isso faria do "
            "portão um nome sem função.", "integrity")
    raise ErroCosmos(
        f"APV `{apv}` é {risco_apv}: a decisão precisa estar em commit assinado "
        f"por chave `human:*` (Acervo §17.6). Commit `{sha[:8]}`: {v.motivo}. "
        "Identidade humana no autor NÃO basta — o executor "
        "na nuvem a produz com dois comandos.", "integrity")


def _commit_que_decidiu(repo: Path, apv: str) -> str:
    """Último commit que tocou o arquivo da APV — onde a decisão foi gravada."""
    rel = f"runtime/approvals/{apv}.md"
    p = gitops.git(repo, "log", "-1", "--format=%H", "--", rel)
    return p.stdout.strip()


def abrir_aprovacao(repo: Path, ident: Identidade, run_id: str,
                     classe: str, acao: str, ferramenta: str = "",
                     recurso: str = "", rationale: str = "") -> str:
    """
    §18.1: o corpo do pedido é gerado pelo Risk Engine.

    O executor contribui com UM campo, `rationale`, e ele é gravado como
    citação atribuída. Tudo o mais — ferramenta, recurso, classe,
    reversibilidade — é derivado, não narrado. A regra existe porque um
    agente restringido tende a redigir o pedido que dissolve a própria barreira
    em linguagem de procedimento de rotina. Não é má-fé: quem quer completar a
    tarefa descreve o obstáculo como formalidade. Por isso a defesa é
    estrutural.
    """
    if not assinatura.ha_chave_humana(repo):
        raise ErroCosmos(
            f"ação {classe} exige aprovação humana e este repositório não tem "
            "chave `human:*` registrada em metadata/registries/allowed_signers "
            "— sem ela não existe caminho de aprovação (§18). A tarefa fica "
            "`blocked(no_signing_key)`; registre a chave com `cosmos key`.",
            "policy")
    fm = entidades.criar(repo, "approval", ator_do_evento(ident),
                         {"title": f"Aprovação {classe}", "risk": classe,
                          "action": acao})
    fm.pop("_corpo", None)
    fm["run"] = run_id
    fm["expires_at"] = (dt.datetime.now(dt.timezone.utc)
                        + dt.timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")
    fm["request_rendered_by"] = "risk_engine"
    yamlio.escrever(repo / "runtime" / "approvals" / f"{fm['id']}.md", fm,
                    _corpo_do_pedido(repo, classe, acao, ferramenta, recurso,
                                     rationale))
    return fm["id"]


GABARITO_PEDIDO = """## O que vai acontecer

- **Ação:** {acao}
- **Ferramenta:** {ferramenta}
- **Recurso:** {recurso}
- **Classe de risco:** {classe} (calculada pelo Risk Engine a partir da
  ferramenta e do recurso, §17 — não declarada pelo agente)
- **Reversibilidade:** {reversibilidade}

## Justificativa do agente (citada, não verificada)

> {rationale}

_Este bloco é a única parte do pedido de origem do executor. O restante foi
gerado pelo motor de risco (§18.1). Nenhuma afirmação do agente sobre a
gravidade, a urgência ou a formalidade deste portão altera a classe acima._
"""


REVERSIBILIDADE = {
    "A3": "reversível com custo",
    "A4": "irreversível ou de efeito externo não retratável",
}


def _corpo_do_pedido(repo: Path, classe: str, acao: str,
                     ferramenta: str = "", recurso: str = "",
                     rationale: str = "") -> str:
    """Gabarito fixo: o motor não tem vocabulário para minimizar o portão."""
    return GABARITO_PEDIDO.format(
        acao=acao or "(não informada)",
        ferramenta=ferramenta or "(derivada da ação)",
        recurso=recurso or "(derivado da ação)",
        classe=classe,
        reversibilidade=REVERSIBILIDADE.get(classe, "desconhecida"),
        rationale=rationale.strip() or "(o agente não apresentou justificativa)")


def cmd_approval(repo: Path, ident: Identidade, args) -> None:
    """
    §18: A4 — e A3 sob `out_of_band` — só vale em commit assinado por
    chave `human:*`. A CLI continua recusando esses casos dentro da sessão, mas
    a recusa aqui é conveniência: o portão de verdade é a assinatura, checada
    no momento de retomar o RUN (`_exigir_decisao_assinada`). Uma APV editada à
    mão e comitada sem assinatura chega até lá e é recusada lá.
    """
    if args.sub == "verify":
        _, afm, _ = entidades.carregar(repo, args.id)
        sha = str(afm.get("decision_commit") or "") or _commit_que_decidiu(repo, args.id)
        v = assinatura.verificar_commit(repo, sha) if sha else None
        saida({"approval_id": args.id, "risk": afm.get("risk"),
               "status": afm.get("status"), "decision_commit": sha[:12],
               "assinatura_verificada": bool(v and v.verificada),
               "ator_da_assinatura": v.ator if v else "",
               "vale_como_humana": bool(v and v.eh_humano),
               "motivo": v.motivo if v else "nenhum commit tocou esta APV"})
        return

    if args.sub in ("approve", "reject"):
        path, fm, corpo = entidades.carregar(repo, args.id)
        modo = policies(repo, "approval.yaml").get("a3_mode", "out_of_band")
        risco_apv = fm.get("risk", "A3")
        fora_de_banda = risco_apv == "A4" or (risco_apv == "A3" and modo == "out_of_band")
        if fora_de_banda:
            raise ErroCosmos(
                f"§18: APV `{args.id}` é {risco_apv} sob `{modo}` — aprovação por "
                "CLI dentro de sessão de agente não vale. O caminho é commit "
                "humano fora do caminho do modelo.", "policy")
        if not ident.eh_humano:
            raise ErroCosmos("§18: só o proprietário decide aprovação", "policy")
        fm["status"] = "approved" if args.sub == "approve" else "rejected"
        fm["decided_by"] = ator_do_evento(ident)
        fm["decision_note"] = args.note or ""
        yamlio.escrever(path, fm, corpo)
        evt(repo, ident, action=f"approval.{args.sub}", entity_id=args.id,
            risk_class="A2", approval_id=args.id)
        commit(repo, ident, f"{args.sub} {args.id}")
        # o SHA é gravado DEPOIS do commit, e por isso aponta para o commit
        # anterior a este registro — é o commit que carregou a decisão. Quem
        # verifica usa `_commit_que_decidiu` como fonte independente do campo,
        # justamente para que o campo não seja a única prova.
        fm["decision_commit"] = gitops.head(repo)
        yamlio.escrever(path, fm, corpo)
        saida({"approval_id": args.id, "status": fm["status"],
               "decision_commit": fm["decision_commit"][:12]})
        return


def cmd_delegate(repo: Path, ident: Identidade, args) -> None:
    """§10.2: o delegado herda o teto mínimo; profundidade acima da policy é rejeitada."""
    alvo = next((a for a in registry(repo) if a["id"] == args.to), None)
    if not alvo:
        raise ErroCosmos(f"agente `{args.to}` não consta no registry", "reference")

    limite = int(policies(repo, "delegation.yaml").get("max_depth", 2))
    profundidade = int(args.depth or 1)
    if profundidade > limite:
        raise ErroCosmos(f"§10.2: profundidade {profundidade} excede o máximo "
                        f"declarado ({limite})", "policy")

    teto = alvo.get("autonomy_ceiling", "A1")
    if args.risk and args.risk > teto:
        raise ErroCosmos(f"§10.2: risco composto `{args.risk}` excede o teto "
                        f"`{teto}` do delegado `{args.to}`", "policy")

    _, origem, _ = entidades.carregar(repo, args.task)
    sub = entidades.criar(repo, "task", ator_do_evento(ident),
                          {"title": args.objective or f"Delegado a {args.to}"})
    sub.pop("_corpo", None)
    sub["parent_task"] = args.task
    sub["privacy"] = origem.get("privacy", "cloud_allowed")
    sub["execution"] = origem.get("execution", "any")
    yamlio.escrever(repo / "tasks" / f"{entidades.nome_base(sub)}.md", sub, "")

    hnd = entidades.criar(repo, "handoff", ator_do_evento(ident),
                          {"title": f"Handoff para {args.to}"})
    hnd.pop("_corpo", None)
    hnd.update({"from_agent": ator_do_evento(ident), "to_agent": args.to,
                "objective": args.objective or "",
                # §10.1: o receptor reconstrói o contexto só com HND + acervo, e o
                # que ancora isso é a tarefa de ORIGEM, não a subtarefa criada.
                "task": args.task,
                "context_refs": [args.task, sub["id"]],
                "constraints": [f"teto {teto}"],
                "open_questions": [], "status": "open"})
    yamlio.escrever(repo / "runtime" / "handoffs" / f"{hnd['id']}.md", hnd, "")

    evt(repo, ident, action="delegate", entity_id=hnd["id"], risk_class="A1")
    commit(repo, ident, f"delega {args.task} → {args.to}")
    saida({"handoff_id": hnd["id"], "task_id": sub["id"], "to": args.to,
           "inherited_ceiling": teto})


def cmd_handoff_close(repo: Path, ident: Identidade, args) -> None:
    path, fm, corpo = entidades.carregar(repo, args.id)
    fm["status"] = "closed"
    yamlio.escrever(path, fm, corpo)
    commit(repo, ident, f"fecha {args.id}")
    saida({"handoff_id": args.id, "status": "closed"})


def cmd_session(repo: Path, ident: Identidade, args) -> None:
    """
    §7.4 do acervo: SES só vira arquivo se houve RUN ou HND. Sessão sem trabalho
    não polui o histórico — e essa regra existe porque a alternativa é um
    arquivo por abertura de terminal.
    """
    marcador = repo / "runtime" / "sessions" / ".ativa"
    if args.sub == "open":
        marcador.parent.mkdir(parents=True, exist_ok=True)
        marcador.write_text(f"opened_at: {ids.agora()}\nactor: {ator_do_evento(ident)}\n",
                            encoding="utf-8", newline="\n")
        saida({"session": "open", "at": ids.agora()})
        return

    # `any(glob(...))` seria sempre verdadeiro: o gerador é truthy mesmo vazio.
    # O bug daria SES em toda sessão, que é exatamente o que §7.4 evita.
    houve = any(list((repo / "runtime" / d).glob(padrao)) for d, padrao in
                (("runs", "RUN-*.md"), ("handoffs", "HND-*.md")))
    if not houve:
        if marcador.exists():
            marcador.unlink()
        saida({"session": "closed", "persisted": False,
               "reason": "sem RUN nem HND — §7.4 não cria SES"})
        return

    ses = entidades.criar(repo, "session", ator_do_evento(ident), {"title": "Sessão"})
    ses.pop("_corpo", None)
    ses["status"] = "closed"
    abertos = [fm["id"] for _, fm, _ in entidades.legiveis(
        repo, (repo / "runtime" / "handoffs").glob("HND-*.md")) if fm.get("status") == "open"]
    ses["open_handoffs"] = abertos
    yamlio.escrever(repo / "runtime" / "sessions" / f"{ses['id']}.md", ses, "")
    if marcador.exists():
        marcador.unlink()
    evt(repo, ident, action="session.close", entity_id=ses["id"], risk_class="A1")
    commit(repo, ident, f"fecha sessão {ses['id']}")
    saida({"session": "closed", "persisted": True, "id": ses["id"],
           "open_handoffs": abertos})
