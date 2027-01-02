"""Painel (`cosmos panel`): leitura do cérebro, servidor local e vendorização."""
from __future__ import annotations

import datetime as dt
import http.client
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.cosmos import yamlio
from tools.painel import escrita, servidor
from tools.painel.escrita import Escritor, Recusa
from tools.painel.leitura import Leitor, dobrar

HOJE = dt.date.today()


def _id(prefixo: str, letra: str) -> str:
    return f"{prefixo}-20260930-{letra * 6}"


def _gravar(repo: Path, pasta: str, eid: str, corpo: str = "", **campos) -> str:
    fm = {"id": eid, "title": eid, "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(), **campos}
    yamlio.escrever(repo / pasta / f"{eid}.md", fm, corpo)
    return eid


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "areas" / "saude").mkdir(parents=True)
    yamlio.escrever(tmp_path / "areas" / "saude" / "state.md", {"title": "Saúde"})
    return tmp_path


def _itens(repo: Path) -> dict:
    return {i["id"]: i for i in Leitor(repo).estado()["itens"]}


def test_area_herdada_do_projeto(repo):
    prj = _gravar(repo, "projects/x", _id("PRJ", "A"), area="saude")
    tsk = _gravar(repo, "projects/x/tasks", _id("TSK", "A"), project=prj)
    est = Leitor(repo).estado()
    it = next(i for i in est["itens"] if i["id"] == tsk)
    assert (it["area"], it["area_propria"]) == ("saude", "")
    assert est["areas"][0]["titulo"] == "Saúde"
    assert {"de": tsk, "para": prj, "tipo": "projeto"} in est["ligacoes"]


@pytest.mark.parametrize("dias,situacao,grupo", [
    (-1, "todo", "atrasado"), (0, "todo", "hoje"), (1, "todo", "tarefa"),
    (-1, "done", ""), (-1, "cancelled", ""),
])
def test_grupo_pelo_prazo(repo, dias, situacao, grupo):
    # Sem aspas no YAML, a data chega como `date`, não como texto.
    tsk = _gravar(repo, "tasks", _id("TSK", "A"), status=situacao, due_date=HOJE + dt.timedelta(days=dias))
    assert _itens(repo)[tsk]["grupo"] == grupo


def test_inbox_citado_como_fonte_sai_da_fila(repo):
    a, b = _gravar(repo, "inbox", _id("INB", "A")), _gravar(repo, "inbox", _id("INB", "B"))
    _gravar(repo, "wiki", _id("NTE", "A"), provenance={"source_refs": [a]})
    itens = _itens(repo)
    assert (itens[a]["grupo"], itens[b]["grupo"]) == ("", "inbox")


def test_arquivo_quebrado_e_ligacao_quebrada_aparecem(repo):
    (repo / "wiki").mkdir()
    (repo / "wiki" / f"{_id('NTE', 'A')}.md").write_text("---\ntitle: [\n---\n", encoding="utf-8")
    _gravar(repo, "wiki", _id("NTE", "B"), f"ver [[{_id('NTE', 'C')}]]", relations="x", provenance=None)
    est = Leitor(repo).estado()
    assert [i["caminho"] for i in est["ilegiveis"]] == [f"wiki/{_id('NTE', 'A')}.md"]
    assert est["quebradas"] == [{"de": _id("NTE", "B"), "para": _id("NTE", "C")}]


def test_ferramentas_e_pastas_ocultas_ficam_fora(repo):
    for pasta in ("tools/x", ".claude", "runtime/handoffs", "projects/node_modules"):
        _gravar(repo, pasta, _id("NTE", "A"))
    assert _itens(repo) == {}


def test_versao_muda_so_quando_o_cerebro_muda(repo):
    leitor = Leitor(repo)
    v = leitor.atualizar()
    assert leitor.atualizar() == v
    nota = _gravar(repo, "wiki", _id("NTE", "A"))
    assert leitor.atualizar() != v and leitor.item(nota)
    (repo / "wiki" / f"{nota}.md").unlink()
    assert leitor.item(nota) is None


def test_busca_no_conteudo_sem_acento_com_trecho(repo):
    nota = _gravar(repo, "wiki", _id("NTE", "A"), "palavra " * 20 + "sobre a MEMÓRIA do sono")
    achados = Leitor(repo).buscar("memoria sono")
    assert achados["itens"][0]["id"] == nota and "MEMÓRIA" in achados["itens"][0]["trecho"]
    assert Leitor(repo).buscar("memoria ausente")["itens"] == []


def test_dobrar_mantem_o_tamanho():
    for texto in ("Memória", "İstanbul ﬁm ß", "日本 ½"):
        assert len(dobrar(texto)) == len(texto)


def test_sugestao_liga_assuntos_e_ignora_o_que_ja_esta_ligado(repo):
    a = _gravar(repo, "wiki", _id("NTE", "A"), "corrida longa melhora resistência")
    _gravar(repo, "wiki", _id("NTE", "B"), "corrida longa pede resistência")
    _gravar(repo, "wiki", _id("NTE", "C"), "imposto declarado cedo")
    leitor = Leitor(repo)
    assert {leitor._sugerir(leitor.estado())[0][k] for k in ("de", "para")} == {a, _id("NTE", "B")}
    _gravar(repo, "wiki", _id("NTE", "B"), f"corrida longa pede resistência [[{a}]]")
    assert leitor._sugerir(leitor.estado()) == []


# ------------------------------------------------------------------ servidor

@pytest.fixture
def pedir(repo):
    srv = servidor.criar(repo, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    porta = srv.server_address[1]

    def _pedir(metodo, caminho, corpo=None, **cab):
        con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
        cab = {"Host": f"127.0.0.1:{porta}", **{k.replace("_", "-"): v for k, v in cab.items()}}
        con.request(metodo, caminho, corpo, cab)
        r = con.getresponse()
        return r.status, r.read().decode(), dict(r.getheaders())

    yield _pedir
    srv.shutdown()
    srv.server_close()


def test_serve_a_pagina_e_todos_os_arquivos_citados(pedir):
    for caminho in servidor.ARQUIVOS:
        status, corpo, cab = pedir("GET", caminho)
        assert status == 200 and corpo and "default-src 'none'" in cab["Content-Security-Policy"]


@pytest.mark.parametrize("cab", [{"Host": "mal.example:80"}, {"Origin": "https://mal.example"},
                                 {"Origin": "null"}])
def test_recusa_pedido_de_fora(pedir, cab):
    assert pedir("GET", "/api/estado", **cab)[0] == 403


def test_escrita_exige_json(pedir):
    assert pedir("POST", "/api/captura", '{"texto":"x"}', Content_Type="text/plain")[0] == 415
    for corpo in ("[]", "{", '{"texto":"  "}'):
        assert pedir("POST", "/api/captura", corpo, Content_Type="application/json")[0] == 400


@pytest.mark.parametrize("corpo", [
    {"id": "x", "acao": "concluir"}, {"id": _id("TSK", "B"), "acao": "concluir"},
    {"id": _id("NTE", "A"), "acao": "concluir"}, {"id": _id("TSK", "A"), "acao": "apagar"},
    {"id": _id("TSK", "A"), "acao": "mudar"}, {"id": _id("TSK", "A"), "acao": "mudar", "titulo": "x"},
    {"id": _id("TSK", "A"), "acao": "mudar", "prazo": ["x"]}, {"id": _id("TSK", "A"), "acao": "triar", "destino": "task"},
])
def test_acao_desconhecida_ou_de_outro_tipo_e_recusada(repo, pedir, corpo):
    _gravar(repo, "tasks", _id("TSK", "A"), status="todo")
    _gravar(repo, "wiki", _id("NTE", "A"))
    status, _, _ = pedir("POST", "/api/acao", json.dumps(corpo), Content_Type="application/json")
    assert status in (400, 404)


def test_so_desfaz_o_que_este_painel_fez(pedir):
    for recibo in ("", "HEAD", "0" * 40, ["x"]):
        assert pedir("POST", "/api/desfazer", json.dumps({"recibo": recibo}), Content_Type="application/json")[0] == 404


@pytest.mark.parametrize("caminho", ["/../servidor.py", "/%2e%2e/servidor.py", "/api/item?id=../../AGENTS"])
def test_nao_serve_caminho_arbitrario(pedir, caminho):
    assert pedir("GET", caminho)[0] == 404


def test_estado_igual_nao_reenvia_o_cerebro(pedir):
    versao = json.loads(pedir("GET", "/api/estado")[1])["versao"]
    assert json.loads(pedir("GET", f"/api/estado?versao={versao}")[1]) == {"versao": versao, "igual": True}


# --------------------------------------------------------- cérebro de verdade

@pytest.fixture
def cerebro(tmp_path, monkeypatch):
    cfg = tmp_path / "gitconfig"
    cfg.write_text("[user]\n\tname = Dona\n\temail = owner@example.invalid\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for nome in ("COSMOS_ACTOR", "GIT_AUTHOR_EMAIL"):
        monkeypatch.delenv(nome, raising=False)
    repo = tmp_path / "cerebro"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    cosmos(repo, "init", "--privacy-class", "personal")
    cosmos(repo, "area", "create", "casa", "--title", "Casa")
    return repo


def cosmos(repo: Path, *args) -> dict:
    p = subprocess.run([sys.executable, str(servidor.acervo), *args], cwd=repo, check=True,
                       capture_output=True, text=True, encoding="utf-8")
    return json.loads(p.stdout) if p.stdout.startswith("{") else {}


def git(repo: Path, *args) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8").stdout


def test_captura_entra_pelo_cosmos_num_cerebro_novo(cerebro):
    assert (cerebro / "tools" / "painel" / "pagina" / "app-painel.js").is_file()
    assert (cerebro / "tools" / "painel" / "pagina" / "licenca-lucide.txt").is_file()

    texto = '-começa com hífen, "aspas" e\nduas linhas'
    eid = escrita.capturar(cerebro, texto)
    item = Leitor(cerebro).item(eid)
    assert item["corpo"].strip() == texto and item["grupo"] == "inbox"
    assert eid in git(cerebro, "log", "-1", "--format=%s")


def test_agir_e_desfazer_num_cerebro_de_verdade(cerebro):
    painel = escrita.Escritor(cerebro)
    tsk = cosmos(cerebro, "task", "create", "--title", "Pintar", "--due-date", HOJE.isoformat())["id"]
    hab = cosmos(cerebro, "habit", "create", "--title", "Correr")["id"]
    item = lambda eid: Leitor(cerebro).item(eid)
    antes = item(tsk)

    # O que a pessoa escreveu num editor não entra na mudança do painel, nem some com ela.
    nota = cerebro / "rascunho.md"
    nota.write_text("à mão\n", encoding="utf-8")
    feito = painel.agir(tsk, "concluir", {})
    assert item(tsk)["grupo"] == "" and nota.exists()
    assert "rascunho.md" not in git(cerebro, "show", "--name-only", "--format=", "HEAD")
    painel.desfazer(feito)
    assert item(tsk) == antes and nota.read_text(encoding="utf-8") == "à mão\n"

    amanha = (HOJE + dt.timedelta(days=1)).isoformat()
    mudou = painel.agir(tsk, "mudar", {"prazo": amanha, "prioridade": "high", "area": "casa", "situacao": "in_progress"})
    it = item(tsk)
    assert (it["prazo"], it["prioridade"], it["area"], it["situacao"]) == (amanha, "high", "casa", "in_progress")
    painel.agir(tsk, "mudar", {"prazo": "", "area": ""})
    assert (item(tsk)["prazo"], item(tsk)["area"]) == ("", "")
    with pytest.raises(escrita.Recusa, match="mudou depois"):
        painel.desfazer(mudou)

    cosmos(cerebro, "task", "update", tsk, "--field", "status=blocked", "--field", "blocked_reason=manual")
    painel.agir(tsk, "mudar", {"situacao": "todo"})
    assert item(tsk)["motivo_bloqueio"] == ""

    marca = painel.agir(hab, "registrar", {})
    assert item(hab)["resumo"]["last"] == HOJE.isoformat()
    painel.desfazer(marca)
    assert item(hab)["resumo"]["last"] == ""
    with pytest.raises(escrita.Recusa):         # cada recibo vale uma vez
        painel.desfazer(marca)
    assert not git(cerebro, "status", "--porcelain")


@pytest.mark.parametrize("destino,tipo,grupo", [("task", "task", "hoje"), ("note", "note", "rascunho"),
                                                ("source", "source", ""), ("archive", None, None)])
def test_triagem_leva_a_captura_ao_destino_e_volta(cerebro, destino, tipo, grupo):
    painel, texto = escrita.Escritor(cerebro), "-tinta azul\npara a sala"
    inb = escrita.capturar(cerebro, texto)
    feito = painel.agir(inb, "triar", {"destino": destino, "titulo": "--tinta", "area": "casa",
                                       "prazo": HOJE.isoformat()})
    itens = _itens(cerebro)
    assert itens[inb]["situacao"] == "archived" and not itens[inb]["grupo"]
    novos = [i for i in itens.values() if i["id"] != inb and i["tipo"] != "automation"]
    assert [(i["tipo"], i["grupo"], i["titulo"], i["area"]) for i in novos] == \
        ([(tipo, grupo, "--tinta", "casa")] if tipo else [])
    if tipo:
        assert Leitor(cerebro).item(novos[0]["id"])["corpo"].strip() == texto
    painel.desfazer(feito)
    assert [(i["id"], i["grupo"]) for i in _itens(cerebro).values() if i["tipo"] != "automation"] == [(inb, "inbox")]


def test_item_em_varias_areas_e_area_arquivada(repo):
    for slug, campos in (("familia", {}), ("antiga", {"status": "archived"}),
                         ("corpo", {"title": "Corpo", "previous_slugs": ["fisico"]})):
        yamlio.escrever(repo / "areas" / slug / "state.md", campos)
    a = _gravar(repo, "tasks", _id("TSK", "A"), status="todo", area="fisico", other_areas=["familia"])
    b = _gravar(repo, "tasks", _id("TSK", "B"), status="todo", area="antiga")
    c = _gravar(repo, "tasks", _id("TSK", "C"), status="todo", area="antiga", other_areas=["familia"])
    leitor, itens = Leitor(repo), _itens(repo)
    assert itens[a]["areas"] == ["corpo", "familia"] and itens[a]["area"] == "corpo"
    assert itens[b]["arquivado"] and not itens[b]["grupo"]
    assert itens[c]["area"] == "familia" and itens[c]["grupo"] == "tarefa"
    assert {l["slug"]: l["itens"] for l in leitor.saude()["areas"]} == \
        {"corpo": 1, "familia": 2, "saude": 0}


@pytest.mark.parametrize("feitos,vezes,status,grupo", [
    ([], 3, "active", "habito"), ([0], 3, "active", ""), ([40], 1, "active", "habito"), ([], 3, "paused", "")])
def test_habito_aparece_ate_ser_feito(repo, feitos, vezes, status, grupo):
    corpo = "## Registros\n\n" + "\n".join(f"- {HOJE - dt.timedelta(days=n)}: feito" for n in feitos)
    h = _gravar(repo, "habits", _id("HAB", "A"), corpo, status=status, times_per_week=vezes)
    it = _itens(repo)[h]
    assert it["grupo"] == grupo and it["resumo"]["times_per_week"] == vezes


# ------------------------------------------------- rotina da semana no painel

def _commit_antigo(repo: Path, dias: int) -> None:
    quando = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=dias)).isoformat()
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "antigo"], cwd=repo, check=True,
                   env={**os.environ, "GIT_COMMITTER_DATE": quando, "GIT_AUTHOR_DATE": quando})


@pytest.fixture
def remoto(cerebro, tmp_path):
    alvo = tmp_path / "remoto.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(alvo)], check=True)
    git(cerebro, "remote", "add", "origin", str(alvo))
    return alvo


def test_concluir_tarefa_que_se_repete_mostra_a_proxima(cerebro):
    painel = escrita.Escritor(cerebro)
    tsk = cosmos(cerebro, "task", "create", "--title", "Aluguel", "--due-date", HOJE.isoformat())["id"]
    painel.agir(tsk, "mudar", {"repete": "weekly"})
    assert _itens(cerebro)[tsk]["repete"] == "weekly"

    feito = painel.agir(tsk, "concluir", {})
    itens = _itens(cerebro)
    proxima = itens[itens[tsk]["proxima"]]
    assert (proxima["prazo"], proxima["repete"]) == ((HOJE + dt.timedelta(days=7)).isoformat(), "weekly")
    painel.desfazer(feito)
    itens = _itens(cerebro)
    assert proxima["id"] not in itens and itens[tsk]["proxima"] == "" and itens[tsk]["grupo"] == "hoje"

    painel.agir(tsk, "mudar", {"repete": ""})
    assert _itens(cerebro)[tsk]["repete"] == ""
    with pytest.raises(escrita.Recusa):
        painel.agir(tsk, "mudar", {"repete": "sempre"})


def test_focos_da_ultima_revisao(cerebro):
    a, b = (cosmos(cerebro, "task", "create", "--title", t)["id"] for t in ("Um", "Dois"))
    assert Leitor(cerebro).estado()["semana"] == {"revisao": "", "dia": "", "focos": []}
    rev = cosmos(cerebro, "review", "create", "--focus", a, "--focus", b)["id"]
    est = Leitor(cerebro).estado()
    assert est["semana"] == {"revisao": rev, "dia": HOJE.isoformat(), "focos": [a, b]}
    assert {"de": rev, "para": a, "tipo": "foco"} in est["ligacoes"]
    cosmos(cerebro, "task", "done", a)
    assert Leitor(cerebro).estado()["semana"]["focos"] == [b]


def test_criar_tarefa_direto_pelo_painel(cerebro):
    painel, texto = escrita.Escritor(cerebro), "--comprar tinta\nazul, 3 litros"
    tsk = painel.criar_tarefa(texto, HOJE.isoformat())
    it = Leitor(cerebro).item(tsk)
    assert (it["titulo"], it["grupo"], it["corpo"].strip()) == ("--comprar tinta", "hoje", texto)
    it = Leitor(cerebro).item(painel.criar_tarefa("x " * 300))
    assert len(it["titulo"]) <= escrita.MAX_TITULO and it["corpo"].strip() == ("x " * 300).strip()


def test_sem_remoto_a_copia_conta_desde_o_comeco(cerebro):
    assert Leitor(cerebro).copia() == {"remoto": False, "pendentes": 0, "dias": 0, "avisar": False}


def test_cerebro_antigo_sem_remoto_avisa(repo, monkeypatch, tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "Dona")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "owner@example.invalid")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    _commit_antigo(repo, 9)
    assert Leitor(repo).copia() == {"remoto": False, "pendentes": 0, "dias": 9, "avisar": True}


def test_copia_atrasada_e_sincronizar(cerebro, remoto):
    painel = escrita.Escritor(cerebro)
    painel.cerebro("sincronizar")
    assert Leitor(cerebro).copia() == {"remoto": True, "pendentes": 0, "dias": 0, "avisar": False}
    _commit_antigo(cerebro, 5)
    assert Leitor(cerebro).copia() == {"remoto": True, "pendentes": 1, "dias": 5, "avisar": True}
    painel.cerebro("sincronizar")
    assert Leitor(cerebro).copia()["pendentes"] == 0
    assert git(remoto, "rev-parse", "main") == git(cerebro, "rev-parse", "HEAD")


def test_sincronizar_que_nao_publica_diz_o_motivo(cerebro):
    with pytest.raises(escrita.Recusa, match="remoto"):
        escrita.Escritor(cerebro).cerebro("sincronizar")
    with pytest.raises(escrita.Recusa):
        escrita.Escritor(cerebro).cerebro("apagar")


def test_gravar_agora_limpa_o_que_estava_pendente(cerebro):
    (cerebro / "rascunho.md").write_text("à mão\n", encoding="utf-8")
    acoes = {v["titulo"]: v.get("acao") for v in Leitor(cerebro).saude()["sistema"]}
    assert acoes["Histórico"] == "gravar"
    escrita.Escritor(cerebro).cerebro("gravar")
    assert not git(cerebro, "status", "--porcelain")


def test_cada_aviso_diz_o_que_resolve(repo):
    _gravar(repo, "tasks", _id("TSK", "A"), status="todo", due_date=HOJE - dt.timedelta(days=1))
    velha = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=20)).isoformat()
    _gravar(repo, "inbox", _id("INB", "A"), created_at=velha, status="raw")
    (repo / "runtime").mkdir()
    (repo / "runtime" / "PAUSED").write_text("", encoding="utf-8")
    s = Leitor(repo).saude()
    acoes = {v["titulo"]: v.get("acao") or v.get("comando") for v in s["verificacoes"] + s["sistema"]
             if v["estado"] != "ok"}
    assert acoes["Prazos"] == "atrasados" and acoes["Caixa de entrada"] == "triagem"
    assert acoes["Agentes"] == "cosmos resume"


def test_rotas_novas(pedir):
    assert json.loads(pedir("GET", "/api/copia")[1])["avisar"] is False
    for rota, corpo in (("/api/tarefa", {"texto": " "}), ("/api/tarefa", {"texto": "x", "prazo": ["y"]}),
                        ("/api/cerebro", {"acao": "apagar"})):
        assert pedir("POST", rota, json.dumps(corpo), Content_Type="application/json")[0] == 400


# ------------------------------------------------------------- agentes e rotinas

def _rotina(repo, letra="A", **campos) -> str:
    desde = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=9)).isoformat()
    return _gravar(repo, "runtime/automations", _id("AUT", letra), type="automation", name="Organizador", agent="agent.organizador",
                   mode="propose", enabled=True, created_at=desde, enabled_at=desde, schedule="daily 00:00", **campos)


def _execucao(repo, letra, aut, *situacoes, **campos) -> str:
    return _gravar(repo, "runtime/runs", _id("RUN", letra), "Relatório com " + _id("TSK", "A"), type="run", agent="agent.organizador",
                   automation=aut, created_at=dt.datetime.now(dt.timezone.utc).isoformat(), **{"status": "completed", **campos},
                   proposals=[{"n": n, "action": "task.done", "id": _id("TSK", "A"), "status": s} for n, s in enumerate(situacoes, 1)])


def test_execucao_com_proposta_espera_a_pessoa_e_as_outras_nao(repo):
    _gravar(repo, "tasks", _id("TSK", "A"), status="todo")
    aut = _rotina(repo)
    a, b = _execucao(repo, "A", aut, "pending", "refused"), _execucao(repo, "B", aut, "accepted")
    tarefa = _gravar(repo, "runtime/runs", _id("RUN", "C"), type="run", status="running", task=_id("TSK", "A"))
    itens = _itens(repo)
    assert (itens[a]["grupo"], itens[b]["grupo"]) == ("proposta", "") and tarefa not in itens
    assert [p["status"] for p in Leitor(repo).item(a)["propostas"]] == ["pending", "refused"]
    assert Leitor(repo).estado()["ligacoes"] == []          # o relatório cita, mas não é conhecimento


def test_cockpit_diz_quando_cada_rotina_rodou(repo):
    aut = _rotina(repo)
    _execucao(repo, "A", aut, "pending", "applied", slot=f"{HOJE}T00:00")
    r, = Leitor(repo).saude()["rotinas"]
    assert (r["id"], r["ultima"]["situacao"], r["ultima"]["esperam"], r["ultima"]["feitas"]) == (aut, "completed", 1, 1)
    assert r["proxima"] == f"{HOJE + dt.timedelta(days=1)}T00:00"


@pytest.mark.parametrize("campos,estado", [
    ({"slot": f"{HOJE}T00:00"}, "ok"), ({"slot": f"{HOJE}T00:00", "status": "failed", "reason": "sem rede"}, "atencao"),
    ({"slot": f"{HOJE - dt.timedelta(days=3)}T00:00"}, "atencao")], ids=["rodou", "falhou", "não rodou"])
def test_rotina_que_nao_roda_pede_acao(repo, monkeypatch, campos, estado):
    monkeypatch.setattr("tools.cosmos.agentes.FOLGA", dt.timedelta(0))
    _execucao(repo, "A", _rotina(repo), **campos)
    v = next(v for v in Leitor(repo).saude()["verificacoes"] if v["titulo"] == "Rotinas")
    assert v["estado"] == estado


@pytest.mark.parametrize("acao,esperado", [("aceitar", "accept"), ("recusar", "decline")])
def test_resposta_a_proposta_vira_comando(repo, acao, esperado):
    run = _execucao(repo, "A", _rotina(repo), "pending", "pending")
    e = Escritor(repo)
    assert e._passos(Leitor(repo).item(run), acao, {"numeros": "1,2"}) == [["run", esperado, run, "1", "2"]]
    for ruim in ({}, {"numeros": "1; pause"}, {"numeros": ""}, {"numeros": "1", "x": "y"}):
        with pytest.raises(Recusa):
            e._passos(Leitor(repo).item(run), acao, ruim)
