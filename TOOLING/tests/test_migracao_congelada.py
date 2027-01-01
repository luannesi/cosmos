"""Uma migração publicada dá o mesmo resultado para sempre, mude o que mudar no resto do kit."""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "TOOLING"))

from tools.cosmos import areas, entidades, ids, migracao, yamlio  # noqa: E402

PARA_2 = "92784992ac6d2cd5c9a80a18c07a4125720fbf94e7efcbba1025b2d639cae050"
DE_VOLTA = "76de2f9e58491f58a2bd04d57aef6ebbc33059443210a3507b5bb165fb65ef04"


def impressao(repo: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(repo.rglob("*.md"), key=lambda p: p.relative_to(repo).as_posix()):
        if ".git" not in p.parts:
            h.update(p.relative_to(repo).as_posix().encode() + b"\0")
            h.update(p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def test_a_migracao_para_o_formato_2_nao_depende_do_kit_de_hoje(tmp_path, monkeypatch):
    repo = tmp_path / "cerebro"
    subprocess.run(["git", "clone", "-q", "-b", "main",
                    str(RAIZ / "at-suite/instancias/formato-1-v0.1.0.bundle"), str(repo)], check=True)

    def mudou(*a, **k):
        raise AssertionError("a migração usou uma função que muda com o kit")

    for modulo in (entidades, yamlio, ids, areas):
        for nome, valor in list(vars(modulo).items()):
            if callable(valor) and getattr(valor, "__module__", "") == modulo.__name__:
                monkeypatch.setattr(modulo, nome, mudou)
    monkeypatch.setattr(entidades, "ESQUEMA_ITEM", "9.0")
    m = migracao.MIGRACOES[0]
    assert m.para == 2
    m.aplicar(repo)
    assert impressao(repo) == PARA_2
    m.voltar(repo)
    assert impressao(repo) == DE_VOLTA
