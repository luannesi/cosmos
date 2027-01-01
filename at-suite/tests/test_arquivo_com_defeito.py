"""Texto comum não estraga um item, e um arquivo com defeito não derruba os outros (Acervo §7.1)."""
from __future__ import annotations

import pytest

from harness import HUMAN, find_entity, frontmatter

pytestmark = pytest.mark.acervo

TITULO = "Receita --- bolo de cenoura"


def cria(cosmos, *args) -> str:
    return cosmos(*args, identity=HUMAN, expect_ok=True).json()["id"]


def quebra(repo, eid: str) -> None:
    find_entity(repo, eid).write_text("---\ntitle: a: b: [\n---\ntexto\n", encoding="utf-8", newline="\n")


def test_titulo_com_tres_hifens_fica_inteiro(repo, cosmos):
    # O texto vai pela entrada: no Windows, o `cosmos.cmd` corta o argumento na primeira linha.
    nota = cosmos("note", "create", "--title", TITULO, "--body", "-", entrada="antes\n\n---\n\ndepois",
                  identity=HUMAN, expect_ok=True).json()["id"]
    r = cosmos("note", "show", nota, identity=HUMAN, expect_ok=True).json()
    assert r["frontmatter"]["title"] == TITULO and r["frontmatter"]["status"] == "active"
    assert "antes" in r["body"] and "depois" in r["body"]
    cosmos("note", "update", nota, "--sensitive", "yes", identity=HUMAN, expect_ok=True)
    assert frontmatter(find_entity(repo, nota))["title"] == TITULO


def test_captura_com_tres_hifens_lista_e_arquiva(cosmos):
    eid = cria(cosmos, "inbox", "add", "--text", f"{TITULO}: 3 ovos")
    assert [i["id"] for i in cosmos("inbox", "list", identity=HUMAN, expect_ok=True).json()] == [eid]
    cosmos("inbox", "update", eid, "--field", "status=archived", identity=HUMAN, expect_ok=True)
    assert cosmos("inbox", "list", identity=HUMAN, expect_ok=True).json() == []


def test_arquivo_com_bom_do_windows_continua_legivel(repo, cosmos):
    nota = cria(cosmos, "note", "create", "--title", "Do Bloco de Notas")
    p = find_entity(repo, nota)
    p.write_bytes(b"\xef\xbb\xbf" + p.read_bytes())
    assert cosmos("note", "show", nota, identity=HUMAN, expect_ok=True).json()["frontmatter"]["id"] == nota


def test_um_arquivo_com_defeito_vira_aviso_e_o_resto_segue(repo, cosmos):
    projeto = cria(cosmos, "project", "create", "--title", "Casa")
    boa = cria(cosmos, "task", "create", "--title", "Boa", "--project", projeto)
    ruim = cria(cosmos, "note", "create", "--title", "Ruim")
    quebra(repo, ruim)

    r = cosmos("task", "list", identity=HUMAN, expect_ok=True)
    assert [t["id"] for t in r.json()] == [boa]
    assert ruim in r.stderr and "cosmos validate" in r.stderr
    for comando in (("habit", "list"), ("conflict", "list"), ("search", "boa"), ("context",),
                    ("task", "done", boa)):
        cosmos(*comando, identity=HUMAN, expect_ok=True)
    estado = cosmos("status", identity=HUMAN, expect_ok=True).json()
    assert [ruim in rel for rel in estado["unreadable"]] == [True]
    cria(cosmos, "task", "create", "--title", "Outra", "--project", projeto)
    assert cosmos("validate", identity=HUMAN).mentions(ruim)


def test_abrir_o_item_com_defeito_diz_qual_e_o_arquivo(repo, cosmos):
    ruim = cria(cosmos, "note", "create", "--title", "Ruim")
    quebra(repo, ruim)
    for comando in (("show", ruim), ("update", ruim, "--title", "x")):
        r = cosmos("note", *comando, identity=HUMAN, expect_ok=False)
        assert ruim in r.stderr and "Traceback" not in r.stderr


def test_tarefa_nova_num_projeto_com_defeito_nao_falha_no_meio(repo, cosmos):
    projeto = cria(cosmos, "project", "create", "--title", "Casa")
    quebra(repo, projeto)
    tarefa = cria(cosmos, "task", "create", "--title", "Nova", "--project", projeto)
    assert [t["id"] for t in cosmos("task", "list", identity=HUMAN, expect_ok=True).json()] == [tarefa]
