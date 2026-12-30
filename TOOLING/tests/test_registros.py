"""Registros datados e união campo a campo, sem cérebro nem Git."""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.cosmos import mescla, registros  # noqa: E402

CORPO = "Texto.\n\n## Registros\n\n- 2026-03-02: caminhada\n  na praia\n- 2026-02-28: feito\n\n## Depois\n\n- 2026-01-01: não é registro"


def test_o_resto_do_corpo_nao_muda():
    assert registros.montar(*registros.partir(CORPO)) == CORPO
    novo = registros.acrescentar(CORPO, "2026-03-01", "duas\n\nlinhas")
    assert novo == CORPO.replace("- 2026-02-28", "- 2026-03-01: duas\n  linhas\n- 2026-02-28")
    assert registros.dias(novo) == ["2026-03-02", "2026-03-01", "2026-02-28"]


def test_semana_comeca_na_segunda():
    fm = {"type": "habit", "times_per_week": 3}
    corpo = "## Registros\n\n- 2026-03-08: feito\n- 2026-03-02: feito\n- 2026-03-01: feito"
    r = registros.resumo(fm, corpo, dt.date(2026, 3, 8))
    assert (r["this_week"], r["last_30_days"], r["last"]) == (2, 3, "2026-03-08")


def test_uniao_respeita_quem_apagou_e_guarda_quem_perdeu():
    os_dois = lambda a, b: f"{a}|{b}"  # noqa: E731
    base = "## Registros\n\n- 2026-03-02: a\n- 2026-03-01: b"
    nosso = "## Registros\n\n- 2026-03-02: a"
    deles = "Novo.\n\n## Registros\n\n- 2026-03-03: c\n- 2026-03-02: a\n- 2026-03-01: b"
    assert mescla.corpo_com_registros(base, nosso, deles, os_dois) == \
        "Novo.\n\n## Registros\n\n- 2026-03-03: c\n- 2026-03-02: a"
    fm, perdidos = mescla.campos(
        {"title": "x", "l": [1, 2], "some": 1, "updated_at": "1"},
        {"title": "A", "l": [1, 2, 3], "updated_at": "3"},
        {"title": "B", "l": [2, 4], "some": 1, "novo": 5, "updated_at": "2"})
    assert fm == {"title": "A", "l": [2, 3, 4], "updated_at": "3", "novo": 5}
    assert perdidos == {"title": "B"}
