"""
Testes da nota evergreen (NTE), Acervo §7.3.1.

Cobrem: criação atômica, autoridade como maturidade, links no corpo como
arestas do grafo (com backlinks), regras do validador e o fluxo
inbox -> wiki por `cosmos promote`.
"""
from __future__ import annotations

import pytest

from harness import HUMAN, find_entity, frontmatter

pytestmark = pytest.mark.acervo


def _criar(cosmos, titulo, corpo="", *extra):
    args = ["note", "create", "--title", titulo]
    if corpo:
        args += ["--body", corpo]
    return cosmos(*args, *extra, identity=HUMAN, expect_ok=True).json()["id"]


def test_nte_nasce_semente_em_wiki(repo, cosmos):
    """§7.3.1: a nota é atômica (um arquivo), vive em wiki/ e nasce `draft`."""
    nid = _criar(cosmos, "Notas atômicas se ligam melhor", "Uma ideia por nota.")
    path = find_entity(repo, nid)
    assert nid.startswith("NTE-")
    assert path.parent.name == "wiki" and path.name.startswith(f"{nid}--")
    fm = frontmatter(path)
    assert fm["type"] == "note" and fm["authority"] == "draft"
    assert fm["title"] == "Notas atômicas se ligam melhor", "o título é a afirmação"
    assert "Uma ideia por nota." in path.read_text(encoding="utf-8"), "o corpo é gravado"


def test_nte_wikilink_vira_aresta_e_backlink(repo, cosmos):
    """§7.3.1: `[[ID]]` no corpo gera aresta `links_to`; vizinhos devolve os backlinks."""
    a = _criar(cosmos, "Ideia A")
    b = _criar(cosmos, "Ideia B", f"Depende de [[{a}]].")
    assert cosmos("validate", identity=HUMAN).ok
    cosmos("graph", "build", identity=HUMAN, expect_ok=True)
    de_b = cosmos("graph", "neighbors", b, identity=HUMAN, expect_ok=True).stdout
    de_a = cosmos("graph", "neighbors", a, identity=HUMAN, expect_ok=True).stdout
    assert a in de_b, "B aponta para A"
    assert b in de_a, "backlink: A enxerga quem aponta para ela"


def test_nte_link_quebrado_e_violacao(repo, cosmos):
    """§7.3.1: link para ID inexistente é violação `reference`."""
    _criar(cosmos, "Aponta para o vazio", "Ver [[NTE-20260101-ZZZ999]].")
    res = cosmos("validate", identity=HUMAN)
    assert not res.ok, "link para nota inexistente deve reprovar a validação"
    assert "NTE-20260101-ZZZ999" in (res.stdout + res.stderr)


def test_nte_canonical_exige_corpo_e_link(repo, cosmos):
    """§7.3.1: evergreen (`canonical`) isolada ou vazia reprova; com link passa."""
    a = _criar(cosmos, "Base", "Conteúdo.")
    isolada = _criar(cosmos, "Isolada", "Sem links.", "--authority", "canonical")
    res = cosmos("validate", identity=HUMAN)
    assert not res.ok and isolada in (res.stdout + res.stderr)

    cosmos("note", "update", isolada, "--body", f"Agora ligada a [[{a}]].",
          identity=HUMAN, expect_ok=True)
    assert cosmos("validate", identity=HUMAN).ok, "com link, a nota canonical é válida"


def test_nte_update_body_nao_vaza_para_frontmatter(repo, cosmos):
    """`--body` em update troca o corpo e não deixa `_corpo` no frontmatter."""
    nid = _criar(cosmos, "Refinável", "versão 1")
    cosmos("note", "update", nid, "--body", "versão 2", identity=HUMAN, expect_ok=True)
    path = find_entity(repo, nid)
    assert "_corpo" not in frontmatter(path)
    texto = path.read_text(encoding="utf-8")
    assert "versão 2" in texto and "versão 1" not in texto


def test_nte_do_inbox_usa_item_como_source_ref(repo, cosmos):
    """§7.3.1 + Integração §5.1.1: o item do inbox é `source_ref`, nunca origem."""
    ref = cosmos("inbox", "add", "--text", "Insight solto sobre revisão semanal",
                identity=HUMAN, expect_ok=True).json()["id"]
    nid = _criar(cosmos, "Revisão semanal consolida o aprendizado",
                 "Insight autorizado pelo usuário.", "--source-refs", ref)
    fm = frontmatter(find_entity(repo, nid))
    assert fm["type"] == "note" and fm["authority"] == "draft"
    assert fm["provenance"]["source_refs"] == [ref]
    assert fm["provenance"]["origin"] == "human", "a origem é quem autorizou, não o inbox"
    assert cosmos("validate", identity=HUMAN).ok


def test_init_cria_para_inbox_wiki_com_leia(repo):
    """O `init` entrega PARA + inbox + wiki, com um LEIA.md em cada pasta e regras de nota no AGENTS.md."""
    for pasta in ("inbox", "sources", "wiki", "areas", "resources", "projects", "archive"):
        assert (repo / pasta).is_dir(), f"{pasta}/ ausente"
        assert (repo / pasta / "LEIA.md").is_file(), f"{pasta}/LEIA.md ausente"
    agents = (repo / "AGENTS.md").read_text(encoding="utf-8")
    assert "Notas evergreen" in agents and "cosmos search" in agents
    vendorizados = {p.name for p in (repo / "bin").iterdir()}
    assert "cosmos" in vendorizados and "cosmos" in vendorizados
    assert all(n.startswith(("cosmos", "episodic-ref")) for n in vendorizados), \
        "utilitários do kit não entram no repositório do cérebro"


def test_init_vendoriza_comandos_do_cerebro(repo):
    """Os slash commands do kit chegam ao `.claude/commands/` do cérebro."""
    cmds = {p.name for p in (repo / ".claude" / "commands").glob("*.md")}
    esperados = {"dia.md", "fim.md", "quem.md", "tarefas.md", "decidi.md", "reuniao.md",
                 "captura.md", "nota.md", "triagem.md"}
    assert esperados <= cmds, f"faltam: {sorted(esperados - cmds)}"


def test_init_vendoriza_skills_e_permissoes(repo):
    """Skills do kit chegam ao `.claude/skills/`; `bin/cosmos` entra na allowlist; há pasta de propostas."""
    for nome in ("criar-skill", "guardar-material", "ver-mapa"):
        assert (repo / ".claude" / "skills" / nome / "SKILL.md").is_file(), nome
    assert (repo / "resources" / "skills-propostas" / "LEIA.md").is_file()
    import json
    allow = json.loads((repo / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]["allow"]
    assert "Bash(bin/cosmos:*)" in allow and "Bash(./bin/cosmos:*)" in allow


def test_cosmos_map_gera_mapa_e_estatisticas(repo, cosmos):
    """`cosmos map` grava o HTML em reports/, conta ligações e recusa destinos fora do cérebro ou protegidos."""
    a = _criar(cosmos, "Ideia base", "Texto.")
    b = _criar(cosmos, "Ideia ligada", f"Depende de [[{a}]].")
    cosmos("inbox", "add", "--text", "solto", identity=HUMAN, expect_ok=True)
    out = cosmos("map", identity=HUMAN, expect_ok=True).json()
    assert out["entidades"] >= 3 and out["ligacoes"] >= 1
    assert out["notas_semente"] == 2 and out["inbox_pendente"] == 1
    assert out["sem_ligacao"] == 1, "só o item do inbox está solto"
    html = (repo / "reports" / "mapa-do-cerebro.html").read_text(encoding="utf-8")
    assert "Ideia ligada" in html and b in html and a in html
    assert cosmos("map", "-o", "../fora.html", identity=HUMAN).ok is False, "fora do cérebro"
    assert cosmos("map", "-o", ".claude/mapa.html", identity=HUMAN).ok is False, "protected path"


def _guard(repo, tool, **entrada):
    """Roda o hook `guard.py` vendorizado, com stdout em cp1252 (como no Windows)."""
    import json, os, subprocess, sys
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "COSMOS_ACTOR": "cloud:claude-code"}
    env.pop("PYTHONUTF8", None)
    p = subprocess.run([sys.executable, str(repo / ".claude" / "hooks" / "guard.py")],
                       input=json.dumps({"cwd": str(repo), "tool_name": tool, "tool_input": entrada}),
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=repo, env=env, timeout=60)
    return p.returncode, p.stdout, p.stderr


def test_guard_hook_nega_com_codigo_2_mesmo_com_stdout_cp1252(repo):
    """Regressão: no Windows o print do motivo (com `§`) derrubava o hook com código 1, que NÃO bloqueia."""
    import json
    rc, out, err = _guard(repo, "Bash", command="python bin/cosmos note list")
    assert rc == 2, f"negação precisa sair com 2 (saiu {rc}): {err[-300:]}"
    assert json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"
    rc, out, _ = _guard(repo, "Write", file_path=str(repo / ".claude" / "skills" / "x" / "SKILL.md"))
    assert rc == 2 and "deny" in out, ".claude/ é protegido para o agente"


def test_guard_hook_permite_bin_cosmos_e_propostas_de_skill(repo):
    import json
    rc, out, _ = _guard(repo, "Bash", command="bin/cosmos note list")
    assert rc == 0 and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "allow"
    rc, out, _ = _guard(repo, "Write",
                        file_path=str(repo / "resources" / "skills-propostas" / "x" / "SKILL.md"))
    assert rc == 0 and "allow" in out
