"""Áreas da vida (Acervo §7.3.2, §9.2 e §17.3): várias áreas, renomear, arquivar, pessoas e hábitos."""
from __future__ import annotations

import datetime as dt
import subprocess

import pytest

from harness import AGENT, CLI, HUMAN, find_entity, frontmatter, git

pytestmark = pytest.mark.acervo
HOJE = dt.date.today()


def criar(cosmos, tipo, titulo, *args, quem=HUMAN) -> str:
    return cosmos(tipo, "create", "--title", titulo, *args, identity=quem,
                  expect_ok=True).json()["id"]


def area(repo, slug) -> dict:
    return frontmatter(repo / "areas" / slug / "state.md")


def corpo(repo, eid) -> str:
    return find_entity(repo, eid).read_text(encoding="utf-8").split("---\n", 2)[2]


@pytest.fixture
def vida(cosmos):
    for slug in ("saude", "familia", "financas"):
        cosmos("area", "create", slug, "--title", slug.title(), identity=HUMAN, expect_ok=True)
    return cosmos


@pytest.fixture
def duas(repo, vida, cosmos_bin, tmp_path):
    """Duas máquinas com o mesmo cérebro; `juntar` sincroniza até as duas se verem."""
    remoto, outro = tmp_path / "remoto.git", tmp_path / "outra"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    git(repo, "remote", "add", "origin", str(remoto))

    def b(*args, **kw):
        return CLI(cosmos_bin, outro, "cosmos")(*args, **kw)

    def partir():
        vida("sync", identity=HUMAN, expect_ok=True)
        subprocess.run(["git", "clone", "-q", str(remoto), str(outro)], check=True)

    def juntar(quem=HUMAN):
        for cli in (vida, b, vida, b):
            r = cli("sync", identity=quem, expect_ok=True).json()
            assert r["synced"] and r["pushed"], r
        assert git(repo, "rev-parse", "HEAD^{tree}").stdout == \
            git(outro, "rev-parse", "HEAD^{tree}").stdout, "as duas máquinas convergem"
        for cli in (vida, b):
            assert cli("validate", identity=HUMAN).ok
    return outro, vida, b, partir, juntar


# ------------------------------------------------------- assunto em mais de uma área

def test_assunto_em_mais_de_uma_area(repo, vida):
    t = criar(vida, "task", "Plano de saúde", "--area", "saude",
              "--other-areas", "familia, financas,saude")
    fm = frontmatter(find_entity(repo, t))
    assert fm["area"] == "saude" and fm["other_areas"] == ["familia", "financas"]
    assert all(area(repo, s)["open_tasks"] == [t] for s in ("saude", "familia", "financas"))
    assert [i["id"] for i in vida("task", "list", "--area", "familia", identity=HUMAN).json()] == [t]
    estados = vida("context", "--task", t, identity=HUMAN, expect_ok=True).json()["state"]
    assert [e["area"] for e in estados] == ["saude", "familia", "financas"]

    vida("task", "update", t, "--area", "familia", "--other-areas", "", identity=HUMAN, expect_ok=True)
    assert "other_areas" not in frontmatter(find_entity(repo, t))
    assert area(repo, "saude")["open_tasks"] == [], "a área que perdeu a tarefa é refeita"
    assert area(repo, "familia")["open_tasks"] == [t]


def test_tarefa_herda_as_areas_do_projeto(repo, vida):
    p = criar(vida, "project", "Mudar de casa", "--area", "familia", "--other-areas", "financas")
    t = criar(vida, "task", "Pedir orçamento", "--project", p)
    assert area(repo, "financas")["open_tasks"] == [t] and area(repo, "financas")["projects"] == [p]


@pytest.mark.parametrize("args", [("--area", "sáude"), ("--other-areas", "saude,inexistente"),
                                  ("--field", "area=inexistente"), ("--area", "saude,familia")])
def test_area_que_nao_existe_e_recusada(vida, args):
    r = vida("note", "create", "--title", "x", *args, identity=HUMAN)
    assert r.denied and "área" in r.stderr + r.stdout or "--other-areas" in r.stderr + r.stdout


# ------------------------------------------------------------- renomear e arquivar

@pytest.mark.parametrize("quem", [HUMAN, AGENT], ids=["pessoa", "agente"])
def test_renomear_area(repo, vida, quem):
    n = criar(vida, "note", "Dormir bem", "--area", "familia", "--other-areas", "saude")
    (repo / "areas" / "saude" / "exames.txt").write_text("lista\n", encoding="utf-8")
    antes = frontmatter(find_entity(repo, n))["updated_at"]
    vida("commit", "-m", "exames", identity=HUMAN, expect_ok=True)
    r = vida("area", "rename", "saude", "corpo", "--title", "Corpo e mente", identity=quem,
             expect_ok=True).json()
    assert r["area"] == "corpo" and r["updated_items"] == 1
    assert (repo / "areas" / "corpo" / "exames.txt").exists() and not (repo / "areas" / "saude").exists()
    fm = frontmatter(find_entity(repo, n))
    assert fm["other_areas"] == ["corpo"]
    assert fm["updated_at"] == antes, "renomear a área não faz o item parecer recente"
    assert area(repo, "corpo")["title"] == "Corpo e mente"
    # O nome antigo segue valendo, e não pode virar outra área.
    t = criar(vida, "task", "Marcar exame", "--area", "saude", quem=quem)
    assert frontmatter(find_entity(repo, t))["area"] == "corpo"
    assert vida("area", "show", "saude", identity=HUMAN).json()["area"] == "corpo"
    assert vida("area", "create", "saude", identity=HUMAN).denied
    assert vida("area", "rename", "familia", "corpo", identity=HUMAN).denied
    # E dá para voltar atrás.
    vida("area", "rename", "corpo", "saude", identity=quem, expect_ok=True)
    assert area(repo, "saude")["previous_slugs"] == ["corpo"]
    assert vida("validate", identity=HUMAN).ok and not git(repo, "status", "--porcelain").stdout


def test_arquivar_area(repo, vida):
    so = criar(vida, "task", "Só saúde", "--area", "saude")
    duas_areas = criar(vida, "task", "Saúde e família", "--area", "saude", "--other-areas", "familia")
    r = vida("area", "archive", "saude", identity=HUMAN, expect_ok=True).json()
    assert r["status"] == "archived" and set(r["open_tasks"]) == {so, duas_areas}

    def tarefas(*args):
        return {i["id"] for i in vida("task", "list", *args, identity=HUMAN, expect_ok=True).json()}
    assert tarefas() == {duas_areas}, "quem ainda tem área em uso continua à vista"
    assert tarefas("--all") == tarefas("--area", "saude") == {so, duas_areas}
    ctx = vida("context", identity=HUMAN, expect_ok=True).json()
    no_contexto = {e["id"] for e in ctx["entities"]}
    assert duas_areas in no_contexto and so not in no_contexto
    assert "saude" not in {a["area"] for a in vida("area", "list", identity=HUMAN).json()}
    assert vida("task", "create", "--title", "x", "--area", "saude", identity=HUMAN).denied
    # O que já estava lá continua editável, e nada foi apagado.
    vida("task", "update", so, "--field", "status=review", "--area", "saude", identity=HUMAN, expect_ok=True)
    vida("area", "unarchive", "saude", identity=HUMAN, expect_ok=True)
    assert tarefas() == {so, duas_areas}
    assert vida("validate", identity=HUMAN).ok


# --------------------------------------------------------------- pessoas e hábitos

def test_pessoa(repo, vida):
    p = criar(vida, "person", "Ana Exemplo", "--relationship", "irmã", "--birthday", "03-14",
              "--area", "familia")
    assert find_entity(repo, p).relative_to(repo).as_posix() == f"people/{p}--ana-exemplo.md"
    ontem = (HOJE - dt.timedelta(days=1)).isoformat()
    vida("person", "log", p, "--text", "Mudou de emprego", identity=HUMAN, expect_ok=True)
    vida("person", "log", p, "--date", ontem, "--text", "Almoço", identity=AGENT, expect_ok=True)
    assert corpo(repo, p).split("\n") == ["## Registros", "", f"- {HOJE}: Mudou de emprego",
                                          f"- {ontem}: Almoço", ""]
    [linha] = vida("person", "list", identity=HUMAN).json()
    assert linha["last_contact"] == HOJE.isoformat() and linha["relationship"] == "irmã"
    n = criar(vida, "note", "Presente", "--body", f"Livro para [[{p}]]")
    assert n and vida("validate", identity=HUMAN).ok
    assert vida("person", "update", p, "--birthday", "31/02", identity=HUMAN).denied
    assert "Ana" not in git(repo, "log", "--format=%B").stdout
    assert vida("person", "log", n, "--text", "x", identity=HUMAN).denied


def test_habito(repo, vida):
    h = criar(vida, "habit", "Caminhar", "--times-per-week", "3", "--area", "saude",
              "--body", "Meia hora, de manhã.")
    assert area(repo, "saude")["habits"] == [h]
    r = vida("habit", "log", h, identity=HUMAN, expect_ok=True).json()
    assert r["added"] and r["this_week"] == 1 and r["times_per_week"] == 3
    assert not vida("habit", "log", h, identity=HUMAN, expect_ok=True).json()["added"]
    velho = (HOJE - dt.timedelta(days=40)).isoformat()
    r = vida("habit", "log", h, "--date", velho, "--text", "na praia", identity=HUMAN, expect_ok=True).json()
    assert r["last_30_days"] == 1 and r["last"] == HOJE.isoformat()
    assert corpo(repo, h).startswith("Meia hora, de manhã.\n\n## Registros\n")
    for data in ((HOJE + dt.timedelta(days=3)).isoformat(), "ontem"):
        assert vida("habit", "log", h, "--date", data, identity=HUMAN).denied


# ----------------------------------------------------------------- duas máquinas

def test_registros_dos_dois_lados_se_juntam(repo, duas):
    outro, a, b, partir, juntar = duas
    p, h = criar(a, "person", "Ana Exemplo"), criar(a, "habit", "Caminhar")
    d1, d2 = ((HOJE - dt.timedelta(days=n)).isoformat() for n in (1, 2))
    a("habit", "log", h, "--date", d2, identity=HUMAN, expect_ok=True)
    partir()
    a("habit", "log", h, identity=HUMAN, expect_ok=True)
    b("habit", "log", h, "--date", d1, identity=HUMAN, expect_ok=True)
    a("person", "log", p, "--text", "Almoço", identity=HUMAN, expect_ok=True)
    b("person", "log", p, "--text", "Ligou", identity=HUMAN, expect_ok=True)
    b("person", "update", p, "--relationship", "prima", identity=HUMAN, expect_ok=True)
    juntar()
    assert corpo(repo, h).strip().split("\n")[2:] == [f"- {HOJE}: feito", f"- {d1}: feito", f"- {d2}: feito"]
    assert "Almoço" in corpo(repo, p) and "Ligou" in corpo(repo, p) and "conflito" not in corpo(repo, p)
    fm = frontmatter(find_entity(repo, p))
    assert fm["relationship"] == "prima" and fm["conflicts"] == []


@pytest.mark.parametrize("quem", [HUMAN, AGENT], ids=["pessoa", "agente"])
@pytest.mark.parametrize("renomeia_a", [True, False], ids=["a-renomeia", "b-renomeia"])
def test_renomear_numa_maquina_e_usar_na_outra(repo, duas, renomeia_a, quem):
    outro, a, b, partir, juntar = duas
    partir()
    um, dois = (a, b) if renomeia_a else (b, a)
    um("area", "rename", "saude", "corpo", identity=quem, expect_ok=True)
    t1 = criar(um, "task", "No nome novo", "--area", "corpo", quem=quem)
    t2 = criar(dois, "task", "No nome antigo", "--area", "saude", quem=quem)
    juntar(quem)
    assert not (repo / "areas" / "saude").exists()
    assert area(repo, "corpo")["open_tasks"] == sorted([t1, t2])
    assert frontmatter(find_entity(repo, t2))["area"] == "corpo"
    assert not area(repo, "corpo").get("conflicts")


def test_dois_nomes_novos_para_a_mesma_area(repo, duas):
    outro, a, b, partir, juntar = duas
    partir()
    a("area", "rename", "saude", "corpo", identity=HUMAN, expect_ok=True)
    b("area", "rename", "saude", "bem-estar", identity=HUMAN, expect_ok=True)
    juntar()
    assert sorted(p.name for p in (repo / "areas").iterdir() if p.is_dir()) == ["corpo", "familia", "financas"]
    assert set(area(repo, "corpo")["previous_slugs"]) == {"saude", "bem-estar"}


def test_textos_da_area_escritos_nos_dois_lados(repo, duas):
    outro, a, b, partir, juntar = duas
    partir()
    for cli, raiz, campos in ((a, repo, ("Texto de A", "passo de A")), (b, outro, ("Texto de B", "passo de B"))):
        p = raiz / "areas" / "saude" / "state.md"
        s = p.read_text(encoding="utf-8")
        s = s.replace("narrative: ''", f"narrative: {campos[0]}").replace("next_steps: []", f"next_steps:\n- {campos[1]}")
        p.write_text(s, encoding="utf-8", newline="\n")
        cli("commit", "-m", "area", identity=HUMAN, expect_ok=True)
    juntar()
    fm = area(repo, "saude")
    assert "Texto de A" in fm["narrative"] and "Texto de B" in fm["narrative"]
    assert set(fm["next_steps"]) == {"passo de A", "passo de B"}
