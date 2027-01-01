"""Ligações e busca saem sempre dos arquivos, e anexo perdido aparece (Acervo §15, §8.8)."""
from __future__ import annotations

import pytest

from harness import HUMAN, find_entity, frontmatter, git

pytestmark = pytest.mark.acervo


def cria(cosmos, *args) -> str:
    return cosmos(*args, identity=HUMAN, expect_ok=True).json()["id"]


def avisos(cosmos) -> str:
    return "".join(map(str, cosmos("validate", identity=HUMAN, expect_ok=True).json()))


def test_ligacao_nova_aparece_sem_refazer_o_indice(repo, cosmos):
    a = cria(cosmos, "note", "create", "--title", "A")
    cosmos("index", "rebuild", identity=HUMAN, expect_ok=True)
    b = cria(cosmos, "note", "create", "--title", "B", "--body", f"ver [[{a}]]")
    assert [v["id"] for v in cosmos("graph", "neighbors", a, identity=HUMAN, expect_ok=True).json()] == [b]
    cosmos("note", "update", b, "--body", "sem link", identity=HUMAN, expect_ok=True)
    assert cosmos("graph", "neighbors", a, identity=HUMAN, expect_ok=True).json() == []


def test_indice_nao_entra_no_historico(repo, cosmos):
    cria(cosmos, "note", "create", "--title", "A")
    cosmos("index", "rebuild", identity=HUMAN, expect_ok=True)
    cosmos("automation", "sync", identity=HUMAN, expect_ok=True)
    assert (repo / "indexes/bm25.json").exists() and (repo / "graph/graph.json").exists()
    assert git(repo, "status", "--porcelain").stdout == ""
    cosmos("commit", "--message", "x", identity=HUMAN, expect_ok=True)
    assert git(repo, "ls-files", "indexes", "graph").stdout == ""
    assert not (repo / ".github/workflows/rebuild-indexes.yml").exists()


def test_arquivo_solto_vira_aviso_e_a_busca_acha_pelo_nome(repo, cosmos):
    (repo / "resources/Contrato do aluguel.pdf").write_bytes(b"%PDF-1.4 \xff\xfe")
    git(repo, "add", "-A")
    assert "Contrato do aluguel.pdf" in avisos(cosmos)
    achado = cosmos("search", "aluguel", identity=HUMAN, expect_ok=True).json()
    assert [(r["type"], r["path"]) for r in achado] == [("file", "resources/Contrato do aluguel.pdf")]

    doc = cria(cosmos, "document", "create", "--title", "Casa da praia",
               "--file", "resources/Contrato do aluguel.pdf")
    assert frontmatter(find_entity(repo, doc))["file"] == "resources/Contrato do aluguel.pdf"
    assert avisos(cosmos) == ""
    achado = cosmos("search", "aluguel", identity=HUMAN, expect_ok=True).json()
    assert [r["id"] for r in achado] == [doc], "com registro, quem responde é ele"


def test_arquivo_citado_numa_nota_nao_esta_solto(repo, cosmos):
    (repo / "wiki/planta.png").write_bytes(b"\x89PNG")
    cria(cosmos, "note", "create", "--title", "Obra", "--body", "![a planta](planta.png)")
    assert avisos(cosmos) == ""


@pytest.mark.parametrize("alvo,dica", [
    ("resources/nao-existe.pdf", "não existe"), ("../fora.pdf", "resources/"), ("/etc/hostname", "resources/"),
    ("resources", "não existe"),
])
def test_registro_de_arquivo_que_falta_e_recusado(repo, cosmos, alvo, dica):
    r = cosmos("document", "create", "--title", "X", "--file", alvo, identity=HUMAN)
    assert not r.ok and dica in r.stderr
    r = cosmos("document", "create", "--title", "X", "--field", f"file={alvo}", identity=HUMAN)
    assert not r.ok and dica in r.stderr


def test_arquivo_registrado_que_sumiu_e_acusado(repo, cosmos):
    p = repo / "resources/nota-fiscal.pdf"
    p.write_bytes(b"%PDF")
    cria(cosmos, "document", "create", "--title", "Geladeira", "--file", "resources/nota-fiscal.pdf")
    p.unlink()
    r = cosmos("validate", identity=HUMAN)
    assert not r.ok and r.mentions("resources/nota-fiscal.pdf", "[reference]")
