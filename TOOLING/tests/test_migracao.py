"""A cadeia de migrações e a conferência, com formatos futuros de mentira."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "TOOLING"))

from tools.cosmos import entidades, layout, migracao, yamlio  # noqa: E402

IDENT = SimpleNamespace(ator="human:owner", surface="teste", eh_humano=True)
INSTANCIAS = RAIZ / "at-suite" / "instancias"


@pytest.fixture
def cerebro(tmp_path, monkeypatch):
    for papel in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{papel}_NAME", "owner")
        monkeypatch.setenv(f"GIT_{papel}_EMAIL", "owner@example.invalid")
    destino = tmp_path / "c"
    destino.mkdir()
    cosmos = [sys.executable, str(RAIZ / "TOOLING" / "bin" / "cosmos")]
    for args in (["init", "--privacy-class", "pessoal"],
                 ["area", "create", "saude"],
                 ["note", "create", "--title", "Dormir bem", "--body", "sete horas",
                  "--area", "saude"]):
        subprocess.run([*cosmos, *args], cwd=destino, check=True, capture_output=True)
    (destino / "resources" / "lista.txt").write_text("lista minha\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=destino, check=True)
    subprocess.run(["git", "commit", "-qm", "lista"], cwd=destino, check=True)
    return destino


def _futuro(monkeypatch, *migracoes):
    monkeypatch.setattr(migracao, "MIGRACOES", [*migracao.MIGRACOES, *migracoes])
    monkeypatch.setattr(layout, "FORMATO", migracoes[-1].para)


def _renomeia_area(repo):
    for p in entidades.todas(repo):
        fm, _ = yamlio.ler(p)
        if "area" in fm:
            fm["area_id"] = fm.pop("area")
            yamlio.regravar_frontmatter(p, fm)


def test_formato_e_migracoes_andam_juntos():
    assert [m.para for m in migracao.MIGRACOES] == list(range(2, layout.FORMATO + 1))


def test_ha_um_cerebro_de_exemplo_de_cada_formato_anterior():
    nomes = [p.name for p in INSTANCIAS.glob("*.bundle")]
    for n in range(1, layout.FORMATO):
        assert any(x.startswith(f"formato-{n}-") for x in nomes), f"falta o formato {n}"


def test_passa_por_todos_os_formatos_em_ordem(cerebro, monkeypatch):
    ordem = []
    _futuro(monkeypatch,
            migracao.Migracao(3, "renomeia área", lambda r: (ordem.append(3), _renomeia_area(r)),
                              campos=frozenset({"area"})),
            migracao.Migracao(4, "nada", lambda r: ordem.append(4)))
    r = migracao.atualizar(cerebro, IDENT, aplicar=True)
    assert r["applied"] and ordem == [3, 4] and migracao.formato(cerebro) == 4
    assert any(yamlio.ler(p)[0].get("area_id") == "saude" for p in entidades.todas(cerebro))


def _renomeia_e_apaga(repo):
    p = next((repo / "wiki").glob("NTE-*.md"))
    yamlio.escrever(p, yamlio.ler(p)[0], "")
    p.rename(p.with_name(p.name.replace("dormir", "acordar")))


def _apaga_texto(repo):
    p = next((repo / "wiki").glob("NTE-*.md"))
    yamlio.escrever(p, yamlio.ler(p)[0], "")


@pytest.mark.parametrize("ruim", [
    _apaga_texto,
    _renomeia_area,
    lambda r: next((r / "wiki").glob("NTE-*.md")).unlink(),
    lambda r: (r / "resources" / "lista.txt").unlink(),
    lambda r: (r / "audit" / "events.jsonl").write_text("", encoding="utf-8"),
    _renomeia_e_apaga,
], ids=["texto", "campo", "entidade", "arquivo", "ledger", "texto-renomeado"])
@pytest.mark.parametrize("renomeia", [False, True])
def test_migracao_que_perde_conteudo_nao_e_aplicada(cerebro, monkeypatch, ruim, renomeia):
    _futuro(monkeypatch, migracao.Migracao(3, "com defeito", ruim, renomeia=renomeia))
    antes = subprocess.run(["git", "rev-parse", "HEAD"], cwd=cerebro,
                           capture_output=True).stdout
    r = migracao.atualizar(cerebro, IDENT, aplicar=True)
    assert r["problems"] and not r["applied"]
    assert subprocess.run(["git", "rev-parse", "HEAD"], cwd=cerebro,
                          capture_output=True).stdout == antes
