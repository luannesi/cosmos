"""
Nenhum comando pode perder ou esconder conteúdo em silêncio.

Cada teste reproduz uma falha encontrada em uso simulado de um cérebro com
várias áreas e duas máquinas.
"""
from __future__ import annotations

import pytest

from harness import CLI, HUMAN, git

pytestmark = pytest.mark.acervo


def _nota(cosmos, titulo, corpo):
    return cosmos("note", "create", "--title", titulo, "--body", corpo,
                 identity=HUMAN, expect_ok=True).json()["id"]


def _sem_marcadores(repo):
    for p in repo.rglob("*"):
        if p.is_file() and ".git" not in p.parts and p.suffix in (".md", ".json", ".yaml"):
            texto = p.read_text(encoding="utf-8")
            assert "<<<<<<< " not in texto and ">>>>>>> " not in texto, p


def test_texto_de_varias_linhas_pela_entrada_padrao(cosmos):
    """§21: `-` lê a entrada padrão; no Windows o `.cmd` cortaria o argumento."""
    texto = "Primeira linha: ação\n\n- segunda\n- terceira"
    nid = _nota(cosmos, "Longa", "x")
    cosmos("note", "update", nid, "--body", "-", entrada=texto, identity=HUMAN, expect_ok=True)
    assert texto in cosmos("note", "show", nid, identity=HUMAN, expect_ok=True).json()["body"]
    inb = cosmos("inbox", "add", "--text", "-", entrada=texto, identity=HUMAN, expect_ok=True)
    assert texto in cosmos("inbox", "show", inb.json()["id"], identity=HUMAN, expect_ok=True).json()["body"]


def test_sync_preserva_os_dois_textos(repo, cosmos, clone):
    """§17.3 ordem 6: o texto da nota sobrevive, inclusive com `=======` e tabela."""
    nid = _nota(cosmos, "Disputada", "original")
    outro = clone("outro")
    cosmos_outro = CLI(cosmos.binary, outro, "cosmos")

    um = "Texto da máquina um\n=======\nfim da um"
    dois = "Texto da máquina dois\n\n| a | b |\n| --- | --- |\n| 1 | 2 |"
    cosmos("note", "update", nid, "--body", "-", entrada=um, identity=HUMAN, expect_ok=True)
    cosmos_outro("note", "update", nid, "--body", "-", entrada=dois, identity=HUMAN, expect_ok=True)
    assert cosmos_outro("sync", identity=HUMAN, expect_ok=True).json()["synced"]

    corpo = cosmos_outro("note", "show", nid, identity=HUMAN, expect_ok=True).json()["body"]
    assert um in corpo and dois in corpo, corpo
    _sem_marcadores(outro)


def test_sync_regenera_indices_em_conflito(repo, cosmos, clone):
    """§17.3 ordem 4: índice em conflito é refeito, nunca publicado com marcador."""
    cosmos("index", "rebuild", identity=HUMAN, expect_ok=True)
    cosmos("commit", "-m", "indices", identity=HUMAN, expect_ok=True)
    outro = clone("outro")
    cosmos_outro = CLI(cosmos.binary, outro, "cosmos")
    for cli, titulo in ((cosmos, "Ideia primeira"), (cosmos_outro, "Ideia segunda")):
        _nota(cli, titulo, "texto")
        cli("index", "rebuild", identity=HUMAN, expect_ok=True)
        cli("commit", "-m", "indices", identity=HUMAN, expect_ok=True)
    assert cosmos_outro("sync", identity=HUMAN, expect_ok=True).json()["synced"]

    _sem_marcadores(outro)
    achados = cosmos_outro("search", "ideia", identity=HUMAN, expect_ok=True).json()
    assert {a["title"] for a in achados} == {"Ideia primeira", "Ideia segunda"}


def test_sync_sem_solucao_nao_altera_nem_publica(repo, cosmos, clone):
    """Conflito em arquivo que não é entidade: volta ao estado local e avisa."""
    outro = clone("outro")
    cosmos_outro = CLI(cosmos.binary, outro, "cosmos")
    for r, texto in ((repo, "um\n"), (outro, "dois\n")):
        (r / "resources" / "lista.txt").write_text(texto, encoding="utf-8")
    cosmos("commit", "-m", "lista", identity=HUMAN, expect_ok=True)
    remoto = git(repo, "rev-parse", "HEAD", identity=HUMAN)

    res = cosmos_outro("sync", identity=HUMAN)
    assert not res.ok and res.json()["blocked"] == ["resources/lista.txt"]
    assert (outro / "resources" / "lista.txt").read_text(encoding="utf-8") == "dois\n"
    assert git(repo, "rev-parse", "HEAD", identity=HUMAN) == remoto


def test_busca_acha_nota_criada_depois_do_indice(repo, cosmos):
    cosmos("index", "rebuild", identity=HUMAN, expect_ok=True)
    nid = _nota(cosmos, "Dormir bem melhora o foco", "texto")
    achados = cosmos("search", "dormir", identity=HUMAN, expect_ok=True).json()
    assert [a["id"] for a in achados] == [nid]


def test_init_recusa_cerebro_existente(repo, cosmos):
    antes = git(repo, "rev-parse", "HEAD", identity=HUMAN)
    res = cosmos("init", "--privacy-class", "personal", identity=HUMAN)
    assert not res.ok
    assert git(repo, "rev-parse", "HEAD", identity=HUMAN) == antes


def test_bootstrap_sync_preserva_dono_e_backlog(repo, cosmos):
    agents = repo / "AGENTS.md"
    dono = next(l for l in agents.read_text(encoding="utf-8").splitlines()
                if l.startswith("Proprietário:"))
    agents.write_text(agents.read_text(encoding="utf-8").replace(
        "(vazio — esta seção é do proprietário)", "- rever o orçamento"), encoding="utf-8")
    cosmos("bootstrap", "sync", identity=HUMAN, expect_ok=True)
    depois = agents.read_text(encoding="utf-8")
    assert dono in depois and "- rever o orçamento" in depois


def test_importacao_nao_sobrescreve_homonimos(repo, cosmos, tmp_path):
    origem = tmp_path / "legado"
    for pasta, texto in (("a", "um"), ("b", "dois")):
        (origem / pasta).mkdir(parents=True)
        (origem / pasta / "x.txt").write_text(texto, encoding="utf-8")
    cosmos("vault", "import", str(origem), identity=HUMAN, expect_ok=True)
    textos = {p.read_text(encoding="utf-8") for p in (repo / "inbox").glob("x*.txt")}
    assert textos == {"um", "dois"}
