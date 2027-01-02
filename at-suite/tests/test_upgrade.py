"""
`cosmos upgrade` (Acervo §18.1): todo cérebro já publicado chega ao formato atual,
com o conteúdo da pessoa intacto e com volta.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest

from harness import AGENT, CLI, HUMAN, find_entity, frontmatter, git

pytestmark = pytest.mark.acervo

KIT = Path(__file__).resolve().parents[2]
INSTANCIAS = sorted((Path(__file__).parents[1] / "instancias").glob("*.bundle"))
ID = re.compile(r"^[A-Z]{2,4}-\d{8}-[A-Z0-9]{6}$")


def abrir(bundle: Path, destino: Path) -> Path:
    subprocess.run(["git", "clone", "-q", "-b", "main", str(bundle), str(destino)], check=True)
    git(destino, "remote", "remove", "origin")
    return destino


def kit_anterior(repo: Path) -> Path:
    """Deixa o cérebro como se um kit anterior o tivesse criado."""
    man = repo / "metadata" / "kit-manifest.json"
    dados = json.loads(man.read_text(encoding="utf-8"))
    for rel in ("tools/cosmos/ids.py", ".github/workflows/validate.yml",
                ".github/workflows/lease-audit.yml"):
        alvo = repo / rel
        alvo.write_bytes(alvo.read_bytes().replace(b"\r\n", b"\n") + b"\n# kit anterior\n")
        dados["files"][rel] = hashlib.sha256(alvo.read_bytes()).hexdigest()
    man.write_text(json.dumps(dados, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    p = repo / "metadata" / "tooling.yaml"
    p.write_text(re.sub(r"vendored_tag: .*", "vendored_tag: v0.0.1",
                        p.read_text(encoding="utf-8")), encoding="utf-8")
    git(repo, "add", "-A", identity=HUMAN)
    git(repo, "commit", "-qm", "kit anterior", identity=HUMAN)
    return repo


def conteudo(repo: Path) -> dict:
    saida = {}
    for p in repo.rglob("*.md"):
        if ".git" not in p.parts and ID.match(p.stem.split("--")[0]):
            corpo = p.read_text(encoding="utf-8").split("---", 2)[2]
            pasta = p.parent.relative_to(repo).as_posix()
            saida[f"{pasta}/{p.stem.split('--')[0]}"] = (corpo, frontmatter(p))
    return saida


@pytest.fixture
def antigo(repo, cosmos):
    cosmos("area", "create", "saude", identity=HUMAN, expect_ok=True)
    pid = cosmos("project", "create", "--title", "Correr 10 km", "--area", "saude",
                identity=HUMAN, expect_ok=True).json()["id"]
    cosmos("task", "create", "--title", "Comprar tênis", "--project", pid,
          identity=HUMAN, expect_ok=True)
    for t in ("Dormir bem", "Reserva de seis meses"):
        cosmos("note", "create", "--title", t, "--body", f"texto de {t}",
              identity=HUMAN, expect_ok=True)
    (repo / "resources/lista.txt").write_text("lista minha\n", encoding="utf-8")
    return kit_anterior(repo), cosmos


def test_kit_novo_no_mesmo_formato(antigo):
    repo, cosmos = antigo
    conferir_upgrade(repo, cosmos)
    assert not (repo / "tools/cosmos/ids.py").read_text(encoding="utf-8").endswith("anterior\n")


@pytest.mark.parametrize("bundle", INSTANCIAS, ids=[b.stem for b in INSTANCIAS])
def test_toda_instancia_publicada_migra(bundle, tmp_path, cosmos_bin):
    if not cosmos_bin:
        pytest.skip("`cosmos` não apontado")
    repo = abrir(bundle, tmp_path / "cerebro")
    cosmos = CLI(cosmos_bin, repo, "cosmos")
    conferir_upgrade(repo, cosmos)


def conferir_upgrade(repo, cosmos):
    antes, eventos = conteudo(repo), (repo / "audit/events.jsonl").read_bytes()
    assert len(antes) >= 4
    head = git(repo, "rev-parse", "HEAD").stdout

    plano = cosmos("upgrade", identity=HUMAN, expect_ok=True).json()
    assert plano["applied"] is False and plano["problems"] == []
    assert git(repo, "rev-parse", "HEAD").stdout == head, "o plano não altera nada"
    assert not git(repo, "status", "--porcelain").stdout

    assert cosmos("upgrade", "--apply", identity=HUMAN, expect_ok=True).json()["applied"]
    depois = conteudo(repo)
    assert depois.keys() == antes.keys()
    for rel, (corpo, fm) in antes.items():
        novo_corpo, novo_fm = depois[rel]
        assert novo_corpo == corpo, rel
        assert {k: novo_fm.get(k) for k in fm if k != "schema_version"} == \
            {k: v for k, v in fm.items() if k != "schema_version"}, rel
    assert (repo / "audit/events.jsonl").read_bytes().startswith(eventos)
    assert (repo / "resources/lista.txt").read_text(encoding="utf-8") == "lista minha\n"

    assert cosmos("health", identity=HUMAN).json()["status"] == "ok"
    assert cosmos("validate", identity=HUMAN).ok
    # Arquivo de ferramenta dividido ou que saiu do kit não fica para trás.
    kit = KIT / "TOOLING" / "tools" / "cosmos"
    assert {p.name for p in (repo / "tools/cosmos").glob("*.py")} == {p.name for p in kit.glob("*.py")}
    # A CLI que está DENTRO do cérebro passou a ser a nova.
    proprio = CLI(str(repo / "bin" / "cosmos"), repo, "cosmos")
    proprio("note", "create", "--title", "Depois", "--body", "x", identity=HUMAN, expect_ok=True)
    assert cosmos("upgrade", identity=HUMAN, expect_ok=True).json()["up_to_date"]


def test_upgrade_respeita_arquivos_editados(antigo):
    repo, cosmos = antigo
    (repo / ".github/workflows/validate.yml").write_text("# meu ajuste\n", encoding="utf-8")
    (repo / ".github/workflows/lease-audit.yml").unlink()
    (repo / "tools/cosmos/ids.py").write_text("# mexido\n", encoding="utf-8")
    git(repo, "add", "-A", identity=HUMAN)
    git(repo, "commit", "-qm", "ajustes meus", identity=HUMAN)

    kit = cosmos("upgrade", "--apply", identity=HUMAN, expect_ok=True).json()["kit"]
    assert (repo / ".github/workflows/validate.yml").read_text(encoding="utf-8") == "# meu ajuste\n"
    assert not (repo / ".github/workflows/lease-audit.yml").exists(), "o que a pessoa apagou não volta"
    assert kit["replaced_yours"] == ["tools/cosmos/ids.py"]
    guardado = list(repo.glob("reports/upgrade-*/sua-versao/tools/cosmos/ids.py"))
    assert guardado[0].read_text(encoding="utf-8") == "# mexido\n"


def test_upgrade_desfaz_e_refaz(antigo):
    repo, cosmos = antigo
    cosmos("upgrade", "--apply", identity=HUMAN, expect_ok=True)
    nid = cosmos("note", "create", "--title", "Escrita depois", identity=HUMAN,
                expect_ok=True).json()["id"]
    cosmos("upgrade", "--undo", identity=HUMAN, expect_ok=True)
    assert cosmos("health", identity=HUMAN).json()["vendored_tag"] == "v0.0.1"
    assert find_entity(repo, nid).exists(), "o que veio depois continua"
    r = cosmos("upgrade", "--apply", identity=HUMAN, expect_ok=True).json()
    assert r["applied"] and r["kit"]["kept_yours"] == []


def test_upgrade_recusas(antigo):
    repo, cosmos = antigo
    assert cosmos("upgrade", "--apply", identity=AGENT).denied
    (repo / "wiki" / "solto.txt").write_text("x", encoding="utf-8")
    assert cosmos("upgrade", "--apply", identity=HUMAN).denied, "mudança sem commit"


def test_formato_mais_novo_so_permite_leitura(repo, cosmos):
    p = repo / "metadata" / "tooling.yaml"
    p.write_text(re.sub(r"format_version: \d+", "format_version: 999",
                        p.read_text(encoding="utf-8")), encoding="utf-8")
    git(repo, "commit", "-qam", "do futuro", identity=HUMAN)
    head = git(repo, "rev-parse", "HEAD").stdout
    for args in (("note", "create", "--title", "x"), ("sync",), ("upgrade", "--apply")):
        assert cosmos(*args, identity=HUMAN).denied, args
    assert cosmos("task", "claim", "TSK-20260101-AAAAAA", identity=HUMAN).mentions("formato")
    assert cosmos("search", "x", identity=HUMAN).ok
    assert git(repo, "rev-parse", "HEAD").stdout == head


def test_schema_migrate_nao_rebaixa(repo, cosmos):
    nid = cosmos("note", "create", "--title", "Futura", identity=HUMAN, expect_ok=True).json()["id"]
    p = find_entity(repo, nid)
    p.write_text(p.read_text(encoding="utf-8").replace("schema_version: '1.0'",
                                                       "schema_version: '3.0'"), encoding="utf-8")
    cosmos("schema", "migrate", identity=HUMAN, expect_ok=True)
    assert frontmatter(p)["schema_version"] == "3.0"


def test_maquina_atrasada_recebe_o_upgrade_no_sync(antigo, tmp_path):
    """Uma máquina atualiza; a outra escreveu no formato antigo. As duas convergem."""
    repo, cosmos = antigo
    outro = tmp_path / "outra"
    subprocess.run(["git", "clone", "-q", str(repo), str(outro)], check=True)
    velha = CLI(str(outro / "bin" / "cosmos"), outro, "cosmos")
    nid = velha("note", "create", "--title", "Da máquina atrasada", identity=HUMAN,
                expect_ok=True).json()["id"]
    cosmos("upgrade", "--apply", identity=HUMAN, expect_ok=True)
    velha("sync", identity=HUMAN, expect_ok=True)
    nova = CLI(str(outro / "bin" / "cosmos"), outro, "cosmos")
    assert nova("health", identity=HUMAN).json()["status"] == "ok"
    assert nova("note", "show", nid, identity=HUMAN).ok
    assert nova("validate", identity=HUMAN).ok


def test_duas_maquinas_fazem_o_mesmo_upgrade(antigo, tmp_path):
    repo, cosmos = antigo
    outro = tmp_path / "outra"
    subprocess.run(["git", "clone", "-q", str(repo), str(outro)], check=True)
    outra = CLI(cosmos.binary, outro, "cosmos")
    for cli in (cosmos, outra):
        cli("upgrade", "--apply", identity=HUMAN, expect_ok=True)
    assert outra("sync", identity=HUMAN, expect_ok=True).json()["synced"]
    assert outra("health", identity=HUMAN).json()["status"] == "ok"


def test_com_chave_o_upgrade_exige_assinatura(repo, cosmos, chaves):
    """§17.6: o upgrade toca protected paths; sem a chave da pessoa, não entra."""
    chaves.registrar()
    p = repo / "metadata" / "tooling.yaml"
    p.write_text(re.sub(r"vendored_tag: .*", "vendored_tag: v0.0.1",
                        p.read_text(encoding="utf-8")), encoding="utf-8")
    chaves.commit("chaves e kit anterior")
    head = git(repo, "rev-parse", "HEAD").stdout

    plano = cosmos("upgrade", identity=HUMAN, expect_ok=True).json()
    assert plano["needs_signature"] and plano["problems"] == []

    git(repo, "config", "gpg.format", "ssh")
    git(repo, "config", "user.signingkey", str(chaves.privada_intrusa))
    assert cosmos("upgrade", "--apply", identity=HUMAN).denied
    assert git(repo, "rev-parse", "HEAD").stdout == head

    git(repo, "config", "user.signingkey", str(chaves.privada_humana))
    assert cosmos("upgrade", "--apply", identity=HUMAN, expect_ok=True).json()["applied"]
    assert cosmos("validate", identity=HUMAN).ok


def test_cerebro_sem_formato_e_recusado(repo, cosmos):
    p = repo / "metadata" / "tooling.yaml"
    p.write_text(re.sub(r"format_version: \d+\n", "", p.read_text(encoding="utf-8")),
                 encoding="utf-8")
    git(repo, "commit", "-qam", "sem formato", identity=HUMAN)
    r = cosmos("upgrade", "--apply", identity=HUMAN)
    assert r.denied and r.mentions("format_version")


@pytest.fixture
def formato_1(tmp_path, cosmos_bin):
    if not cosmos_bin:
        pytest.skip("`cosmos` não apontado")
    bundle = next(b for b in INSTANCIAS if b.name.startswith("formato-1-"))
    repo = abrir(bundle, tmp_path / "cerebro")
    return repo, CLI(cosmos_bin, repo, "cosmos")


def test_formato_2_poe_o_titulo_no_nome(formato_1):
    repo, cosmos = formato_1
    cosmos("upgrade", "--apply", identity=HUMAN, expect_ok=True)
    nomes = [p.stem.partition("--")[2] for p in (repo / "wiki").glob("NTE-*.md")]
    assert sorted(nomes) == ["", "dormir-bem-melhora-o-treino", "plano-de-treino",
                             "um-titulo-bem-comprido-desses-que-a-pessoa-escreve"]
    assert list(repo.glob("projects/PRJ-*/tasks/TSK-*--comprar-tenis.md"))
    assert not list(repo.glob("runtime/automations/*--*")), "runtime fica só com o código"


def test_desfazer_devolve_nomes_que_a_ferramenta_antiga_le(formato_1):
    repo, cosmos = formato_1
    cosmos("upgrade", "--apply", identity=HUMAN, expect_ok=True)
    nova = cosmos("note", "create", "--title", "Escrita depois", identity=HUMAN,
                  expect_ok=True).json()["id"]
    antiga = next((repo / "wiki").glob("NTE-*--plano-de-treino.md")).stem.split("--")[0]
    cosmos("note", "update", antiga, "--title", "Outro plano", identity=HUMAN, expect_ok=True)
    cosmos("upgrade", "--undo", identity=HUMAN, expect_ok=True)
    velha = CLI(str(repo / "bin" / "cosmos"), repo, "cosmos")
    assert velha("health", identity=HUMAN).json()["running_tag"] == "v0.1.0"
    for eid in (nova, antiga):
        assert velha("note", "show", eid, identity=HUMAN).ok
    assert velha("validate", identity=HUMAN).ok
    assert cosmos("upgrade", "--apply", identity=HUMAN, expect_ok=True).json()["applied"]


def _sem_manutencao(repo) -> None:
    """A versão antiga percorre também o `.git`, e o Git novo o arruma por trás enquanto ela lê."""
    git(repo, "config", "maintenance.auto", "false")
    git(repo, "config", "gc.auto", "0")


def test_maquina_no_formato_1_converge(formato_1, tmp_path):
    """Enquanto uma atualiza, a outra edita uma nota e cria uma tarefa no projeto."""
    repo, cosmos = formato_1
    outro = tmp_path / "outra"
    subprocess.run(["git", "clone", "-q", str(repo), str(outro)], check=True)
    _sem_manutencao(outro)
    velha = CLI(str(outro / "bin" / "cosmos"), outro, "cosmos")
    nota = next((outro / "wiki").glob("NTE-*.md"))
    nota.write_text(nota.read_text(encoding="utf-8") + "mais uma linha\n", encoding="utf-8")
    prj = next((outro / "projects").glob("PRJ-*")).name
    tsk = velha("task", "create", "--title", "Alongar", "--project", prj, identity=HUMAN,
                expect_ok=True).json()["id"]
    cosmos("upgrade", "--apply", identity=HUMAN, expect_ok=True)
    velha("sync", identity=HUMAN, expect_ok=True)
    nova = CLI(str(outro / "bin" / "cosmos"), outro, "cosmos")
    nova("sync", identity=HUMAN, expect_ok=True)
    assert find_entity(outro, tsk).name == f"{tsk}--alongar.md"
    assert "mais uma linha" in find_entity(outro, nota.stem).read_text(encoding="utf-8")
    assert nova("validate", identity=HUMAN).ok


def test_nota_reescrita_no_formato_1_nao_se_perde(formato_1, cosmos_bin, tmp_path):
    """O sync antigo recusa sem mexer em nada; o upgrade na outra máquina resolve."""
    repo, cosmos = formato_1
    remoto, outro = tmp_path / "remoto.git", tmp_path / "outra"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    git(repo, "remote", "add", "origin", str(remoto))
    git(repo, "push", "-q", "origin", "main")
    subprocess.run(["git", "clone", "-q", str(remoto), str(outro)], check=True)
    _sem_manutencao(outro)
    velha = CLI(str(outro / "bin" / "cosmos"), outro, "cosmos")
    nid = next((outro / "wiki").glob("NTE-*.md")).stem
    texto = " ".join(f"linha nova {i}" for i in range(60))
    velha("note", "update", nid, "--body", texto, identity=HUMAN, expect_ok=True)
    cosmos("upgrade", "--apply", identity=HUMAN, expect_ok=True)
    cosmos("sync", identity=HUMAN, expect_ok=True)

    if not velha("sync", identity=HUMAN).ok:
        assert "linha nova 59" in find_entity(outro, nid).read_text(encoding="utf-8")
        assert not git(outro, "status", "--porcelain").stdout
        CLI(cosmos_bin, outro, "cosmos")("upgrade", "--apply", identity=HUMAN, expect_ok=True)
    nova = CLI(str(outro / "bin" / "cosmos"), outro, "cosmos")
    nova("sync", identity=HUMAN, expect_ok=True)
    assert "linha nova 59" in find_entity(outro, nid).read_text(encoding="utf-8")
    assert nova("validate", identity=HUMAN).ok
