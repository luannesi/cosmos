"""Valor inválido é recusado ao gravar, e campo escrito errado também (Acervo §7.8)."""
from __future__ import annotations

import pytest

from harness import HUMAN, find_entity, frontmatter

pytestmark = pytest.mark.acervo


def cria(cosmos, tipo="task", *args) -> str:
    return cosmos(tipo, "create", "--title", "Item", *args, identity=HUMAN, expect_ok=True).json()["id"]


@pytest.mark.parametrize("tipo,args,dica", [
    ("task", ("--priority", "urgente"), "critical"), ("task", ("--field", "priority=alta"), "critical"),
    ("task", ("--field", "due=2026-03-02"), "due_date"), ("task", ("--field", "prazo=2026-03-02"), "due_date"),
    ("task", ("--field", "prioridade=high"), "priority"), ("task", ("--field", "due_dat=2026-03-02"), "due_date"),
    ("task", ("--field", "start_date=segunda"), "AAAA-MM-DD"), ("task", ("--valid-from", "ontem"), "AAAA-MM-DD"),
    ("task", ("--execution", "nuvem"), "cloud"), ("task", ("--field", "blocked_reason=sei la"), "manual"),
    ("task", ("--field", "sem sinal de igual"), "campo=valor"), ("project", ("--field", "health=azul"), "green"),
    ("project", ("--field", "target_date=31/12/2026"), "AAAA-MM-DD"), ("risk", ("--field", "impact=enorme"), "critical"),
    ("meeting", ("--field", "date=amanhã"), "AAAA-MM-DD"), ("habit", ("--field", "times_per_week=9"), "1 a 7"),
])
def test_recusa_e_diz_o_que_vale(repo, cosmos, tipo, args, dica):
    r = cosmos(tipo, "create", "--title", "Item", *args, identity=HUMAN)
    assert not r.ok and dica in r.stderr
    eid = cria(cosmos, tipo)
    antes = find_entity(repo, eid).read_text(encoding="utf-8")
    r = cosmos(tipo, "update", eid, *args, identity=HUMAN)
    assert not r.ok and dica in r.stderr
    assert find_entity(repo, eid).read_text(encoding="utf-8") == antes


def test_valores_validos_passam(repo, cosmos):
    eid = cria(cosmos, "task", "--priority", "medium", "--field", "start_date=2026-03-02", "--due-date", "2026-03-02T10:00:00Z")
    fm = frontmatter(find_entity(repo, eid))
    assert fm["priority"] == "normal", "`medium` é o nome antigo de `normal`"
    cosmos("task", "update", eid, "--field", "start_date=", "--due-date", "", identity=HUMAN, expect_ok=True)
    assert frontmatter(find_entity(repo, eid))["due_date"] == ""


def test_campo_so_da_pessoa_e_gravado_com_aviso_uma_vez(repo, cosmos):
    eid = cria(cosmos, "note")
    r = cosmos("note", "update", eid, "--field", "isbn=123", identity=HUMAN, expect_ok=True)
    assert "isbn" in r.stderr and frontmatter(find_entity(repo, eid))["isbn"] == "123"
    assert cosmos("note", "update", eid, "--field", "isbn=456", identity=HUMAN, expect_ok=True).stderr == ""
    assert cosmos("validate", identity=HUMAN, expect_ok=True).json() == []


def test_arquivo_editado_a_mao_vira_aviso_do_validador(repo, cosmos):
    eid = cria(cosmos)
    p = find_entity(repo, eid)
    p.write_text(p.read_text(encoding="utf-8").replace("priority: normal", "priority: alta\nprazo: amanhã"),
                 encoding="utf-8", newline="\n")
    r = cosmos("validate", identity=HUMAN, expect_ok=True)
    assert "priority" in r.stdout and "due_date" in r.stdout
