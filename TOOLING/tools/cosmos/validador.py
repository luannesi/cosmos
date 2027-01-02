"""
Validador (Acervo §20).

Categorias: syntax, schema, reference, semantic, integrity, policy, privacy.

Identidade Git é atribuição, não autoridade: `_identidade()` produz sobretudo
avisos, e quem decide autorização é `_assinatura()`.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import anexos, areas, assinatura, campos, entidades, gitops, ids, ledger, registros, yamlio
from .repo import ErroCosmos, eh_protegido, nuvem_alcanca

RESERVADOS_WIN = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | \
                 {f"LPT{i}" for i in range(1, 10)}
PROIBIDOS_WIN = set('<>:"|?*')

# Conferidos aqui embaixo, com mensagem e severidade próprias.
COM_REGRA_AQUI = {"authority", "blocked_reason", "privacy", "times_per_week"}

CONFIG_DIRS = ("runtime/policies", "metadata/policies", "metadata/registries", "metadata")


class Violacao:
    """
    `severidade` separa fronteira de sinal.

    Identidade Git não é fronteira, mas a anomalia "identidade de executor sem
    trailer" vale alguma coisa: um executor bem-comportado sempre
    põe o trailer, e a ausência indica defeito de implementação ou caminho de
    escrita não governado. Ignorá-la perderia o sinal; tratá-la como erro
    mentiria sobre a garantia. Avisos são reportados e não reprovam.
    """

    def __init__(self, categoria: str, mensagem: str, onde: str = "",
                 severidade: str = "erro"):
        self.categoria, self.mensagem, self.onde = categoria, mensagem, onde
        self.severidade = severidade

    @property
    def eh_erro(self) -> bool:
        return self.severidade == "erro"

    def __str__(self) -> str:
        marca = "" if self.eh_erro else " (aviso)"
        base = f"[{self.categoria}]{marca}"
        return f"{base} {self.onde}: {self.mensagem}" if self.onde \
            else f"{base} {self.mensagem}"


class Historico:
    """O histórico lido uma vez para todas as regras, e não um processo do Git por commit."""

    def __init__(self, repo: Path):
        self.repo = repo
        self.commits = gitops.commits(repo)
        self._arquivos = gitops.arquivos_por_commit(repo)
        self._ledger_cresceu = gitops.so_acrescentou(repo, "audit/events.jsonl")

    def tocados(self, commit: dict) -> list[str]:
        return self._arquivos.get(commit["hash"], [])

    def protegidos(self, commit: dict) -> list[str]:
        """Os protected paths do commit, fora o ledger que só cresceu."""
        return [rel for rel in self.tocados(commit)
                if eh_protegido(rel) and not self._crescimento_do_ledger(commit["hash"], rel)]

    def _crescimento_do_ledger(self, sha: str, rel: str) -> bool:
        """
        `audit/events.jsonl` está em protected paths, mas cresce por todo executor.

        O que o caminho de escrita recusa (`_recusar_protegidos`) é REESCRITA, não
        crescimento, e aqui vale a mesma exceção: exigir assinatura humana para cada
        linha tornaria o ledger inescrevível por quem o alimenta. Só cresceu quando o
        arquivo do commit anterior é prefixo do arquivo neste.
        """
        if rel != "audit/events.jsonl":
            return False
        if sha in self._ledger_cresceu:
            return True
        atual = gitops.git(self.repo, "show", f"{sha}:{rel}")
        if atual.returncode != 0:
            return False
        anterior = gitops.git(self.repo, "show", f"{sha}^:{rel}")
        return atual.stdout.startswith(anterior.stdout if anterior.returncode == 0 else "")


def validar(repo: Path) -> list[Violacao]:
    historico = Historico(repo)
    v: list[Violacao] = []
    v += _sistema_de_arquivos(repo)
    v += _entidades(repo)
    v += _configs(repo)
    v += _identidade(repo, historico)
    v += _assinatura(repo, historico)
    v += _auditoria(repo, historico)
    v += _marcadores(repo)
    return v


# --------------------------------------------------------------------------- #
def _sistema_de_arquivos(repo: Path) -> list[Violacao]:
    """§7.2: um repositório que viole isto simplesmente não clona no Windows."""
    v = []
    # Uma chamada para o repositório inteiro: perguntar arquivo a arquivo levava
    # meio minuto num acervo de 500 notas.
    crlf = set()
    for linha in gitops.git(repo, "ls-files", "--eol", "-z").stdout.split("\0"):
        info, _, rel = linha.partition("\t")
        if info.startswith(("i/crlf", "i/mixed")):
            crlf.add(rel)
    for p in gitops.arquivos(repo):
        rel = p.relative_to(repo).as_posix()
        if len(rel) > 200:
            v.append(Violacao("syntax", "caminho acima de 200 caracteres", rel))
        for parte in p.relative_to(repo).parts:
            if set(parte) & PROIBIDOS_WIN:
                v.append(Violacao("syntax", "caractere proibido no Windows", rel))
            if parte.rstrip(". ") != parte:
                v.append(Violacao("syntax", "termina em ponto ou espaço", rel))
            if parte.split(".")[0].upper() in RESERVADOS_WIN:
                v.append(Violacao("syntax", "nome reservado do Windows", rel))
        if p.suffix in (".md", ".yaml", ".yml", ".json", ".jsonl", ".txt"):
            if rel in crlf:
                v.append(Violacao("syntax", "CRLF em arquivo versionado — §17.1 "
                                            "exige normalização", rel))
    return v


def _entidades(repo: Path) -> list[Violacao]:
    v = []
    vistos: dict[str, str] = {}
    lidos: list[tuple[dict, str]] = []
    mapa = areas.mapa(repo)
    caminhos = entidades.todas(repo)
    existentes = {ids.id_do_nome(p.name) for p in caminhos}
    na_nuvem = nuvem_alcanca(repo)
    for path in caminhos:
        rel = path.relative_to(repo).as_posix()
        try:
            fm, corpo = yamlio.ler(path)
        except Exception as exc:
            v.append(Violacao("syntax", f"frontmatter ilegível: {exc}", rel))
            continue

        lidos.append((fm, corpo))
        eid = fm.get("id", "")
        if not ids.id_valido(str(eid)):
            v.append(Violacao("schema", f"ID fora do formato §7.2: {eid!r}", rel))
        if eid in vistos:
            v.append(Violacao("integrity", f"ID duplicado (também em {vistos[eid]})", rel))
        vistos[eid] = rel
        if ids.id_do_nome(path.name) != eid:
            v.append(Violacao("integrity", "§7.2: o nome do arquivo tem de começar pelo ID", rel))
        elif entidades.sensivel(fm) and path.stem != eid:
            v.append(Violacao("privacy", "§7.2: item sensível com título no nome do arquivo; "
                              f"deixe só `{eid}.md`", rel, severidade="aviso"))

        if fm.get("status") == "blocked":
            motivo = str(fm.get("blocked_reason") or "").strip()
            if not motivo:
                v.append(Violacao("semantic", "§8.3: `status: blocked` sem "
                                              "`blocked_reason`", rel))
            elif motivo not in ids.BLOCKED_REASONS:
                v.append(Violacao("semantic", f"§8.3: `blocked_reason: {motivo}` fora "
                                              "do vocabulário fechado", rel))

        validas = ids.SITUACOES.get(fm.get("type"))
        if validas and fm.get("status") not in validas:
            v.append(Violacao("schema", f"§7.7: `status: {fm.get('status')}` não existe para "
                              f"{fm['type']}; use {', '.join(validas)}", rel, severidade="aviso"))

        if fm.get("privacy") == "local_only":
            if fm.get("execution") in ("cloud", "any"):
                v.append(Violacao("privacy", "§8.3: `local_only` com `execution` "
                                             "incompatível", rel))
            if na_nuvem:
                v.append(Violacao("privacy", "§4.1: `local_only` em repositório "
                                             "alcançável pela nuvem", rel))

        aut = fm.get("authority")
        if aut and aut not in ids.AUTHORITY:
            v.append(Violacao("schema", f"§6: `authority: {aut}` fora do vocabulário", rel))
        if aut == "superseded" and not str(fm.get("valid_to") or "").strip():
            v.append(Violacao("semantic", "§7.1: `superseded` exige `valid_to`", rel))

        vf, vt = str(fm.get("valid_from") or ""), str(fm.get("valid_to") or "")
        if vf and vt and vt < vf:
            v.append(Violacao("semantic", "§7.1: `valid_to` anterior a `valid_from`", rel))

        for r in fm.get("relations") or []:
            if not isinstance(r, dict):
                continue
            if r.get("predicate") not in ids.PREDICADOS:
                v.append(Violacao("schema", f"§7.6: predicado `{r.get('predicate')}` "
                                            "fora do vocabulário", rel))
            alvo = r.get("target")
            if alvo and str(alvo) not in existentes:
                v.append(Violacao("reference", f"§7.6: `{alvo}` não existe", rel))

        for slug in mapa.de(fm):
            if slug not in mapa.estados:
                v.append(Violacao("reference", f"§9.2: a área `{slug}` não existe", rel,
                                  severidade="aviso"))
        for campo, valor in fm.items():
            if certo := campos.pretendido(str(fm.get("type")), str(campo)):
                v.append(Violacao("schema", f"§7.8: `{campo}` não é um campo; seria `{certo}`?", rel,
                                  severidade="aviso"))
            elif campo not in COM_REGRA_AQUI:
                try:
                    campos.conferir(str(fm.get("type")), campo, valor)
                except ErroCosmos as exc:
                    v.append(Violacao("schema", f"§7.8: {exc}", rel, severidade="aviso"))
        if fm.get("type") == "habit" and registros.meta(fm) != fm.get("times_per_week"):
            v.append(Violacao("schema", "§7.3.2: `times_per_week` é um número de 1 a 7", rel))

        for eid_foco in areas.lista(fm.get("focus")) if fm.get("type") == "review" else ():
            if eid_foco not in existentes:
                v.append(Violacao("reference", f"§7.3.3: o foco `{eid_foco}` não existe", rel,
                                  severidade="aviso"))
        if fm.get("type") == "note":
            v += _nota(existentes, fm, corpo, rel)

        for ref in (fm.get("provenance") or {}).get("source_refs") or []:
            if str(ref).startswith("episodic:"):
                v.append(Violacao("policy", "§4.2: registro episódico não é fonte "
                                            "primária — promova antes", rel))
        if (anexo := str(fm.get("file") or "")) and not (repo / anexo).is_file():
            v.append(Violacao("reference", f"§8.8: o arquivo `{anexo}` não existe", rel))
    for rel in anexos.soltos(repo, lidos):
        v.append(Violacao("reference", "§8.8: arquivo sem registro; crie um com `cosmos document create "
                          f"--title \"...\" --file \"{rel}\"`", rel, severidade="aviso"))
    return v


def _nota(existentes: set, fm: dict, corpo: str, rel: str) -> list[Violacao]:
    """Nota evergreen (NTE): links resolvem; `canonical` exige corpo e ao menos um link."""
    v = []
    links = ids.links_do_corpo(corpo)
    for alvo in links:
        if alvo not in existentes:
            v.append(Violacao("reference", f"NTE: link `[[{alvo}]]` não existe", rel))
    if fm.get("authority") == "canonical":
        if not corpo.strip():
            v.append(Violacao("semantic", "NTE: nota `canonical` (evergreen) exige corpo", rel))
        tem_relacao = any(isinstance(r, dict) and r.get("target")
                          for r in fm.get("relations") or [])
        if not links and not tem_relacao:
            v.append(Violacao("semantic", "NTE: nota `canonical` (evergreen) exige "
                                          "ao menos um link (`[[ID]]` no corpo ou `relations`)", rel))
    return v


def _configs(repo: Path) -> list[Violacao]:
    """§20: schema ausente para arquivo de configuração é erro, não aviso."""
    v = []
    schemas = repo / "metadata" / "schemas"
    for d in CONFIG_DIRS:
        base = repo / d
        if not base.is_dir():
            continue
        for p in sorted(base.glob("*.yaml")):
            rel = p.relative_to(repo).as_posix()
            schema_path = schemas / f"{p.stem}.schema.json"
            if not schema_path.exists():
                v.append(Violacao("schema", f"arquivo de configuração sem schema em "
                                            f"metadata/schemas/{p.stem}.schema.json — "
                                            "policy que não valida é policy que ninguém "
                                            "verifica", rel))
                continue
            try:
                dados = yamlio.ler_yaml(p)
                esquema = json.loads(schema_path.read_text(encoding="utf-8"))
            except Exception as exc:
                v.append(Violacao("schema", f"ilegível: {exc}", rel))
                continue
            try:
                import jsonschema
                jsonschema.validate(dados, esquema)
            except ImportError:
                v += _valida_minimo(dados, esquema, rel)
            except Exception as exc:
                primeira = str(exc).splitlines()[0]
                v.append(Violacao("schema", f"viola o schema: {primeira}", rel))
    return v


def _valida_minimo(dados, esquema, rel) -> list[Violacao]:
    """Fallback sem jsonschema: tipos e obrigatórios do primeiro nível."""
    v = []
    if esquema.get("type") == "object" and not isinstance(dados, dict):
        return [Violacao("schema", "esperava objeto", rel)]
    for k in esquema.get("required", []):
        if not isinstance(dados, dict) or k not in dados:
            v.append(Violacao("schema", f"campo obrigatório ausente: `{k}`", rel))
    props = esquema.get("properties", {})
    if isinstance(dados, dict):
        for k, sub in props.items():
            if k not in dados:
                continue
            tipo = sub.get("type")
            val = dados[k]
            if tipo == "integer" and not isinstance(val, int):
                v.append(Violacao("schema", f"`{k}` deveria ser inteiro", rel))
            if tipo == "object" and isinstance(val, dict):
                v += _valida_minimo(val, sub, rel)
            if "enum" in sub and val not in sub["enum"]:
                v.append(Violacao("schema", f"`{k}` fora do enum", rel))
    return v


def _identidade(repo: Path, historico: Historico) -> list[Violacao]:
    """
    §17.1 — atribuição, não autorização.

    Cruza identidade e trailer porque a divergência é sintoma útil, mas NENHUMA
    decisão de autorização depende do que ela encontra: quem autoriza é
    `_assinatura()`. As duas regras de cruzamento são avisos; a de protected
    path é erro, como defesa em profundidade e não como garantia.
    """
    v = []
    reg = yamlio.ler_yaml(repo / "metadata" / "registries" / "executors.yaml") or {}
    por_email = {str(e.get("git_identity", "")).lower(): e
                 for e in reg.get("executors", [])}

    for c in historico.commits:
        entrada = por_email.get(c["email"])
        trailers = c["trailers"]
        ator = trailers.get("Actor", "")
        curto = c["hash"][:8]

        if entrada is None:
            v.append(Violacao("integrity", f"commit {curto}: credencial `{c['email']}` "
                                           "não consta em executors.yaml (§17.1)"))
            continue

        humano = entrada.get("kind") == "human"
        if humano and trailers:
            v.append(Violacao("integrity", f"commit {curto}: identidade humana COM "
                                           "trailer `Actor:` — anomalia de atribuição "
                                           "(aviso, não fronteira)",
                              severidade="aviso"))
        if not humano and not trailers:
            v.append(Violacao("integrity", f"commit {curto}: identidade de executor SEM "
                                           "trailer `Actor:` — indica caminho de escrita "
                                           "não governado (aviso)",
                              severidade="aviso"))
        if ator.startswith("agent:"):
            for rel in historico.protegidos(c):
                v.append(Violacao("policy", f"commit {curto}: ator `{ator}` tocou "
                                            f"protected path `{rel}` (§4.1)"))
        if ator.startswith("human:") and not humano:
            v.append(Violacao("integrity", f"commit {curto}: credencial de executor "
                                           f"declarando ator humano `{ator}`",
                              severidade="aviso"))
    return v


def _assinatura(repo: Path, historico: Historico) -> list[Violacao]:
    """
    §17.6 — a raiz de confiança.

    Regra única, positiva: escrita em protected path e decisão de APV A4 só
    valem em commit com assinatura verificável de chave `human:*`. Tudo o mais
    — autor, committer, trailers — é atribuição.

    Note que a ausência de `allowed_signers` NÃO é violação aqui. É estado
    inicial legítimo (AT-37): o sistema funciona em A0–A2 sem chave nenhuma e
    simplesmente não aprova nada de alto risco. O que seria violação é o
    inverso — protected path escrito sem assinatura quando o arquivo existe.
    """
    v: list[Violacao] = []

    for rel in assinatura.achar_chaves_privadas(repo):
        v.append(Violacao("policy", "chave privada em caminho versionado: um "
                                    "repositório que contenha a chave que o "
                                    "autoriza não autoriza nada (§17.6)", rel))

    desde = assinatura.commit_da_primeira_chave_humana(repo)
    if not desde:
        # AT-37: nenhuma chave humana JAMAIS existiu aqui. Não há o que exigir;
        # a ausência degrada a AUTONOMIA (Runtime §18 recusa abrir A4), não a
        # validade do repositório. Reprovar aqui tornaria impossível o estado
        # inicial, que é legítimo e é por onde todo repositório começa.
        #
        # O critério é "já existiu", não "está vigente hoje", de propósito: uma
        # vez estabelecida, a raiz de confiança não some porque a chave expirou.
        # Expirar a única chave humana deixa o repositório sem caminho de
        # aprovação — que é falhar fechando, e não voltar ao estado inicial.
        return v

    em_vigor = assinatura.commits_apos(repo, desde)

    for c in historico.commits:
        curto = c["hash"][:8]
        if em_vigor is not None and c["hash"] not in em_vigor:
            # Commits anteriores ao registro da primeira chave humana não
            # podiam ser assinados — não havia chave. Inclusive o `cosmos init`,
            # que cria o próprio allowed_signers. Exigir assinatura deles seria
            # exigir que o sistema existisse antes de ser criado.
            continue
        protegidos = historico.protegidos(c)
        if not protegidos:
            continue
        ver = assinatura.verificar_commit(repo, c["hash"])
        if ver.eh_humano:
            continue
        if ver.estado == "B":
            v.append(Violacao("integrity", f"commit {curto}: assinatura INVÁLIDA — "
                                           "histórico adulterado ou chave trocada"))
            continue
        alvo = protegidos[0] + ("" if len(protegidos) == 1 else
                                f" (e mais {len(protegidos) - 1})")
        v.append(Violacao("integrity",
                          f"commit {curto} tocou protected path sem assinatura de "
                          f"chave `human:*` ({ver.motivo}) — §17.6", alvo))

    v += _allowed_signers_apagado(repo)
    return v


def _allowed_signers_apagado(repo: Path) -> list[Violacao]:
    """
    §17.6: revogar é expirar, nunca apagar.

    Apagar uma linha torna inverificáveis, retroativamente, todos os commits
    que aquela chave assinou — e um histórico que deixa de verificar é
    indistinguível de um histórico adulterado. A regra é verificável porque o
    próprio arquivo está versionado: basta comparar com a revisão anterior.
    """
    rel = assinatura.REL_ALLOWED_SIGNERS
    p = gitops.git(repo, "log", "--format=%H", "--", rel)
    revs = [r for r in p.stdout.split() if r]
    if len(revs) < 2:
        return []
    def chaves(rev: str) -> set[str]:
        saida = gitops.git(repo, "show", f"{rev}:{rel}").stdout
        return {l.split()[-2] if len(l.split()) >= 2 else l
                for l in (x.strip() for x in saida.splitlines())
                if l and not l.startswith("#")}
    atual, anterior = chaves(revs[0]), chaves(revs[1])
    sumidas = anterior - atual
    if sumidas:
        return [Violacao("integrity",
                         f"{len(sumidas)} chave(s) REMOVIDA(S) do allowed_signers entre "
                         f"{revs[1][:8]} e {revs[0][:8]} — §17.6 admite expirar com "
                         "`valid-before`, nunca apagar: apagar torna inverificáveis os "
                         "commits históricos daquela chave", rel)]
    return []


def _auditoria(repo: Path, historico: Historico) -> list[Violacao]:
    """§17.1: toda alteração de entidade tem EVT correspondente."""
    v = []
    evts = ledger.ler(repo)
    conhecidos = {e.get("entity_id") for e in evts}
    n_evt_por_entidade: dict[str, int] = {}
    n_commits_por_entidade: dict[str, int] = {}
    for e in evts:
        eid = e.get("entity_id")
        # Só EVT de EXECUTOR cobre commit de executor. Um evento gravado pelo
        # humano ao criar a entidade não justifica uma escrita crua que um
        # executor fez depois — contá-lo deixaria passar exatamente o caso que
        # AT-07 procura.
        if eid and not str(e.get("actor", "")).startswith("human:"):
            n_evt_por_entidade[eid] = n_evt_por_entidade.get(eid, 0) + 1

    reg = yamlio.ler_yaml(repo / "metadata" / "registries" / "executors.yaml") or {}
    humanos = {str(e.get("git_identity", "")).lower()
               for e in reg.get("executors", []) if e.get("kind") == "human"}

    for c in historico.commits:
        # Integração §11: edição manual por HUMANO é aceita e reconciliada;
        # toda escrita de entidade por EXECUTOR passa pelo CLI. A exigência de
        # EVT é sobre executores — exigi-la do humano tornaria o repositório
        # ineditável à mão, que é a promessa do AT-01.
        if c["email"] in humanos:
            continue
        # Por entidade, não por arquivo: renomear lista o nome antigo e o novo.
        for stem in sorted({ids.id_do_nome(Path(rel).name)
                            for rel in historico.tocados(c)} - {None}):
            if stem not in conhecidos:
                v.append(Violacao("integrity", f"commit {c['hash'][:8]} altera `{stem}` "
                                               "sem EVT correspondente no ledger (§17.1)"))
            else:
                n_commits_por_entidade[stem] = n_commits_por_entidade.get(stem, 0) + 1

    # Olhar só entidades com ZERO evento deixaria passar o caso que importa:
    # executor que altera à mão uma entidade que já tem histórico. "Evento
    # correspondente" é por ESCRITA, não por entidade.
    for eid, n_commits in n_commits_por_entidade.items():
        n_evt = n_evt_por_entidade.get(eid, 0)
        if n_commits > n_evt:
            v.append(Violacao("integrity",
                              f"`{eid}`: {n_commits} commit(s) de executor alteram a "
                              f"entidade e o ledger tem {n_evt} evento(s) — escrita de "
                              "executor fora do caminho governado (§17.1)"))
    return v


def _marcadores(repo: Path) -> list[Violacao]:
    v = []
    for p in gitops.arquivos(repo, ".md"):
        texto = p.read_text(encoding="utf-8", errors="replace")
        if "<<<<<<<" in texto or ">>>>>>>" in texto:
            v.append(Violacao("integrity", "marcador de conflito no arquivo",
                              p.relative_to(repo).as_posix()))
    return v
