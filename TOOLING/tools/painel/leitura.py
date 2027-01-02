"""
Leitura do cérebro para o painel.

Só lê. Cada arquivo é interpretado uma vez e guardado em memória enquanto não
mudar, então a página pode perguntar "mudou algo?" a cada poucos segundos sem
reler o cérebro inteiro. Nada é gravado em disco: o painel não tem estado que
precise migrar quando a especificação evoluir.

Campo desconhecido é ignorado e campo ausente tem padrão, para que o painel
continue abrindo cérebros de formatos vizinhos.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import math
import os
import re
import threading
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from ..cosmos import agentes, areas as areas_da_vida, captura, gitops, ids, indice, ledger, registros, saude, semana, yamlio
from ..cosmos.repo import ErroCosmos

DIAS_PARADO = 90
DIAS_INBOX = 7
DIAS_SEM_COPIA = 3

# Pastas de topo que não guardam conteúdo da pessoa.
FORA = {"tools", "bin", "indexes", "graph", "reports", "workflows", "metadata", "audit"}
ORDEM_LIDA = {"approvals", "automations", "runs"}

COM_PRAZO = {"task", "project", "milestone", "deadline", "deliverable"}
PRIORIDADE = {"critical": 0, "urgent": 0, "high": 1, "normal": 2, "medium": 2, "low": 3}
GRUPOS = ["atrasado", "hoje", "aprovacao", "proposta", "tarefa", "habito", "inbox", "decisao", "rascunho"]

_ID = re.compile(r"\b[A-Z]{2,4}-\d{8}-[" + ids.ALFABETO + r"]{6}\b")
_PALAVRA = re.compile(r"[^\W\d_]{4,}")
_COMUNS = set("""para como mais quando onde sobre entre cada pela pelo pelas pelos essa esse esta
este isso isto aquilo tambem muito muita muitos muitas porque ainda depois antes sempre nunca
outro outra outros outras mesmo mesma seja serem fazer feito tenho temos tinha foram sera estao
estou voce voces nossa nosso minha minhas meus suas seus dela dele deles delas qual quais apenas
todo toda todos todas algo alguma algum hoje with that this from have will your""".split())


def dobrar(texto: str) -> str:
    """Sem acento e em minúsculas, com UM caractere por caractere: os índices batem com o original."""
    saida = []
    for c in texto:
        base = unicodedata.normalize("NFKD", c)[:1].lower()[:1]
        saida.append(base or c)
    return "".join(saida)


def _data(valor) -> str:
    """Data ISO, ou vazio. O YAML pode devolver texto, `date` ou `datetime`."""
    texto = str(valor or "").strip().replace("Z", "+00:00")
    if not texto:
        return ""
    try:
        return _dt.datetime.fromisoformat(texto).isoformat()
    except ValueError:
        return ""


def _dia_local(iso: str) -> str:
    """O dia no fuso desta máquina: um prazo sem hora já é o próprio dia."""
    if len(iso) < 10:
        return ""
    quando = _dt.datetime.fromisoformat(iso)
    return (quando.astimezone() if quando.tzinfo else quando).date().isoformat()


def _lista(valor) -> list:
    if valor in (None, ""):
        return []
    return valor if isinstance(valor, list) else [valor]


class Leitor:
    def __init__(self, repo: Path, sem_locais: bool = False):
        self.sem_locais = sem_locais        # fora deste computador, item `local_only` não existe
        self.repo = repo.resolve()
        self._arquivos: dict[str, tuple] = {}      # rel -> (marca, dados)
        self._trava = threading.RLock()
        self._versao = ""
        self._estado: dict = {}
        self._palavras: tuple = ("", set())

    # ---------------------------------------------------------------- arquivos

    def _caminhos(self):
        for raiz, pastas, nomes in os.walk(self.repo):
            rel = Path(raiz).relative_to(self.repo).parts
            pastas[:] = sorted(p for p in pastas if not p.startswith(".") and p != "node_modules"
                               and not (not rel and p in FORA)
                               and not (rel == ("runtime",) and p not in ORDEM_LIDA))
            eh_area = len(rel) == 2 and rel[0] == "areas"
            for nome in sorted(nomes):
                if ids.id_do_nome(nome) or (eh_area and nome == "state.md"):
                    yield Path(raiz) / nome

    def atualizar(self) -> str:
        """Relê só o que mudou e devolve a versão do conjunto."""
        with self._trava:
            vistos = {}
            for path in self._caminhos():
                rel = path.relative_to(self.repo).as_posix()
                try:
                    st = path.stat()
                    marca = (st.st_mtime_ns, st.st_size)
                    antes = self._arquivos.get(rel)
                    vistos[rel] = antes if antes and antes[0] == marca else (marca, self._ler(path))
                except FileNotFoundError:
                    continue        # removido durante a varredura
            pausado = (self.repo / "runtime" / "PAUSED").exists()
            h = hashlib.sha256(f"{_dt.date.today()}|{pausado}".encode())
            for rel, (marca, _) in vistos.items():
                h.update(f"{rel}|{marca}".encode())
            versao = h.hexdigest()[:16]
            if versao != self._versao:
                self._arquivos, self._versao = vistos, versao
                self._estado = self._montar(pausado)
                yamlio.guardar_cache()
            return versao

    @staticmethod
    def _ler(path: Path) -> dict:
        try:
            fm, corpo = yamlio.ler(path)
            if not isinstance(fm, dict):
                raise ValueError("cabeçalho não é uma lista de campos")
            return {"fm": fm, "corpo": corpo}
        except FileNotFoundError:
            raise
        except Exception as exc:
            return {"erro": str(exc).splitlines()[0][:200] if str(exc) else type(exc).__name__}

    # ------------------------------------------------------------------ estado

    def estado(self) -> dict:
        with self._trava:
            self.atualizar()
            return self._estado

    def _montar(self, pausado: bool) -> dict:
        hoje = _dt.date.today()
        areas, itens, ilegiveis = {}, {}, []
        crus: dict[str, dict] = {}
        presos: set[str] = set()
        estados: dict[str, dict] = {}
        for rel, (_, dados) in self._arquivos.items():
            if "erro" in dados:
                # Sem o cabeçalho não dá para saber se é `local_only`: de longe, só o código.
                onde = (ids.id_do_nome(Path(rel).name) or "state.md") if self.sem_locais else rel
                ilegiveis.append({"caminho": onde, "motivo": dados["erro"]})
                continue
            fm = dados["fm"]
            if rel.endswith("/state.md"):
                slug = rel.split("/")[1]
                estados[slug] = fm
                areas[slug] = {"slug": slug, "titulo": str(fm.get("title") or slug),
                               "narrativa": str(fm.get("narrative") or ""), "declarada": True,
                               "arquivada": fm.get("status") == "archived"}
                continue
            eid = ids.id_do_nome(Path(rel).name)
            if self.sem_locais and fm.get("privacy") == "local_only":
                presos.add(eid)
                continue
            tipo = str(fm.get("type") or ids.tipo_de(eid) or "")
            if tipo == "run" and not fm.get("agent"):
                continue            # o andamento de uma tarefa: quem aparece é ela
            crus[eid] = dados
            itens[eid] = {
                "id": eid, "tipo": tipo, "titulo": str(fm.get("title") or eid),
                "situacao": str(fm.get("status") or ""),
                "autoridade": str(fm.get("authority") or ""),
                "prioridade": str(fm.get("priority") or ""),
                "projeto": str(fm.get("project") or ""),
                "prazo": _dia_local(_data(fm.get("due_date"))),
                "criado": _data(fm.get("created_at")),
                "atualizado": _data(fm.get("updated_at")) or _data(fm.get("created_at")),
                "caminho": rel,
                "arquivado": rel.startswith("archive/") or bool(fm.get("migrated_to")),
                "local": fm.get("privacy") == "local_only",
                "conflito": fm.get("has_conflict") is True,
                "no_mapa": not rel.startswith("runtime/"),
                "repete": str(fm.get("repeat") or ""), "proxima": str(fm.get("next_task") or ""),
            }

        mapa = areas_da_vida.Mapa(estados, {i: d["fm"] for i, d in crus.items()
                                            if itens[i]["tipo"] == "project"})
        for eid, it in itens.items():
            fm, corpo = crus[eid]["fm"], crus[eid]["corpo"]
            it["areas"] = mapa.de(fm)
            it["area_propria"] = mapa.atual(fm["area"]) if fm.get("area") else ""     # vazia: vem do projeto
            # No mapa, a fatia é a da primeira área em uso; sem nenhuma, o da principal.
            em_uso = [a for a in it["areas"] if not mapa.arquivada(a)]
            it["area"] = next(iter(em_uso or it["areas"]), "")
            it["arquivado"] = it["arquivado"] or mapa.dorme(fm) or it["situacao"] == "archived"
            it["resumo"] = registros.resumo(fm, corpo, hoje) if it["tipo"] in registros.TIPOS else None
            for slug in it["areas"]:
                areas.setdefault(slug, {"slug": slug, "titulo": slug, "narrativa": "",
                                        "declarada": False, "arquivada": False})

        ligacoes, quebradas, aproveitados = self._ligar(itens, crus)
        quebradas = [q for q in quebradas if q["para"] not in presos]
        for it in itens.values():
            self._classificar(it, hoje, aproveitados)
            if it["tipo"] == "run" and agentes.conta(crus[it["id"]]["fm"], "pending"):
                it["grupo"], it["parado"] = "proposta", False

        return {
            "versao": self._versao, "cerebro": self.repo.name, "hoje": hoje.isoformat(),
            "semana": self._semana(itens, crus, hoje), "pausado": pausado, "dias_parado": DIAS_PARADO,
            "areas": sorted(areas.values(), key=lambda a: dobrar(a["titulo"])),
            "itens": list(itens.values()), "ligacoes": ligacoes,
            "quebradas": quebradas, "ilegiveis": ilegiveis, "so_no_computador": len(presos),
            "situacoes_da_tarefa": list(ids.SITUACOES["task"]), "finais": sorted(ids.FINAIS),
        }

    @staticmethod
    def _semana(itens: dict, crus: dict, hoje: _dt.date) -> dict:
        """A última revisão e os focos dela que ainda estão em aberto (Acervo §7.3.3)."""
        lidos = [{**d["fm"], "id": eid, "type": itens[eid]["tipo"]} for eid, d in crus.items()]
        rev = semana.ultima(lidos)
        return {"revisao": rev["id"] if rev else "", "dia": _dia_local(_data(rev.get("period_end"))) if rev else "",
                "focos": [f["id"] for f in semana.focos(lidos, hoje.isoformat())]}

    @staticmethod
    def _ligar(itens: dict, crus: dict):
        ligacoes, quebradas, aproveitados = {}, [], set()

        def ligar(de: str, para, tipo: str) -> None:
            para = str(para or "").strip()
            if not ids.id_valido(para) or para == de:
                return
            if para not in itens:
                # RUN, SES e HND existem, só não são mostrados aqui.
                if ids.tipo_de(para) not in ("run", "session", "handoff", "event"):
                    quebradas.append({"de": de, "para": para})
                return
            ligacoes.setdefault((de, para), tipo)

        for eid, dados in crus.items():
            fm = dados["fm"]
            if itens[eid]["tipo"] == "run":
                continue            # o relatório de uma rotina cita itens, mas não é conhecimento
            ligar(eid, fm.get("project"), "projeto")
            ligar(eid, fm.get("parent_task"), "projeto")
            for foco in _lista(fm.get("focus")):
                ligar(eid, foco, "foco")
            for r in _lista(fm.get("relations")):
                if isinstance(r, dict):
                    ligar(eid, r.get("target"), str(r.get("predicate") or "relacao"))
            prov = fm.get("provenance")
            for ref in _lista(prov.get("source_refs") if isinstance(prov, dict) else None):
                ligar(eid, ref, "fonte")
                aproveitados.add(str(ref))
            for alvo in dict.fromkeys(_ID.findall(dados["corpo"])):
                ligar(eid, alvo, "cita")
        unicas = {(q["de"], q["para"]): q for q in quebradas}
        return ([{"de": a, "para": b, "tipo": t} for (a, b), t in ligacoes.items()],
                list(unicas.values()), aproveitados)

    @staticmethod
    def _classificar(it: dict, hoje: _dt.date, aproveitados: set) -> None:
        """Onde o item entra em "o que está aberto" e se está parado."""
        fechado = (it["arquivado"] or it["situacao"] in ids.FINAIS
                   or it["autoridade"] in ("superseded", "historical"))
        grupo = ""
        if not fechado:
            prazo, tipo = it["prazo"], it["tipo"]
            if tipo in COM_PRAZO and prazo and prazo < hoje.isoformat():
                grupo = "atrasado"
            elif tipo in COM_PRAZO and prazo == hoje.isoformat():
                grupo = "hoje"
            elif tipo == "approval" and it["situacao"] == "pending":
                grupo = "aprovacao"
            elif tipo == "task":
                grupo = "tarefa"
            elif (tipo == "habit" and it["situacao"] == "active" and it["resumo"]["last"] < hoje.isoformat()
                  and it["resumo"]["this_week"] < it["resumo"]["times_per_week"]):
                grupo = "habito"        # falta nesta semana, e hoje ainda não foi
            elif tipo == "inbox" and it["id"] not in aproveitados:
                grupo = "inbox"         # citado como fonte = já virou outra coisa
            elif tipo == "decision" and it["situacao"] == "proposed":
                grupo = "decisao"
            elif tipo == "note" and it["autoridade"] == "draft":
                grupo = "rascunho"
        it["grupo"] = grupo
        it["ordem"] = PRIORIDADE.get(it["prioridade"], 2)
        dia = _dia_local(it["atualizado"])
        it["dia"] = dia
        dias = (hoje - _dt.date.fromisoformat(dia)).days if dia else 0
        it["parado"] = not fechado and dias > DIAS_PARADO

    # ------------------------------------------------------------ item e busca

    def item(self, eid: str) -> dict | None:
        with self._trava:
            self.atualizar()
            it = next((i for i in self._estado["itens"] if i["id"] == eid), None)
            if not it:
                return None
            dados = self._arquivos[it["caminho"]][1]
            return {**it, "corpo": dados["corpo"],
                    "motivo_bloqueio": str(dados["fm"].get("blocked_reason") or dados["fm"].get("reason") or ""),
                    **({"propostas": dados["fm"].get("proposals") or []} if it["tipo"] == "run" else {})}

    def caminho(self, eid: str) -> Path | None:
        it = self.item(eid)
        return self.repo / it["caminho"] if it else None

    def buscar(self, consulta: str) -> dict:
        """
        Título e conteúdo, sem diferenciar acento; todas as palavras têm de aparecer. A que não
        está em lugar nenhum vale pela mais parecida, e `entendido` diz qual foi (Acervo §15).
        """
        termos, entendido = [[t] for t in dobrar(consulta).split()], {}
        if not termos:
            return {"itens": [], "entendido": {}}
        with self._trava:
            self.atualizar()
            textos = [(it["id"], *self._texto(it)) for it in self._estado["itens"]]
            for i, (t,) in enumerate(termos):
                if any(t in titulo or t in corpo for _, titulo, corpo, _ in textos):
                    continue
                if self._palavras[0] != self._versao:
                    self._palavras = (self._versao, {p for _, a, b, _ in textos for p in indice.PALAVRA.findall(f"{a} {b}")})
                if perto := indice.parecidas(t, self._palavras[1]):
                    entendido[t] = termos[i] = perto
        achados = []
        for eid, titulo, dobrado, corpo in textos:
            if not all(any(t in titulo or t in dobrado for t in quais) for quais in termos):
                continue
            pos = min((p for p in (dobrado.find(t) for quais in termos for t in quais) if p >= 0), default=-1)
            trecho = ""
            if pos >= 0:
                ini = max(0, pos - 40)
                trecho = ("…" if ini else "") + corpo[ini:pos + 100].strip()
                trecho += "…" if pos + 100 < len(corpo) else ""
            achados.append((-sum(any(t in titulo for t in quais) for quais in termos), eid, trecho))
        return {"itens": [{"id": eid, "trecho": trecho} for _, eid, trecho in sorted(achados)], "entendido": entendido}

    def _texto(self, it: dict) -> tuple[str, str, str]:
        dados = self._arquivos[it["caminho"]][1]
        if "busca" not in dados:
            corpo = " ".join(re.sub(r"[*#`>]+", " ", dados["corpo"]).split())
            dados["busca"] = (dobrar(it["titulo"] + " " + it["id"]), dobrar(corpo), corpo)
        return dados["busca"]

    # ------------------------------------------------------------------- saúde

    def saude(self) -> dict:
        with self._trava:
            est = self.estado()
            sugestoes = self._sugerir(est)
            rotinas = self._rotinas()
        return {"verificacoes": self._verificar(est, rotinas), "rotinas": rotinas, "areas": self._por_area(est),
                "sugestoes": sugestoes, "sistema": self._sistema(est)}

    def _verificar(self, est: dict, rotinas: list[dict]) -> list[dict]:
        itens = est["itens"]
        ligados = {x for l in est["ligacoes"] for x in (l["de"], l["para"])}
        limite = (_dt.date.today() - _dt.timedelta(days=DIAS_INBOX)).isoformat()
        saida = []

        def ver(titulo: str, achados: list, detalhe: str, certo: str, grave: bool = False, acao: str = "") -> None:
            estado = "ok" if not achados else ("problema" if grave else "atencao")
            saida.append({"titulo": titulo, "estado": estado, "acao": acao if achados else "",
                          "detalhe": detalhe.format(n=len(achados)) if achados else certo,
                          "itens": [a for a in achados if isinstance(a, str)][:50],
                          "linhas": [a["linha"] for a in achados if isinstance(a, dict)][:50]})

        ver("Arquivos legíveis", [{"linha": f"{i['caminho']}: {i['motivo']}"} for i in est["ilegiveis"]],
            "{n} com cabeçalho que não abre: corrija ou restaure pelo Git",
            "Todos os arquivos abrem", True)
        ver("Conflitos", [i["id"] for i in itens if i["conflito"]],
            "{n} com versões em desacordo: resolva com cosmos conflict resolve", "Nenhum conflito", True)
        ver("Ligações", [q["de"] for q in est["quebradas"]],
            "{n} apontam para algo que não existe", "Nenhuma ligação quebrada", True)
        ver("Prazos", [i["id"] for i in itens if i["grupo"] == "atrasado"],
            "{n} com prazo vencido", "Nada atrasado", acao="atrasados")
        ver("Caixa de entrada", [i["id"] for i in itens if i["grupo"] == "inbox"
                                 and _dia_local(i["criado"]) < limite],
            f"{{n}} esperando há mais de {DIAS_INBOX} dias: faça a triagem", "Triagem em dia", acao="triagem")
        if rotinas:
            ver("Rotinas", [r["id"] for r in rotinas if r["faltou"]],
                "{n} sem rodar ou sem terminar da última vez: veja o motivo na rotina, ou se o computador está agendado (/agente no Claude)",
                "Todas rodaram no horário")
        ver("Notas soltas", [i["id"] for i in itens if i["tipo"] == "note" and i["id"] not in ligados
                             and not i["arquivado"]],
            "{n} sem ligação com outra coisa", "Todas as notas estão ligadas")
        ver("Áreas da vida", [i["id"] for i in itens if i["tipo"] in ("task", "project")
                              and not i["area"] and not i["arquivado"]
                              and i["situacao"] not in ids.FINAIS],
            "Sem área entre tarefas e projetos: {n}", "Tarefas e projetos têm área")
        return saida

    def _rotinas(self) -> list[dict]:
        """O que roda sozinho: quando, o que fez da última vez e se deixou de rodar (Runtime §29.1)."""
        agora = _dt.datetime.now(captura.fuso_da_pessoa(self.repo)).replace(tzinfo=None, microsecond=0)
        fms = {ids.id_do_nome(Path(rel).name): d["fm"] for rel, (_, d) in self._arquivos.items()
               if rel.startswith("runtime/") and "fm" in d and d["fm"].get("agent")}
        saida = []
        for aid, fm in fms.items():
            if ids.tipo_de(aid) != "automation":
                continue
            runs = sorted((r for r in fms.values() if r.get("automation") == aid), key=lambda r: str(r.get("created_at") or ""))
            r, horario, proxima, faltou = runs[-1] if runs else None, str(fm.get("schedule") or ""), "", False
            try:
                if fm.get("enabled") is True and horario:
                    proxima = agentes.proximo(horario, agora).isoformat(timespec="minutes")
                    devia = agentes.ultimo(horario, agora, _dt.timedelta(days=8))
                    desde = _dt.datetime.fromisoformat(str(fm.get("enabled_at")).replace("Z", "+00:00")).astimezone(
                        captura.fuso_da_pessoa(self.repo)).replace(tzinfo=None)
                    faltou = bool(devia and desde < devia <= agora - agentes.FOLGA) and not any(
                        x.get("status") == "completed" and str(x.get("slot") or "") >= devia.isoformat(timespec="minutes") for x in runs)
            except (ValueError, ErroCosmos):
                faltou = True
            if fm.get("enabled") is True and r and r.get("status") == "failed":
                faltou = True
            saida.append({"id": aid, "nome": str(fm.get("name") or aid), "horario": horario, "modo": str(fm.get("mode") or ""),
                          "ligada": fm.get("enabled") is True, "proxima": proxima, "faltou": faltou,
                          "ultima": r and {"id": str(r.get("id") or ""), "quando": _data(r.get("created_at")), "situacao": str(r.get("status") or ""),
                                           "motivo": str(r.get("reason") or ""), "esperam": agentes.conta(r, "pending"),
                                           "feitas": agentes.conta(r, "applied")}})
        return sorted(saida, key=lambda r: (not r["ligada"], r["nome"]))

    @staticmethod
    def _por_area(est: dict) -> list[dict]:
        linhas = {a["slug"]: {"slug": a["slug"], "titulo": a["titulo"], "itens": 0, "abertos": 0,
                              "atrasados": 0, "ultimo": ""}
                  for a in est["areas"] if not a["arquivada"]}
        for it in est["itens"]:
            for linha in (linhas[a] for a in it["areas"] if a in linhas and not it["arquivado"]):
                linha["itens"] += 1
                linha["abertos"] += bool(it["grupo"])
                linha["atrasados"] += it["grupo"] == "atrasado"
                linha["ultimo"] = max(linha["ultimo"], it["dia"])
        return list(linhas.values())

    def _sugerir(self, est: dict, limite: int = 8, minimo: float = 0.14) -> list[dict]:
        """Pares que falam do mesmo assunto e ainda não se ligam (cosseno de TF-IDF)."""
        textos, forma = {}, {}
        for it in est["itens"]:
            if it["arquivado"] or it["tipo"] not in ("note", "source", "decision", "project",
                                                     "meeting", "inbox"):
                continue
            corpo = _ID.sub(" ", self._arquivos[it["caminho"]][1]["corpo"])
            conta = Counter()
            for palavra in _PALAVRA.findall(f"{it['titulo']} {it['titulo']} {corpo}"):
                chave = dobrar(palavra)
                if chave not in _COMUNS:
                    conta[chave] += 1
                    forma.setdefault(chave, palavra.lower())
            textos[it["id"]] = conta
        n = len(textos)
        df = Counter(t for c in textos.values() for t in c)
        # Termo raro demais não liga nada; comum demais liga tudo (e custaria n² pares).
        util = {t: math.log(n / d) for t, d in df.items() if 2 <= d <= max(3, min(60, n // 4))}
        vetores, onde = {}, defaultdict(list)
        for eid, conta in textos.items():
            todos = {t: (1 + math.log(f)) * math.log(1 + n / df[t]) for t, f in conta.items()}
            norma = math.sqrt(sum(p * p for p in todos.values())) or 1
            vetores[eid] = {t: p / norma for t, p in todos.items() if t in util}
            for t in vetores[eid]:
                onde[t].append(eid)
        ja = {frozenset((l["de"], l["para"])) for l in est["ligacoes"]}
        pares: dict[tuple, float] = defaultdict(float)
        comuns: dict[tuple, list] = defaultdict(list)
        for t, donos in onde.items():
            for i, a in enumerate(donos):
                for b in donos[i + 1:]:
                    peso = vetores[a][t] * vetores[b][t]
                    pares[a, b] += peso
                    comuns[a, b].append((peso, t))
        bons = sorted(((p, k) for k, p in pares.items()
                       if p >= minimo and len(comuns[k]) >= 2 and frozenset(k) not in ja),
                      key=lambda x: (-x[0], x[1]))
        return [{"de": a, "para": b,
                 "termos": [forma[t] for _, t in sorted(comuns[a, b], reverse=True)[:3]]}
                for _, (a, b) in bons[:limite]]

    def copia(self) -> dict:
        """
        Há quantos dias existe algo gravado que só está neste computador. Não usa a
        rede: compara com o que o Git sabe do remoto desde a última sincronização.
        """
        remoto = bool(gitops.git(self.repo, "remote").stdout.strip())
        filtro = ["HEAD", "--not", "--remotes"] if remoto else ["--max-parents=0", "HEAD"]
        datas = [int(l) for l in gitops.git(self.repo, "log", "--format=%ct", *filtro).stdout.split()]
        dias = max(0, (_dt.date.today() - _dt.date.fromtimestamp(min(datas))).days) if datas else 0
        return {"remoto": remoto, "pendentes": len(datas) if remoto else 0, "dias": dias,
                "avisar": dias > DIAS_SEM_COPIA}

    def _sistema(self, est: dict) -> list[dict]:
        """Só afirma o que foi verificado agora nesta máquina."""
        repo, linhas = self.repo, []

        def linha(titulo: str, estado: str, detalhe: str, acao: str = "", comando: str = "") -> None:
            linhas.append({"titulo": titulo, "estado": estado, "detalhe": detalhe, "acao": acao, "comando": comando})

        ferramentas = saude.avaliar(repo)
        ruins = [c["detail"] for c in ferramentas["checks"] if c.get("status") != "ok"]
        linha("Ferramentas do cérebro", "ok" if ferramentas["status"] == "ok" else "problema",
              "; ".join(ruins) or f"Versão {ferramentas['running_tag']}")

        if est["pausado"]:
            linha("Agentes", "atencao", "Pausados. Só você retoma, pelo terminal", comando="cosmos resume")
        else:
            autos = [i for i in est["itens"] if i["tipo"] == "automation"]
            ligadas = sum(self._arquivos[i["caminho"]][1]["fm"].get("enabled") is True for i in autos)
            linha("Agentes", "ok", f"Não pausados; {ligadas} de {len(autos)} automações ligadas")

        mudancas = gitops.git(repo, "--no-optional-locks", "status", "--porcelain")
        if mudancas.returncode != 0:
            linha("Histórico", "problema", "O Git não respondeu nesta pasta")
        else:
            n = len(mudancas.stdout.splitlines())
            linha("Histórico", "atencao" if n else "ok",
                  f"Arquivos por gravar: {n}" if n else "Tudo gravado no Git", "gravar" if n else "")
            copia = self.copia()
            if not copia["remoto"]:
                linha("Cópia fora deste computador", "atencao", "Este cérebro só existe aqui. Peça ao Claude para "
                      "criar um repositório privado, ou guarde um arquivo de backup", comando="cosmos backup")
            else:
                k = copia["pendentes"]
                linha("Cópia fora deste computador", "atencao" if k else "ok",
                      f"Gravações por publicar: {k}" if k else "Publicada, até a última sincronização",
                      "sincronizar" if k else "")

        eventos = ledger.ler(repo, ordenado=True)
        if eventos:
            linha("Última atividade", "ok",
                  f"{eventos[-1].get('action', '')} por {eventos[-1].get('actor', '')}, "
                  f"{_dia_local(_data(eventos[-1].get('ts')))}")
        return linhas
