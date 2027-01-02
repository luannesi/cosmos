"""Tarefas que se repetem (Acervo §8.3.1) e revisão da semana (§7.3.3)."""
from __future__ import annotations

import datetime as dt

import pytest

from harness import AGENT, HUMAN, find_entity, frontmatter, git

pytestmark = pytest.mark.acervo
HOJE = dt.date.today()


def dia(n: int) -> str:
    return (HOJE + dt.timedelta(days=n)).isoformat()


def criar(cosmos, tipo, titulo, *args, quem=HUMAN, **mais) -> str:
    return cosmos(tipo, "create", "--title", titulo, *args, identity=quem, expect_ok=True, **mais).json()["id"]


def concluir(cosmos, eid, quem=HUMAN) -> dict:
    return cosmos("task", "done", eid, identity=quem, expect_ok=True).json()


# --------------------------------------------------------------------- repetição

@pytest.mark.parametrize("quem", [HUMAN, AGENT], ids=["pessoa", "agente"])
def test_concluir_cria_a_proxima(repo, cosmos, quem):
    cosmos("area", "create", "casa", identity=HUMAN, expect_ok=True)
    t = criar(cosmos, "task", "Pagar o condomínio", "--due-date", dia(0), "--repeat", "weekly",
              "--area", "casa", "--priority", "high", "--body", "-", entrada="- [x] boleto\n- [ ] comprovante")
    r = concluir(cosmos, t, quem)
    nova = frontmatter(find_entity(repo, r["next"]))
    assert r["next_due_date"] == nova["due_date"] == dia(7)
    assert (nova["status"], nova["title"], nova["area"], nova["priority"], nova["repeat"]) == \
        ("todo", "Pagar o condomínio", "casa", "high", "weekly")
    assert "- [ ] boleto" in find_entity(repo, r["next"]).read_text(encoding="utf-8")
    assert [i["id"] for i in cosmos("task", "list", identity=HUMAN).json()] == [r["next"]]
    assert r["next"] in frontmatter(repo / "areas/casa/state.md")["open_tasks"]
    assert cosmos("validate", identity=HUMAN).ok and not git(repo, "status", "--porcelain").stdout


def test_quem_atrasou_nao_recebe_uma_tarefa_ja_vencida(cosmos):
    t = criar(cosmos, "task", "Regar", "--due-date", dia(-20), "--repeat", "weekly")
    assert concluir(cosmos, t)["next_due_date"] == dia(1)


def test_adiar_uma_vez_nao_muda_o_dia_da_serie(cosmos):
    t = criar(cosmos, "task", "Levar o lixo", "--due-date", dia(-1), "--repeat", "weekly")
    cosmos("task", "update", t, "--due-date", dia(2), identity=HUMAN, expect_ok=True)
    assert concluir(cosmos, t)["next_due_date"] == dia(6)


def test_reabrir_e_concluir_de_novo_nao_duplica(cosmos):
    t = criar(cosmos, "task", "Backup", "--due-date", dia(0), "--repeat", "monthly")
    primeira = concluir(cosmos, t)["next"]
    cosmos("task", "update", t, "--field", "status=todo", identity=HUMAN, expect_ok=True)
    assert concluir(cosmos, t)["next"] == primeira
    assert len(cosmos("task", "list", "--all", identity=HUMAN).json()) == 2


def test_concluir_pelo_update_tambem_repete_e_cancelar_encerra(cosmos):
    a, b = (criar(cosmos, "task", x, "--due-date", dia(0), "--repeat", "daily") for x in "ab")
    for eid, situacao in ((a, "done"), (b, "cancelled")):
        cosmos("task", "update", eid, "--field", f"status={situacao}", identity=HUMAN, expect_ok=True)
    assert [(i["title"], i["due_date"], i["repeat"]) for i in cosmos("task", "list", identity=HUMAN).json()] == \
        [("a", dia(1), "daily")]


def test_desfazer_a_conclusao_leva_a_proxima_junto(repo, cosmos):
    t = criar(cosmos, "task", "Aluguel", "--due-date", dia(0), "--repeat", "monthly")
    nova = concluir(cosmos, t)["next"]
    cosmos("undo", git(repo, "rev-parse", "HEAD").stdout.strip(), identity=HUMAN, expect_ok=True)
    assert [i["id"] for i in cosmos("task", "list", "--all", identity=HUMAN).json()] == [t]
    assert find_entity(repo, t) and not list(repo.rglob(f"{nova}*"))


def test_repetir_exige_prazo_e_periodo_que_existe(cosmos):
    r = cosmos("task", "create", "--title", "x", "--repeat", "weekly", identity=HUMAN)
    assert r.denied and r.mentions("prazo")
    r = cosmos("task", "create", "--title", "x", "--due-date", dia(0), "--repeat", "às vezes", identity=HUMAN)
    assert r.denied and r.mentions("monthly")


def test_parar_de_repetir(cosmos):
    t = criar(cosmos, "task", "x", "--due-date", dia(0), "--repeat", "weekly")
    cosmos("task", "update", t, "--repeat", "", identity=HUMAN, expect_ok=True)
    assert "next" not in concluir(cosmos, t)


# ----------------------------------------------------------------------- revisão

def test_preparar_a_revisao_mostra_o_que_andou_e_o_que_parou(repo, cosmos):
    feita, atrasada, proxima = (criar(cosmos, "task", t, "--due-date", p) for t, p in
                                (("Feita", dia(0)), ("Atrasada", dia(-3)), ("Próxima", dia(3))))
    concluir(cosmos, feita)
    cosmos("inbox", "add", "--text", "ideia", identity=HUMAN, expect_ok=True)
    criar(cosmos, "decision", "Trocar de banco")
    hab = criar(cosmos, "habit", "Caminhar", "--times-per-week", "3")
    cosmos("habit", "log", hab, identity=HUMAN, expect_ok=True)
    antes = git(repo, "rev-parse", "HEAD").stdout
    r = cosmos("review", "prepare", identity=AGENT, expect_ok=True).json()
    assert (r["period_start"], r["period_end"]) == (dia(-6), dia(0))
    assert [i["id"] for i in r["done"]] == [feita]
    assert [i["id"] for i in r["overdue"]] == [atrasada]
    assert [i["id"] for i in r["next_days"]] == [proxima]
    assert r["inbox"]["waiting"] == 1 and [i["title"] for i in r["created"]["decision"]] == ["Trocar de banco"]
    assert [(h["title"], h["done"], h["goal"]) for h in r["habits"]] == [("Caminhar", 1, 3)]
    assert r["last_review"] is None
    assert git(repo, "rev-parse", "HEAD").stdout == antes, "preparar só lê"


def test_projeto_sem_movimento_aparece_como_parado(repo, cosmos):
    p, q = criar(cosmos, "project", "Parado"), criar(cosmos, "project", "Vivo")
    for eid in (p, q):
        path = find_entity(repo, eid)
        texto = path.read_text(encoding="utf-8")
        fm = frontmatter(path)
        for campo in ("created_at", "updated_at"):
            texto = texto.replace(str(fm[campo]), f"{dia(-30)}T12:00:00.000000Z")
        path.write_text(texto, encoding="utf-8")
    criar(cosmos, "task", "Passo", "--project", q)
    r = cosmos("review", "prepare", identity=HUMAN, expect_ok=True).json()
    assert [(i["id"], i["days"]) for i in r["stalled"]] == [(p, 30)]


def test_gravar_a_revisao_com_os_focos(repo, cosmos):
    a, b = criar(cosmos, "task", "Foco A"), criar(cosmos, "project", "Foco B")
    rev = criar(cosmos, "review", "Semana", "--focus", a, "--focus", b, "--body", "Andou bem.", quem=AGENT)
    fm = frontmatter(find_entity(repo, rev))
    assert find_entity(repo, rev).parent.name == "reviews"
    assert (fm["focus"], fm["period_start"], fm["period_end"]) == ([a, b], dia(-6), dia(0))
    agenda = cosmos("context", identity=HUMAN, expect_ok=True).json()["agenda"]
    assert [i["id"] for i in agenda["focus"]] == [a, b]
    concluir(cosmos, a)
    agenda = cosmos("context", identity=HUMAN, expect_ok=True).json()["agenda"]
    assert [i["id"] for i in agenda["focus"]] == [b], "o que terminou sai do foco"
    ultima = cosmos("review", "prepare", identity=HUMAN, expect_ok=True).json()["last_review"]
    assert ultima["id"] == rev and [(f["id"], f["status"]) for f in ultima["focus"]] == [(a, "done"), (b, "active")]
    assert cosmos("validate", identity=HUMAN).ok


def test_foco_precisa_existir_e_sao_no_maximo_tres(cosmos):
    r = cosmos("review", "create", "--title", "x", "--focus", "TSK-20260101-AAAAAA", identity=HUMAN)
    assert r.denied and r.mentions("não existe")
    quatro = [a for n in range(4) for a in ("--focus", criar(cosmos, "task", str(n)))]
    r = cosmos("review", "create", "--title", "x", *quatro, identity=HUMAN)
    assert r.denied and r.mentions("três")


def test_titulo_da_revisao_sai_do_periodo(repo, cosmos):
    rev = cosmos("review", "create", identity=HUMAN, expect_ok=True).json()["id"]
    titulo = frontmatter(find_entity(repo, rev))["title"]
    assert titulo == f"Semana de {HOJE - dt.timedelta(days=6):%d/%m} a {HOJE:%d/%m}"
