"""Muitos itens: o que não mudou é reaproveitado, a busca tolera erro e o resultado é sempre o dos arquivos (Acervo §15)."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "TOOLING"))

from tools.cosmos import ids, indice, yamlio  # noqa: E402
from tools.cosmos.repo import ErroCosmos  # noqa: E402
from tools.painel.leitura import Leitor  # noqa: E402

LETRAS = ids.ALFABETO


def _eid(prefixo: str, n: int) -> str:
    return f"{prefixo}-20260930-" + "".join(LETRAS[n // len(LETRAS) ** k % len(LETRAS)] for k in range(6))


def gravar(repo: Path, n: int, titulo: str, corpo: str = "", pasta: str = "wiki", prefixo: str = "NTE", **campos) -> str:
    eid = _eid(prefixo, n)
    yamlio.escrever(repo / pasta / f"{eid}.md", {"id": eid, "type": ids.tipo_de(eid), "title": titulo, "status": "active", **campos}, corpo)
    return eid


@pytest.fixture
def repo(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / "areas").mkdir()
    for slug in ("saude", "casa"):
        yamlio.escrever(tmp_path / "areas" / slug / "state.md", {"title": slug})
    yield tmp_path
    yamlio.desligar_cache()


def envelhecer(repo: Path) -> None:
    """Um arquivo recém-gravado não entra na memória: outro igual em tamanho poderia sair no mesmo instante."""
    antes = time.time() - 60
    for p in repo.rglob("*.md"):
        os.utime(p, (antes, antes))


# ----------------------------------------------------------- busca que tolera erro

@pytest.mark.parametrize("escrito,certo", [
    ("corida", "corrida"), ("corrrida", "corrida"), ("corirda", "corrida"), ("orcamneto", "orçamento"), ("conpromiso", "compromisso")])
def test_erro_de_digitacao_acha_e_diz_o_que_entendeu(repo, escrito, certo):
    a = gravar(repo, 1, f"Plano de {certo}")
    gravar(repo, 2, "Outro assunto qualquer")
    r, = indice.buscar(repo, escrito)
    assert (r["id"], r["understood_as"]) == (a, {escrito: [indice.normalizar(certo)[0]]})


def test_entre_as_parecidas_vale_a_que_tem_as_mesmas_letras_e_empate_mostra_todas(repo):
    a, b, c = gravar(repo, 1, "corrida"), gravar(repo, 2, "comida"), gravar(repo, 3, "colida")
    assert [r["id"] for r in indice.buscar(repo, "corida")] == [a]
    assert [i["id"] for i in Leitor(repo).buscar("corida")["itens"]] == [a]
    r = Leitor(repo).buscar("cofida")
    assert {i["id"] for i in r["itens"]} == {b, c} and r["entendido"] == {"cofida": ["colida", "comida"]}


def test_palavra_que_existe_vale_como_foi_escrita(repo):
    a = gravar(repo, 1, "casa nova")
    gravar(repo, 2, "caso antigo")
    assert [(r["id"], "understood_as" in r) for r in indice.buscar(repo, "casa")] == [(a, False)]


def test_palavra_curta_ou_muito_diferente_nao_vira_outra(repo):
    gravar(repo, 1, "mar e lar")
    gravar(repo, 2, "compromisso")
    assert indice.buscar(repo, "bar") == [] and indice.buscar(repo, "computador") == []


def test_painel_tambem_tolera_e_avisa(repo):
    a = gravar(repo, 1, "Correr", "treino de corrida na rua")
    r = Leitor(repo).buscar("corida rua")
    assert [i["id"] for i in r["itens"]] == [a] and r["entendido"] == {"corida": ["corrida"]}
    assert "corrida" in r["itens"][0]["trecho"]
    assert Leitor(repo).buscar("corrida")["entendido"] == {}


# ------------------------------------------------------------------------ filtros

def test_filtra_por_area_tipo_e_periodo(repo):
    a = gravar(repo, 1, "Exame de sangue", area="saude", created_at="2026-01-10T10:00:00Z", updated_at="2026-01-12T10:00:00Z")
    b = gravar(repo, 2, "Exame da caldeira", area="casa", created_at="2026-05-01T10:00:00Z", updated_at="2026-05-02T10:00:00Z")
    c = gravar(repo, 3, "Marcar exame", pasta="tasks", prefixo="TSK", status="todo", area="saude",
               created_at="2026-01-10T10:00:00Z", updated_at="2026-06-01T10:00:00Z")
    def acha(**f):
        return {r["id"] for r in indice.buscar(repo, "exame", **f)}
    assert acha() == {a, b, c}
    assert acha(area="saude") == {a, c} and acha(tipo="task") == {c} and acha(area="saude", tipo="note") == {a}
    # Entra o que existia e foi mexido no período, mesmo que criado antes.
    assert acha(desde="2026-04-01") == {b, c} and acha(ate="2026-01-31") == {a, c} and acha(desde="2026-02-01", ate="2026-05-30") == {b, c}
    for ruim in ({"tipo": "xpto"}, {"desde": "ontem"}, {"area": "nenhuma"}):
        with pytest.raises(ErroCosmos):
            acha(**ruim)


# -------------------------------------------------------------- memória do que foi lido

def _ligar(repo) -> Path:
    yamlio.ligar_cache(repo, a_partir_de=0, minimo=1)
    return repo / ".git" / "cosmos-lidos.jsonl"


def test_so_o_que_mudou_e_relido(repo, monkeypatch):
    envelhecer(repo)
    for n in range(30):
        gravar(repo, n, f"Nota {n}", "corpo", valid_from=dt.date(2026, 1, 2), relations=[{"target": "x"}])
    envelhecer(repo)
    memoria = _ligar(repo)
    antes = indice.construir(repo)
    yamlio.guardar_cache()
    assert memoria.exists()
    _ligar(repo)
    abertos = []
    original = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda p, *a, **k: abertos.append(p.name) or original(p, *a, **k))
    gravar(repo, 3, "Nota mudada", "outro")
    assert indice.construir(repo) != antes
    assert [p for p in abertos if p.endswith(".md")] == [f"{_eid('NTE', 3)}.md"]


def test_memoria_devolve_exatamente_o_que_o_arquivo_diz_e_uma_copia(repo):
    casos = {"data": dt.date(2026, 1, 2), "hora": dt.datetime(2026, 1, 2, 3, 4, 5), "num": {1: "chave numérica"}, "vazio": None, "sim": True,
             "acento": "ação", "dolar": {"$data": "x"}}
    for n, (k, v) in enumerate(casos.items()):
        gravar(repo, n, k, "linha\n\n  ---\n fim", valor=v)
    envelhecer(repo)
    yamlio.desligar_cache()
    puro = {p.name: yamlio.ler(p) for p in (repo / "wiki").iterdir()}
    _ligar(repo); [yamlio.ler(p) for p in (repo / "wiki").iterdir()]; yamlio.guardar_cache()
    _ligar(repo)
    lido = {p.name: yamlio.ler(p) for p in (repo / "wiki").iterdir()}
    assert lido == puro and [type(a[0]["valor"]) for a in lido.values()] == [type(a[0]["valor"]) for a in puro.values()]
    p = next((repo / "wiki").iterdir())
    yamlio.ler(p)[0]["title"] = "mexido"
    assert yamlio.ler(p)[0]["title"] != "mexido"


def test_memoria_estragada_ou_de_outra_versao_nao_atrapalha(repo):
    a = gravar(repo, 1, "Nota")
    envelhecer(repo)
    for texto in ("lixo{", '{"v": "outra"}\n["wiki/x.md", 1, 1, {}, ""]\n', ""):
        (repo / ".git" / "cosmos-lidos.jsonl").write_text(texto, encoding="utf-8")
        _ligar(repo)
        assert list(indice.construir(repo)) == [a]


def test_item_apagado_sai_da_memoria(repo):
    gravar(repo, 1, "segredo que apaguei")
    gravar(repo, 2, "fica")
    envelhecer(repo)
    memoria = _ligar(repo)
    indice.construir(repo); yamlio.guardar_cache()
    assert "segredo que apaguei" in memoria.read_text(encoding="utf-8")
    (repo / "wiki" / f"{_eid('NTE', 1)}.md").unlink()
    gravar(repo, 3, "nova"); envelhecer(repo)
    _ligar(repo); indice.construir(repo); yamlio.guardar_cache()
    assert "segredo que apaguei" not in memoria.read_text(encoding="utf-8")


def test_com_tres_mil_itens_abre_e_busca_em_menos_de_um_segundo(repo):
    assuntos = ["corrida", "orçamento", "viagem", "leitura", "jardim", "reunião", "exame", "receita"]
    for n in range(3000):
        gravar(repo, n, f"{assuntos[n % 8]} {n}", f"Anotação sobre {assuntos[(n + 3) % 8]} e mais detalhes. " * 6, area="casa",
               created_at="2026-01-10T10:00:00Z", updated_at="2026-02-10T10:00:00Z", relations=[], provenance={"origin": "human", "source_refs": []})
    envelhecer(repo)
    yamlio.ligar_cache(repo)
    indice.construir(repo); yamlio.guardar_cache()
    def medir(f):
        tempos = []
        for _ in range(3):
            yamlio.ligar_cache(repo)
            ini = time.perf_counter(); f(); tempos.append(time.perf_counter() - ini)
        return min(tempos)
    limite = 1.0
    assert medir(lambda: Leitor(repo).estado()) < limite
    assert medir(lambda: indice.buscar(repo, "corida")) < limite
    leitor = Leitor(repo); leitor.estado()
    assert medir(lambda: leitor.buscar("orcamneto")) < limite


# ------------------------------------------------------------- uma lista de situações

def test_especificacao_e_codigo_tem_as_mesmas_situacoes():
    secao = (RAIZ / "SPECS/acervo.md").read_text(encoding="utf-8").split("### 7.7 ")[1].split("### 7.8")[0]
    escritas = {}
    for linha in re.findall(r"^\| (`.+?) \| (.+) \|$", secao, re.M):
        for tipo in re.findall(r"`(\w+)`", linha[0]):
            escritas[tipo] = tuple(re.findall(r"`(\w+)`", linha[1]))
    assert escritas == ids.SITUACOES
    fim = next(l for l in secao.splitlines() if "tiram o item das pendências" in l)
    assert set(re.findall(r"`(\w+)`", fim)) == ids.ENCERRADAS


def test_painel_usa_a_lista_do_codigo_e_sabe_dizer_todas():
    js = (RAIZ / "TOOLING/tools/painel/pagina/app-painel.js").read_text(encoding="utf-8")
    ditas = set(re.findall(r"(\w+): \"", js.split("const SITUACOES = {")[1].split("};")[0]))
    todas = {s for t in (*ids.SITUACOES.values(), *ids.SITUACOES_DO_RUNTIME.values()) for s in t}
    assert todas - ditas == set() and ids.FINAIS <= todas | {"canceled"}
    assert '"in_progress", "review"' not in js         # a ordem vem do servidor


def test_estado_do_painel_traz_as_situacoes(repo):
    est = Leitor(repo).estado()
    assert est["situacoes_da_tarefa"] == list(ids.SITUACOES["task"]) and set(est["finais"]) == ids.FINAIS
    json.dumps(est)


def test_duas_leituras_ao_mesmo_tempo_nao_se_atrapalham(repo):
    """O painel do computador e o do celular dividem a mesma memória."""
    from concurrent.futures import ThreadPoolExecutor
    for n in range(150):
        gravar(repo, n, f"Nota {n}")
    envelhecer(repo)
    memoria = _ligar(repo)

    def ler(_):
        achados = len(indice.construir(repo))
        yamlio.guardar_cache()
        return achados
    with ThreadPoolExecutor(6) as varias:
        assert set(varias.map(ler, range(18))) == {150}
    assert memoria.exists() and len(list(memoria.parent.glob("cosmos-lidos*"))) == 1


def test_palavra_de_item_so_do_computador_nao_aparece_no_celular(repo):
    gravar(repo, 1, "Consulta com psiquiatra", privacy="local_only")
    gravar(repo, 2, "Outra nota")
    assert Leitor(repo).buscar("psiquiatrra")["entendido"] == {"psiquiatrra": ["psiquiatra"]}
    assert Leitor(repo, sem_locais=True).buscar("psiquiatrra") == {"itens": [], "entendido": {}}


def test_rotina_que_falhou_da_ultima_vez_pede_atencao(repo):
    """Sem esperar o próximo horário: falha com sinal de tudo certo enganaria."""
    aut = gravar(repo, 1, "Guarda", pasta="runtime/automations", prefixo="AUT", name="Guarda", agent="agent.guarda", enabled=True,
                 enabled_at=ids.agora(), schedule="daily 08:00", created_at=ids.agora())
    for n, situacao in ((2, "completed"), (3, "failed")):
        gravar(repo, n, "Rodada", pasta="runtime/runs", prefixo="RUN", status=situacao, agent="agent.guarda", automation=aut,
               created_at=f"2026-09-30T0{n}:00:00Z")
        r, = Leitor(repo).saude()["rotinas"]
        assert (r["ultima"]["situacao"], r["faltou"]) == (situacao, situacao == "failed")
