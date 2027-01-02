"""Painel no celular (Acervo §21.3): desligado por padrão, um aparelho por código."""
from __future__ import annotations

import http.client
import json
import threading

import pytest

from test_painel import HOJE, _gravar, _id, cerebro, cosmos, repo  # noqa: F401  (fixtures)
from tools.painel import servidor
from tools.painel.acesso import Acesso, conferir_nome
from tools.painel.escrita import Recusa

NOME = "meu-pc.rede.example"


class Relogio:
    agora = 1_000_000.0

    def __call__(self):
        return self.agora


@pytest.fixture
def acesso(tmp_path):
    return Acesso(tmp_path / "celular.json", Relogio())


class Porta:
    def __init__(self, srv, host, origem):
        self.srv, self.host, self.origem = srv, host, origem

    def __call__(self, metodo, caminho, corpo=None, chave="", **cab):
        con = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=20)
        cab = {"Host": self.host, **({"Cookie": f"outro=1; {servidor.COOKIE}={chave}"} if chave else {}),
               **({"Content-Type": "application/json", "Origin": self.origem} if corpo is not None else {}),
               **{k.replace("_", "-"): v for k, v in cab.items()}}
        con.request(metodo, caminho, None if corpo is None else json.dumps(corpo), cab)
        r = con.getresponse()
        texto = r.read().decode()
        dados = json.loads(texto) if r.getheader("Content-Type", "").startswith("application/json") else texto
        return r.status, dados, r.getheader("Set-Cookie") or ""


def _ligar(repo, acesso):
    acesso.nome = NOME
    pc = servidor.Servidor(repo, 0, acesso)
    fone = servidor.Servidor(repo, 0, acesso, celular=True, escritor=pc.escritor)
    for s in (pc, fone):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    porta = pc.server_address[1]
    return pc, fone, Porta(pc, f"127.0.0.1:{porta}", f"http://127.0.0.1:{porta}"), Porta(fone, NOME, f"https://{NOME}")


@pytest.fixture
def par(repo, acesso):
    pc, fone, computador, celular = _ligar(repo, acesso)
    yield computador, celular
    for s in (pc, fone):
        s.shutdown()
        s.server_close()


def _parear(computador, celular, nome="Celular") -> str:
    codigo = computador("POST", "/api/aparelhos", {"acao": "codigo"})[1]["codigo"]
    status, _, cookie = celular("POST", "/api/entrar", {"codigo": codigo, "nome": nome})
    assert status == 200 and {"Secure", "HttpOnly", "Path=/"} <= set(cookie.split("; "))
    return cookie.split(";")[0].partition("=")[2]


# -------------------------------------------------------------------- acesso

def test_codigo_vale_uma_vez_e_por_cinco_minutos(acesso):
    codigo = acesso.gerar_codigo()
    assert acesso.quem(acesso.entrar(codigo, "Fone"))["nome"] == "Fone"
    with pytest.raises(Recusa):
        acesso.entrar(codigo, "Outro")
    codigo = acesso.gerar_codigo()
    acesso.relogio.agora += 301
    with pytest.raises(Recusa):
        acesso.entrar(codigo, "Tarde")


def test_cinco_erros_derrubam_o_codigo(acesso):
    codigo = acesso.gerar_codigo()
    for _ in range(5):
        with pytest.raises(Recusa):
            acesso.entrar("00000000" if codigo != "00000000" else "1", "x")
    with pytest.raises(Recusa):
        acesso.entrar(codigo, "x")


def test_aparelho_continua_depois_de_reiniciar_e_cai_sem_uso(acesso):
    acesso.nome = NOME
    chave = acesso.entrar(acesso.gerar_codigo(), "Fone")
    assert chave not in acesso.arquivo.read_text(encoding="utf-8")      # só o resumo dela fica no disco
    outro = Acesso(acesso.arquivo, acesso.relogio)
    assert outro.nome == NOME and outro.quem(chave)
    acesso.relogio.agora += 60 * 86400
    assert outro.quem(chave)                    # usar renova
    acesso.relogio.agora += 91 * 86400
    assert outro.quem(chave) is None and outro.aparelhos() == []


def test_arquivo_estragado_nao_autoriza_ninguem(acesso):
    chave = acesso.entrar(acesso.gerar_codigo(), "Fone")
    acesso.arquivo.write_text('{"aparelhos": [1, {"chave": null}]', encoding="utf-8")
    assert Acesso(acesso.arquivo).quem(chave) is None and Acesso(acesso.arquivo).quem("") is None


@pytest.mark.parametrize("dado,certo", [(f"https://{NOME}/", NOME), ("Meu-PC.Rede.Example", NOME),
                                        ("a b", ""), ("x/../y", ""), ("-a.b", ""), ("localhost", ""), ("127.0.0.1", "")])
def test_nome_do_computador_na_rede(dado, certo):
    if certo:
        assert conferir_nome(dado) == certo
    else:
        with pytest.raises(ValueError):
            conferir_nome(dado)


# ------------------------------------------------------------------- servidor

def test_aparelho_sem_autorizacao_so_ve_a_entrada(par):
    computador, celular = par
    status, pagina, _ = celular("GET", "/")
    assert status == 200 and "codigo" in pagina and "app-painel" not in pagina
    for caminho in ("/api/estado", "/api/item?id=x", "/api/busca?q=a", "/api/saude", "/api/copia", "/api/aparelhos",
                    "/app-painel.js"):
        assert celular("GET", caminho)[0] == 401, caminho
        assert celular("GET", caminho, chave="inventada")[0] == 401
    for rota in ("/api/captura", "/api/tarefa", "/api/acao", "/api/desfazer", "/api/cerebro", "/api/abrir", "/api/aparelhos"):
        assert celular("POST", rota, {"texto": "x", "acao": "codigo"})[0] == 401, rota
    assert celular("POST", "/api/entrar", {"codigo": "12345678", "nome": "x"})[0] == 403


def test_parear_usar_e_retirar(par):
    computador, celular = par
    chave = _parear(computador, celular)
    assert "app-painel" in celular("GET", "/", chave=chave)[1]
    est = celular("GET", "/api/estado", chave=chave)[1]
    assert est["celular"] is True and computador("GET", "/api/estado")[1]["celular"] is False
    lista = computador("GET", "/api/aparelhos")[1]
    assert lista["ligado"] and lista["endereco"] == f"https://{NOME}" and [a["nome"] for a in lista["aparelhos"]] == ["Celular"]
    assert "chave" not in lista["aparelhos"][0]
    # Do celular não se dá acesso a outro aparelho, nem se abre programa no computador.
    assert celular("POST", "/api/aparelhos", {"acao": "codigo"}, chave=chave)[0] == 403
    assert celular("POST", "/api/abrir", {"id": "x"}, chave=chave)[0] == 403
    computador("POST", "/api/aparelhos", {"acao": "retirar", "id": lista["aparelhos"][0]["id"]})
    assert celular("GET", "/api/estado", chave=chave)[0] == 401


def test_sair_pelo_proprio_aparelho(par):
    computador, celular = par
    chave = _parear(computador, celular)
    assert celular("POST", "/api/sair", {}, chave=chave)[0] == 200
    assert celular("GET", "/api/estado", chave=chave)[0] == 401


@pytest.mark.parametrize("cab", [{"Host": "mal.example"}, {"Host": "127.0.0.1:5219"}, {"Origin": "https://mal.example"},
                                 {"Origin": f"http://{NOME}"}])
def test_outro_endereco_e_recusado_mesmo_com_a_chave(par, cab):
    computador, celular = par
    assert celular("GET", "/api/estado", chave=_parear(computador, celular), **cab)[0] == 403


def test_o_nome_da_rede_nao_abre_a_porta_do_computador(par):
    assert par[0]("GET", "/api/estado", Host=NOME)[0] == 403


def test_item_preso_ao_computador_nao_vai_ao_celular(repo, par):
    computador, celular = par
    segredo = _gravar(repo, "wiki", _id("NTE", "A"), "palavra secreta", privacy="local_only", title="Exame")
    nota = _gravar(repo, "wiki", _id("NTE", "B"), f"ver [[{segredo}]] palavra")
    (repo / "wiki" / f"{_id('NTE', 'C')}--titulo-intimo.md").write_text("---\ntitle: [\n---\n", encoding="utf-8")
    chave = _parear(computador, celular)
    est = celular("GET", "/api/estado", chave=chave)[1]
    assert [i["id"] for i in est["itens"]] == [nota] and est["so_no_computador"] == 1
    assert est["quebradas"] == [] and "Exame" not in json.dumps(est)
    assert "titulo-intimo" not in json.dumps(est) + json.dumps(celular("GET", "/api/saude", chave=chave)[1])
    assert celular("GET", f"/api/item?id={segredo}", chave=chave)[0] == 404
    assert celular("POST", "/api/acao", {"id": segredo, "acao": "mudar", "area": ""}, chave=chave)[0] == 404
    assert [a["id"] for a in celular("GET", "/api/busca?q=palavra", chave=chave)[1]["itens"]] == [nota]
    assert len(computador("GET", "/api/estado")[1]["itens"]) == 2


def test_concluir_no_celular_aparece_no_computador(cerebro, acesso):
    tsk = cosmos(cerebro, "task", "create", "--title", "Pintar", "--due-date", HOJE.isoformat())["id"]
    pc, fone, computador, celular = _ligar(cerebro, acesso)
    try:
        chave = _parear(computador, celular)
        recibo = celular("POST", "/api/acao", {"id": tsk, "acao": "concluir"}, chave=chave)[1]["recibo"]
        assert computador("GET", f"/api/item?id={tsk}")[1]["situacao"] == "done"
        assert celular("POST", "/api/desfazer", {"recibo": recibo}, chave=chave)[0] == 200
        assert computador("GET", f"/api/item?id={tsk}")[1]["situacao"] == "todo"
    finally:
        for s in (pc, fone):
            s.shutdown()
            s.server_close()


def test_desligado_por_padrao(repo):
    srvs = servidor.montar(repo, 0, None)
    threading.Thread(target=srvs[0].serve_forever, daemon=True).start()
    try:
        assert len(srvs) == 1 and srvs[0].server_address[0] == "127.0.0.1"
        assert Porta(srvs[0], f"127.0.0.1:{srvs[0].server_address[1]}", "")("GET", "/api/aparelhos")[1] == \
            {"ligado": False, "endereco": "", "aparelhos": []}
    finally:
        srvs[0].shutdown()
        for s in srvs:
            s.server_close()


def test_ligar_sem_nome_explica_e_depois_lembra(cerebro, monkeypatch):
    monkeypatch.setattr(servidor, "PORTA_CELULAR", 0)
    with pytest.raises(ValueError, match="--phone"):
        servidor.montar(cerebro, 0, "")
    for nome in (NOME, ""):
        srvs = servidor.montar(cerebro, 0, nome)
        assert [s.celular for s in srvs] == [False, True] and srvs[1].server_address[0] == "127.0.0.1"
        assert srvs[0].acesso.nome == NOME
        for s in srvs:
            s.server_close()
