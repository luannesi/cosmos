"""Nome dos arquivos (Acervo §7.2): código primeiro, título depois, links pelo código."""
from __future__ import annotations

import subprocess

import pytest

from harness import AGENT, CLI, HUMAN, events, find_entity, frontmatter, git

pytestmark = pytest.mark.acervo


def criar(cosmos, tipo, titulo, *args, quem=HUMAN) -> str:
    return cosmos(tipo, "create", "--title", titulo, *args, identity=quem,
                  expect_ok=True).json()["id"]


def test_nome_e_pasta_de_projeto(repo, cosmos):
    prj = criar(cosmos, "project", "Correr 10 km")
    tsk = criar(cosmos, "task", "Comprar tênis: nº 42?", "--project", prj)
    rel = find_entity(repo, tsk).relative_to(repo).as_posix()
    assert rel == f"projects/{prj}--correr-10-km/tasks/{tsk}--comprar-tenis-no-42.md"
    cosmos("project", "update", prj, "--title", "Correr 21 km", identity=HUMAN, expect_ok=True)
    p = find_entity(repo, prj)
    assert p.name == f"{prj}--correr-21-km.md"
    assert p.parent.name == f"{prj}--correr-10-km", "a pasta não muda: outra máquina pode usá-la"
    assert cosmos("validate", identity=HUMAN).ok


def test_links_seguem_pelo_codigo(repo, cosmos):
    a = criar(cosmos, "note", "Primeira")
    b = criar(cosmos, "note", "Segunda", "--body", f"[[{a}]]")
    c = criar(cosmos, "note", "Terceira", "--body", f"[[{a}--primeira|a primeira]]")
    cosmos("note", "update", a, "--title", "Renomeada", identity=HUMAN, expect_ok=True)
    cosmos("graph", "build", identity=HUMAN, expect_ok=True)
    viz = {v["id"] for v in cosmos("graph", "neighbors", a, identity=HUMAN).json()}
    assert {b, c} <= viz
    assert cosmos("validate", identity=HUMAN).ok


def test_nome_dado_a_mao_so_muda_com_o_titulo(repo, cosmos):
    n = criar(cosmos, "note", "Original")
    p = find_entity(repo, n)
    p.rename(p.with_name(f"{n}--do meu jeito.md"))
    cosmos("note", "update", n, "--body", "novo", identity=HUMAN, expect_ok=True)
    assert find_entity(repo, n).name == f"{n}--do meu jeito.md"
    cosmos("note", "update", n, "--title", "Outra", identity=HUMAN, expect_ok=True)
    assert find_entity(repo, n).name == f"{n}--outra.md"


def test_sensivel_nao_mostra_o_titulo(repo, cosmos):
    n = criar(cosmos, "note", "Exame de sangue", "--sensitive", "yes")
    i = cosmos("inbox", "add", "--text", "Exame de sangue", "--sensitive", "yes",
               identity=HUMAN, expect_ok=True).json()["id"]
    assert find_entity(repo, n).stem == n and find_entity(repo, i).stem == i
    log = git(repo, "log", "--format=%B", "--name-only").stdout.lower()
    assert "exame" not in log and "exame" not in str(events(repo)).lower()

    prj = criar(cosmos, "project", "Tratamento")
    cosmos("project", "update", prj, "--sensitive", "yes", identity=HUMAN, expect_ok=True)
    assert find_entity(repo, prj).relative_to(repo).as_posix() == f"projects/{prj}/{prj}.md"
    assert not git(repo, "status", "--porcelain").stdout
    cosmos("note", "update", n, "--sensitive", "no", identity=HUMAN, expect_ok=True)
    assert find_entity(repo, n).name == f"{n}--exame-de-sangue.md"


@pytest.fixture
def duas(repo, cosmos, cosmos_bin, tmp_path):
    """Duas máquinas com a mesma nota, ligadas por um remoto."""
    remoto, outro = tmp_path / "remoto.git", tmp_path / "outra"
    n = criar(cosmos, "note", "Dormir bem", "--body", "texto original")
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    git(repo, "remote", "add", "origin", str(remoto))
    cosmos("sync", identity=HUMAN, expect_ok=True)
    subprocess.run(["git", "clone", "-q", str(remoto), str(outro)], check=True)
    return n, (repo, cosmos), (outro, CLI(cosmos_bin, outro, "cosmos"))


# Numa linha só: o `cosmos.cmd` corta o argumento na primeira quebra.
LONGO = " ".join(f"linha {i} de um texto todo novo" for i in range(40))


@pytest.mark.parametrize("quem", [HUMAN, AGENT], ids=["pessoa", "agente"])
@pytest.mark.parametrize("titulo_b", [None, "Título da outra"], ids=["texto", "dois-titulos"])
def test_renomear_numa_maquina_e_editar_na_outra(duas, titulo_b, quem):
    n, (ra, a), (rb, b) = duas
    a("note", "update", n, "--title", "Sono", "--body", "versão de A", identity=quem, expect_ok=True)
    titulo = ("--title", titulo_b) if titulo_b else ()
    b("note", "update", n, *titulo, "--body", LONGO, identity=quem, expect_ok=True)
    for cli in (a, b, a):
        assert cli("sync", identity=quem, expect_ok=True).json()["synced"]
    pa, pb = find_entity(ra, n), find_entity(rb, n)
    assert pa.name == pb.name
    texto = pb.read_text(encoding="utf-8")
    assert "linha 39" in texto and "versão de A" in texto, "nenhum texto se perde"
    from_title = {"Sono": "sono", "Título da outra": "titulo-da-outra",
                  "Dormir bem": "dormir-bem"}[frontmatter(pb)["title"]]
    assert pb.name == f"{n}--{from_title}.md"
    if quem is HUMAN:
        for cli in (a, b):
            assert cli("validate", identity=HUMAN).ok
