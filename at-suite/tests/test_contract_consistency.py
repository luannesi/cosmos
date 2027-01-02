"""
Testes de consistência dos próprios contratos — não precisam de implementação.

Os AT verificam o sistema; estes verificam as **especificações**, e rodam hoje.
Também conferem que a CLI real tem os comandos que as especificações declaram.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from harness import GUARD_CASES, _invocacao

SPECS = Path(__file__).resolve().parents[2] / "SPECS"


ACERVO = SPECS / "acervo.md"
RUNTIME = SPECS / "runtime.md"
INTEGRACAO = SPECS / "integracao-claude-code.md"

TIPOS = {"project", "task", "decision", "source", "approval", "automation",
         "handoff", "document", "meeting", "risk", "milestone", "deliverable", "inbox", "note",
         "deadline", "dependency", "event", "tec", "person", "habit", "review"}


def _cli_block(path: Path, sec: int) -> str:
    """Os blocos da seção: o Acervo separa o uso do dia do avançado (§21.2)."""
    secao = re.search(rf"^## {sec}\..*?(?=^## )", path.read_text(encoding="utf-8"), re.S | re.M)[0]
    return "".join(re.findall(r"```text\n(.*?)```", secao, re.S))


def _declared(blk: str, tool: str) -> set[str]:
    out: set[str] = set()
    for line in blk.splitlines():
        line = line.split("#")[0].strip()
        if not line.startswith(tool):
            continue
        rest = line[len(tool):].strip()
        chunks = rest.split("|") if " | " in rest else [rest]
        for chunk in chunks:
            toks = [t for t in chunk.split() if not t.startswith(("<", "[", "--", '"'))]
            if not toks:
                continue
            out.add(toks[0])
            if len(toks) > 1:
                for sub in toks[1].split("|"):
                    out.add(f"{toks[0]} {sub}")
        toks = [t for t in rest.split() if not t.startswith(("<", "[", "--", '"'))]
        if len(toks) >= 2 and "|" in toks[1]:
            for sub in toks[1].split("|"):
                out.add(f"{toks[0]} {sub}")
        if toks and "|" in toks[0]:
            out.update(toks[0].split("|"))
    return out


def _used(tool: str) -> set[str]:
    u: set[str] = set()
    for f in Path(__file__).parent.glob("test_*_at.py"):
        s = f.read_text(encoding="utf-8")
        u |= {f"{a} {b}" for a, b in re.findall(rf'{tool}\("([a-z]+)",\s*"([a-z-]+)"', s)}
    return u


def _declarados() -> set[str]:
    """O contrato da CLI: a parte do acervo mais a do runtime."""
    return (_declared(_cli_block(ACERVO, 21), "cosmos")
            | _declared(_cli_block(RUNTIME, 38), "cosmos"))


def test_nenhum_comando_fantasma():
    """Todo comando que os AT invocam existe na CLI declarada."""
    decl = _declarados()
    generic = {"create", "update", "show", "list"}
    ghost = sorted(x for x in _used("cosmos")
                   if x not in decl and x.split()[0] not in decl
                   and not (x.split()[0] in TIPOS and x.split()[1] in generic))
    assert not ghost, f"comandos usados pelos AT e não declarados nas specs: {ghost}"


def test_cli_real_tem_os_comandos_declarados(cosmos_bin):
    """Nem comando declarado e ausente, nem comando presente e não declarado."""
    ajuda = subprocess.run([*_invocacao(str(cosmos_bin)), "--help"],
                           capture_output=True, text=True, encoding="utf-8").stdout
    do_dia, _, avancados = ajuda.partition("avançado (")
    reais = (set(re.findall(r"^    ([a-z]+)\b", do_dia, re.M))
             | set(re.findall(r"[a-z]+", avancados.partition(":\n")[2])))
    blocos = _cli_block(ACERVO, 21) + _cli_block(RUNTIME, 38)
    abertura = set(re.findall(r"^cosmos ([a-z]+)", blocos, re.M))
    assert not abertura - reais, f"declarados e ausentes: {sorted(abertura - reais)}"
    sobra = reais - _declarados() - TIPOS
    assert not sobra, f"presentes e não declarados: {sorted(sobra)}"


def test_binding_nao_declara_cli_paralela():
    """A Integração referencia a CLI das duas specs; não mantém lista própria."""
    txt = INTEGRACAO.read_text(encoding="utf-8")
    sec = txt[txt.index("## 11. CLI"):txt.index("## 12.")]
    linha = re.search(r"^`cosmos`: (.+)$", sec, re.M)
    assert linha, "§11 deve dizer de onde vem a CLI"
    for alvo in ("Acervo §21", "Runtime §38"):
        assert alvo in linha.group(1), f"§11 deve referenciar {alvo}"


def test_guard_cases_cobrem_o_minimo_da_spec():
    """`GUARD_CASES` cobre todas as classes enumeradas em Runtime §16."""
    txt = RUNTIME.read_text(encoding="utf-8")
    tabela = txt[txt.index("Casos mínimos de negação"):]
    tabela = tabela[:tabela.index("- protected paths incluem")]
    classes = {re.sub(r"[`*]", "", c).strip()
               for c in re.findall(r"^\s*\|\s*([^|]+?)\s*\|", tabela, re.M)}
    classes -= {"Caso", "---"}

    esperado = {"Família": None, "interpretador": "interpretador",
                "redirecionamento": "redirecionamento", "editor em lugar": "editor",
                "git de escrita": "git", "protected path": "protected",
                "audit/ direto": "audit", "shell aninhado": "shell-aninhado"}
    for classe in classes:
        if classe not in esperado:
            raise AssertionError(f"classe `{classe}` de §16 não mapeada na suíte — atualize GUARD_CASES")
        chave = esperado[classe]
        if chave is None:
            continue                      # cabeçalho da tabela
        assert any(c[0].startswith(chave) for c in GUARD_CASES), \
            f"§16 exige a classe `{classe}` e GUARD_CASES não a cobre"

    # A tabela é por família, não por plataforma: as duas colunas têm de estar cobertas.
    ids = {c[0] for c in GUARD_CASES}
    assert any("powershell" in i for i in ids) and any("cmd" in i for i in ids), \
        "GUARD_CASES cobre só POSIX — no Windows o guard seria contornado com powershell/cmd"


@pytest.mark.parametrize("spec,sec_at,sec_dod", [(ACERVO, 30, 32), (RUNTIME, 44, 45)])
def test_dod_nao_fixa_faixa_de_at(spec, sec_at, sec_dod):
    """A Definition of Done exige a suíte inteira, sem faixa numérica."""
    txt = spec.read_text(encoding="utf-8")
    dod = txt[txt.index(f"## {sec_dod}. Definition of Done"):]
    dod = dod.split("\n## ")[0]
    assert not re.search(r"AT-\d+\s+a\s+AT-\d+\s+passam", dod), \
        "a DoD fixa faixa numérica: acrescentar um AT a quebra em silêncio"
    assert re.search(rf"Acceptance Tests de §{sec_at}", dod), \
        f"a DoD deve exigir toda a suíte de §{sec_at}"


@pytest.mark.parametrize("spec,sec,total", [(ACERVO, 30, 38), (RUNTIME, 44, 32)])
def test_at_numerados_sem_lacuna(spec, sec, total):
    """AT sequenciais e sem duplicata — e a suíte cobre todos."""
    txt = spec.read_text(encoding="utf-8")
    nums = [int(n) for n in re.findall(r"^- \*\*AT-(\d+)", txt, re.M)]
    assert nums == list(range(1, total + 1)), f"§{sec}: numeração dos AT quebrada: {nums}"

    nome = "acervo" if spec is ACERVO else "runtime"
    arquivo = Path(__file__).parent / f"test_{nome}_at.py"
    cobertos = {int(n) for n in re.findall(rf'@pytest\.mark\.at\("{nome}", (\d+)\)',
                                           arquivo.read_text(encoding="utf-8"))}
    assert cobertos == set(nums), f"AT sem teste em {arquivo.name}: {sorted(set(nums) - cobertos)}"


def test_camada_episodica_nunca_e_fonte():
    """
    A não-canonicidade da camada episódica é afirmada nas três specs.

    A garantia de que toda escrita
    canônica é classificada e auditada só sobrevive se o store não governado
    ficar declaradamente fora do canônico — em Acervo §4.2, em Runtime §24 e no
    binding. Uma das três esquecendo disso é como a garantia se perde em silêncio.
    """
    c = ACERVO.read_text(encoding="utf-8")
    o = RUNTIME.read_text(encoding="utf-8")
    i = INTEGRACAO.read_text(encoding="utf-8")

    assert "### 4.2 Camada episódica" in c, "acervo deve definir a camada episódica em §4.2"
    assert "cosmos promote" in c, "Acervo §21 deve declarar o único caminho de promoção"
    assert re.search(r"MUST NOT.{0,400}canônic", c, re.S | re.I),         "Acervo §4.2 deve proibir conteúdo canônico na camada episódica"
    assert "episodic" in o and "nenhuma" in o,         "Runtime §24 deve declarar a camada episódica sem autoridade"
    assert "ai-memory" in i and "não é fonte" in i.replace("nao é fonte", "não é fonte"),         "o binding deve nomear o componente e declarar que ele não é fonte"


def test_degradacao_da_camada_episodica_declarada():
    """Componente novo sem linha de degradação vira dependência estrutural por omissão."""
    o = RUNTIME.read_text(encoding="utf-8")
    deg = o[o.index("## 40. Graceful Degradation"):].split("\n## ")[0]
    assert "camada episódica" in deg, "Runtime §40 deve declarar a degradação sem a camada episódica"
    c = ACERVO.read_text(encoding="utf-8")
    assert "AT-34" in c, "acervo deve ter o AT que prova que a camada é dispensável"
