"""Painel (`cosmos panel`): leitura do cérebro, servidor local e vendorização."""
from __future__ import annotations

import datetime as dt
import http.client
import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.cosmos import yamlio
from tools.painel import servidor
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
    assert next(i for i in est["itens"] if i["id"] == tsk)["area"] == "saude"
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
    for pasta in ("tools/x", ".claude", "runtime/runs", "projects/node_modules"):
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
    assert achados[0]["id"] == nota and "MEMÓRIA" in achados[0]["trecho"]
    assert Leitor(repo).buscar("memoria ausente") == []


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


@pytest.mark.parametrize("caminho", ["/../servidor.py", "/%2e%2e/servidor.py", "/api/item?id=../../AGENTS"])
def test_nao_serve_caminho_arbitrario(pedir, caminho):
    assert pedir("GET", caminho)[0] == 404


def test_estado_igual_nao_reenvia_o_cerebro(pedir):
    versao = json.loads(pedir("GET", "/api/estado")[1])["versao"]
    assert json.loads(pedir("GET", f"/api/estado?versao={versao}")[1]) == {"versao": versao, "igual": True}


# --------------------------------------------------------- cérebro de verdade

def test_captura_entra_pelo_cosmos_num_cerebro_novo(tmp_path, monkeypatch):
    cfg = tmp_path / "gitconfig"
    cfg.write_text("[user]\n\tname = Dona\n\temail = owner@example.invalid\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for nome in ("COSMOS_ACTOR", "GIT_AUTHOR_EMAIL"):
        monkeypatch.delenv(nome, raising=False)
    repo = tmp_path / "cerebro"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run([sys.executable, str(servidor.acervo), "init", "--privacy-class", "personal"],
                   cwd=repo, check=True, capture_output=True)
    assert (repo / "tools" / "painel" / "pagina" / "app-painel.js").is_file()
    assert (repo / "tools" / "painel" / "pagina" / "licenca-lucide.txt").is_file()

    texto = '-começa com hífen, "aspas" e\nduas linhas'
    eid = servidor.capturar(repo, texto)
    item = Leitor(repo).item(eid)
    assert item["corpo"].strip() == texto and item["grupo"] == "inbox"
    log = subprocess.run(["git", "log", "-1", "--format=%s"], cwd=repo, capture_output=True, text=True)
    assert eid in log.stdout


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
