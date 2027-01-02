"""Comandos do cérebro inteiro: criar, conferir, atualizar, pausar, buscar, montar contexto e abrir o painel (Acervo §21)."""
from __future__ import annotations

import datetime as _dt
import os
import subprocess
import sys
from pathlib import Path

from . import (assinatura, contexto, entidades, episodico, gitops, ids, indice, layout, ledger, mapa, migracao,
    onboarding, saude, validador, yamlio)
from .gravacao import commit, gravar, saida
from .repo import ErroCosmos, Identidade, cfg_repo, eh_protegido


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
    saida(indice.buscar(repo, args.consulta, as_of=args.as_of, area=args.area or "", tipo=args.type or "",
                        desde=args.since or "", ate=args.until or ""))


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
