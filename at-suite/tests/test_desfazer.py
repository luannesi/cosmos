"""`cosmos undo`: volta atrás em uma mudança de item sem perder o que veio depois (Acervo §18.2)."""
from __future__ import annotations

import pytest

from harness import AGENT, HUMAN, events, find_entity, frontmatter, git

pytestmark = pytest.mark.acervo


def criar(cosmos, tipo, titulo, *args) -> str:
    return cosmos(tipo, "create", "--title", titulo, *args, identity=HUMAN, expect_ok=True).json()["id"]


def head(repo) -> str:
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def fazer(repo, cosmos, *args) -> str:
    cosmos(*args, identity=HUMAN, expect_ok=True)
    return head(repo)


def em_ordem(repo, cosmos) -> bool:
    return cosmos("validate", identity=HUMAN).ok and not git(repo, "status", "--porcelain").stdout


@pytest.mark.parametrize("quem", [HUMAN, AGENT], ids=["pessoa", "agente"])
def test_desfaz_a_conclusao_e_refaz_os_estados(repo, cosmos, quem):
    cosmos("area", "create", "casa", "--title", "Casa", identity=HUMAN, expect_ok=True)
    prj = criar(cosmos, "project", "Reforma", "--area", "casa")
    a, b = (criar(cosmos, "task", t, "--project", prj) for t in ("Pintar", "Lixar"))
    antes = find_entity(repo, a).read_text(encoding="utf-8")
    feito = fazer(repo, cosmos, "task", "done", a)
    fazer(repo, cosmos, "task", "done", b)          # mexe no mesmo estado do projeto
    r = cosmos("undo", feito, identity=quem, expect_ok=True).json()
    assert r["items"] == [a]
    assert find_entity(repo, a).read_text(encoding="utf-8") == antes
    assert frontmatter(find_entity(repo, prj).parent / "state.md")["open_tasks"] == [a]
    assert a in str(frontmatter(repo / "areas/casa/state.md")["open_tasks"])
    acoes = [e["action"] for e in events(repo) if e["entity_id"] == a]
    assert acoes[-2:] == ["task.done", "undo"], "o registro guarda a mudança e a volta"
    assert em_ordem(repo, cosmos)


def test_desfaz_criacao_e_arquivamento_de_uma_vez(repo, cosmos):
    inb = cosmos("inbox", "add", "--text", "comprar tinta", identity=HUMAN, expect_ok=True).json()["id"]
    tsk = criar(cosmos, "task", "Comprar tinta", "--source-refs", inb)
    c1 = head(repo)
    c2 = fazer(repo, cosmos, "inbox", "update", inb, "--field", "status=archived")
    cosmos("undo", c1, c2, identity=HUMAN, expect_ok=True)
    assert not list(repo.rglob(f"{tsk}*")) and frontmatter(find_entity(repo, inb))["status"] == "raw"
    assert em_ordem(repo, cosmos)


def test_desfaz_a_troca_de_titulo_com_o_nome_do_arquivo(repo, cosmos):
    t = criar(cosmos, "task", "Nome velho")
    nome = find_entity(repo, t).name
    c = fazer(repo, cosmos, "task", "update", t, "--title", "Nome novo")
    cosmos("undo", c, identity=HUMAN, expect_ok=True)
    assert find_entity(repo, t).name == nome and len(list(repo.rglob(f"{t}*.md"))) == 1


def test_desfaz_a_criacao_de_um_projeto_so_se_ninguem_o_usa(repo, cosmos):
    livre, usado = (criar(cosmos, "project", t) for t in ("Livre", "Usado"))
    c_usado, c_livre = head(repo), git(repo, "rev-parse", "HEAD^").stdout.strip()
    criar(cosmos, "task", "Primeiro passo", "--project", usado)
    r = cosmos("undo", c_usado, identity=HUMAN)
    assert not r.ok and "já é usado" in r.stderr and find_entity(repo, usado)
    cosmos("undo", c_livre, identity=HUMAN, expect_ok=True)
    assert not list(repo.rglob(f"{livre}*")) and em_ordem(repo, cosmos)


def test_recusa_se_o_item_mudou_depois(repo, cosmos):
    t = criar(cosmos, "task", "Ligar")
    c = fazer(repo, cosmos, "task", "update", t, "--priority", "high")
    p = find_entity(repo, t)
    p.write_text(p.read_text(encoding="utf-8") + "\nescrito à mão\n", encoding="utf-8")
    texto, antes = p.read_text(encoding="utf-8"), head(repo)
    r = cosmos("undo", c, identity=HUMAN)
    assert not r.ok and "mudou depois" in r.stderr
    assert p.read_text(encoding="utf-8") == texto and head(repo) == antes


def test_recusa_o_que_nao_e_mudanca_de_item(repo, cosmos):
    cosmos("area", "create", "casa", "--title", "Casa", identity=HUMAN, expect_ok=True)
    apv = criar(cosmos, "approval", "Publicar")
    c_apv = head(repo)
    assert not cosmos("undo", c_apv, identity=HUMAN).ok and find_entity(repo, apv)
    pausa = fazer(repo, cosmos, "pause")
    for alvo in (pausa, "0" * 40, "--all", git(repo, "rev-list", "--max-parents=0", "HEAD").stdout.split()[0]):
        antes = head(repo)
        assert not cosmos("undo", alvo, identity=HUMAN).ok
        assert head(repo) == antes and not git(repo, "status", "--porcelain").stdout


def test_agente_nao_desfaz_protecao_de_privacidade(repo, cosmos):
    t = criar(cosmos, "task", "Exame")
    c = fazer(repo, cosmos, "task", "update", t, "--privacy", "local_only")
    r = cosmos("undo", c, identity=AGENT)
    assert not r.ok and "A4" in r.stderr
    assert frontmatter(find_entity(repo, t))["privacy"] == "local_only"
    assert cosmos("undo", c, identity=HUMAN).ok
