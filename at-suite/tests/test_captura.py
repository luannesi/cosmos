"""Capturas de outros apps (Acervo §14.2): Klip e Tawk alimentam o inbox."""
from __future__ import annotations

import datetime as dt
import os
import shutil
import subprocess
import sys

import pytest
import yaml

from harness import AGENT, CLI, HUMAN, events, find_entity, frontmatter, git

pytestmark = pytest.mark.acervo

HOJE = dt.date.today().isoformat()
FALA = "Fala de outra pessoa"


def base36(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n, 36)
        s = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + s
    return s


class App:
    """O repositório de um app, como o celular o deixaria."""

    def __init__(self, pasta):
        self.pasta = pasta
        pasta.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(pasta)], check=True)

    def gravar(self, rel: str, texto: str | None) -> None:
        p = self.pasta / rel
        if texto is None:
            p.unlink()
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(texto, encoding="utf-8", newline="\n")
        git(self.pasta, "add", "-A")
        assert git(self.pasta, "commit", "-qm", "app", identity=HUMAN).ok

    def coleta(self, chave="ab12cd34", titulo="Dormir melhor", dia=HOJE, extra="") -> str:
        rel = f"coletas/{dia}/{dia}_KLIP_youtube-091011-{chave}.md"
        self.gravar(rel, f"# YouTube\n\n- Data: {dia} 09:10:11\n- Título: {titulo}\n"
                         f"- URL: https://example.invalid/v\n{extra}")
        return rel

    def reuniao(self, notas="", ia="", criada=None, titulo="Visita à obra") -> str:
        ms = criada or int(dt.datetime.now().timestamp() * 1000)
        rel = f"notas/{HOJE}_visita-a-obra_{base36(ms)}.md"
        partes = "".join(
            f"\n## {nome}\n\n<!-- tawk:{marca} -->\n{texto}\n<!-- tawk:fim -->\n"
            for nome, marca, texto in (("Minhas notas", "minhas-notas", notas),
                                       ("Notas da IA", "notas-da-ia", ia),
                                       ("Transcrição", "transcricao", FALA)) if texto)
        self.gravar(rel, f"---\ntitulo: {titulo}\ncriada: {ms}\npasta: Casa\n---\n\n"
                         f"# {titulo}\n{partes}")
        return rel


@pytest.fixture
def klip(tmp_path):
    return App(tmp_path / "klip-data")


@pytest.fixture
def tawk(tmp_path):
    return App(tmp_path / "tawk-data")


def ligar(cosmos, app, nome, *args):
    return cosmos("inbox", "connect", nome, str(app.pasta), *args, identity=HUMAN, expect_ok=True)


def puxar(cosmos, quem=AGENT) -> dict:
    return cosmos("inbox", "pull", identity=quem, expect_ok=True).json()["apps"][0]


def test_klip_entra_uma_vez_como_dado_externo(repo, cosmos, klip):
    ligar(cosmos, klip, "klip")
    assert puxar(cosmos)["new"] == [], "repositório ainda vazio"
    klip.coleta(extra="- Print: ![print](a b.jpg)\n- Etiquetas: sono\n\n> trecho\n")
    klip.gravar("indice-coletas.md", "# Índice\n")
    [i] = puxar(cosmos)["new"]
    p = find_entity(repo, i)
    fm, texto = frontmatter(p), p.read_text(encoding="utf-8")
    assert p.name == f"{i}--dormir-melhor.md" and p.parent.name == "inbox"
    assert fm["provenance"]["origin"] == "external_source" and fm["status"] == "raw"
    assert "https://example.invalid/v" in texto and "sono" in texto and "> trecho" in texto
    assert "a%20b.jpg" in texto or "a b.jpg" in texto
    assert puxar(cosmos)["new"] == []
    assert cosmos("validate", identity=HUMAN).ok
    assert not git(repo, "status", "--porcelain").stdout
    log = git(repo, "log", "--format=%B").stdout + str(events(repo))
    assert "Dormir" not in log and "dormir" not in log


def test_nome_antigo_do_klip(cosmos, klip):
    klip.gravar(f"coletas/{HOJE}/09-10-11_YouTube_ab12cd34.md", "# YouTube\n\n- Nota: antiga\n")
    ligar(cosmos, klip, "klip")
    assert len(puxar(cosmos)["new"]) == 1


def test_so_o_que_veio_depois_de_ligar(cosmos, klip):
    klip.coleta(chave="00000001", dia="2026-01-05")
    klip.coleta(chave="00000002")
    ligar(cosmos, klip, "klip")
    assert len(puxar(cosmos)["new"]) == 1
    ligar(cosmos, klip, "klip", "--since", "2026-01-01")
    [i] = puxar(cosmos)["new"]
    assert i.startswith("INB-20260105-")


def test_tawk_sem_transcricao(repo, cosmos, tawk):
    ligar(cosmos, tawk, "tawk")
    ms = int(dt.datetime.now().timestamp() * 1000)
    tawk.reuniao(criada=ms)
    r = puxar(cosmos)
    assert r["new"] == [] and r["waiting"] == 1, "só transcrição: espera as notas"

    tawk.reuniao(notas="Trocar o piso\n\n---\n\nOutra", criada=ms)
    [i] = puxar(cosmos)["new"]
    tawk.reuniao(notas="Trocar o piso", ia="## Decisões\n\n- Piso novo", criada=ms)
    assert puxar(cosmos)["updated"] == [i]
    texto = find_entity(repo, i).read_text(encoding="utf-8")
    assert "Trocar o piso" in texto and "Piso novo" in texto and "Casa" in texto
    assert FALA not in texto
    assert FALA not in git(repo, "log", "-p").stdout
    assert cosmos("validate", identity=HUMAN).ok


def test_titulo_que_quebraria_o_frontmatter(repo, cosmos, klip):
    klip.coleta(titulo="antes --- depois: [x] " + "longo " * 40)
    ligar(cosmos, klip, "klip")
    [i] = puxar(cosmos)["new"]
    assert frontmatter(find_entity(repo, i))["title"].startswith("antes – depois: [x]")
    assert cosmos("inbox", "show", i, identity=HUMAN).ok


@pytest.mark.parametrize("como", ["triado", "editado", "apagado"])
def test_nao_mexe_no_que_a_pessoa_ja_tratou(repo, cosmos, klip, como):
    ligar(cosmos, klip, "klip")
    klip.coleta()
    [i] = puxar(cosmos)["new"]
    p = find_entity(repo, i)
    if como == "triado":
        cosmos("inbox", "update", i, "--field", "status=archived", identity=HUMAN, expect_ok=True)
    elif como == "editado":
        p.write_text(p.read_text(encoding="utf-8") + "\nminha observação\n", encoding="utf-8")
    else:
        p.unlink()
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "x", identity=HUMAN)
    antes = p.read_text(encoding="utf-8") if p.exists() else None
    klip.coleta(titulo="Outro título")
    r = puxar(cosmos)
    assert r["new"] == [] and r["updated"] == []
    assert (p.read_text(encoding="utf-8") if p.exists() else None) == antes


def test_mudou_no_celular_antes_da_triagem(repo, cosmos, klip):
    ligar(cosmos, klip, "klip")
    rel = klip.coleta()
    [i] = puxar(cosmos)["new"]
    klip.coleta(titulo="Acordar cedo")
    assert puxar(cosmos)["updated"] == [i]
    assert find_entity(repo, i).name == f"{i}--acordar-cedo.md"
    klip.gravar(rel, None)
    puxar(cosmos)
    assert find_entity(repo, i), "apagar no app não apaga no cérebro"


def test_duas_maquinas_geram_o_mesmo_item(repo, cosmos, cosmos_bin, klip, tmp_path):
    klip.coleta()
    ligar(cosmos, klip, "klip")
    remoto = tmp_path / "r.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    git(repo, "remote", "add", "origin", str(remoto))
    cosmos("sync", identity=HUMAN, expect_ok=True)
    outra = tmp_path / "outra"
    subprocess.run(["git", "clone", "-q", str(remoto), str(outra)], check=True)
    la = CLI(cosmos_bin, outra, "cosmos")
    [i] = puxar(cosmos)["new"]
    assert puxar(la)["new"] == [i]
    cosmos("sync", identity=AGENT, expect_ok=True)
    assert la("sync", identity=AGENT, expect_ok=True).json()["synced"]
    assert not frontmatter(find_entity(outra, i))["conflicts"]


def test_ligar_e_ato_humano(repo, cosmos, klip):
    assert cosmos("inbox", "connect", "klip", str(klip.pasta), identity=AGENT).mentions("protected")
    ligar(cosmos, klip, "klip")
    assert cosmos("validate", identity=HUMAN).ok
    assert cosmos("inbox", "disconnect", "klip", identity=AGENT).denied
    cosmos("inbox", "disconnect", "klip", identity=HUMAN, expect_ok=True)
    assert cosmos("inbox", "pull", identity=AGENT, expect_ok=True).json() == {"apps": []}


@pytest.mark.parametrize("url", [
    "ext::sh -c id", "--upload-pack=x", "http://github.com/a/b", "https://github.com/a",
    "https://eu:segredo@github.com/a/b", "https://ghp_abc@github.com/a/b"])
def test_endereco_recusado(repo, cosmos, url):
    assert cosmos("inbox", "connect", "klip", "--", url, identity=HUMAN).denied
    assert not (repo / "metadata/registries/capture.yaml").exists()


def test_app_fora_do_ar_nao_impede_o_outro(cosmos, klip, tawk):
    ligar(cosmos, klip, "klip"); ligar(cosmos, tawk, "tawk")
    tawk.reuniao(notas="ok")
    shutil.move(klip.pasta, klip.pasta.with_name("sumiu"))
    a, b = cosmos("inbox", "pull", identity=AGENT, expect_ok=True).json()["apps"]
    assert a["error"] and len(b["new"]) == 1


def test_sensivel_deixa_o_titulo_fora_do_nome(repo, cosmos, klip):
    ligar(cosmos, klip, "klip", "--sensitive", "yes")
    klip.coleta()
    [i] = puxar(cosmos)["new"]
    assert find_entity(repo, i).name == f"{i}.md"


@pytest.mark.skipif(os.name == "nt", reason="TZ não muda o fuso do processo no Windows")
def test_o_id_nao_depende_do_fuso_da_maquina(repo, cosmos, tawk, monkeypatch):
    """23h30 em São Paulo já é o dia seguinte num servidor em UTC."""
    quotas = repo / "runtime/policies/quotas.yaml"
    quotas.write_text(quotas.read_text(encoding="utf-8") + "timezone: America/Sao_Paulo\n",
                      encoding="utf-8")
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "fuso", identity=HUMAN)
    noite = dt.datetime(2026, 12, 31, 2, 30, tzinfo=dt.timezone.utc)
    tawk.reuniao(notas="ok", criada=int(noite.timestamp() * 1000))
    ligar(cosmos, tawk, "tawk", "--since", "2026-12-01")
    monkeypatch.setenv("TZ", "UTC")
    [i] = puxar(cosmos)["new"]
    assert i.startswith("INB-20261230-")
    assert str(frontmatter(find_entity(repo, i))["created_at"]).startswith("2026-12-31")


# --------------------------------------------------------------------------- #
# captura na chegada: o workflow `capture`                                     #
# --------------------------------------------------------------------------- #

@pytest.fixture
def na_nuvem(repo, cosmos, tmp_path):
    """Roda o passo do workflow num clone, como o GitHub Actions faria."""
    remoto = tmp_path / "r.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
    git(repo, "remote", "add", "origin", str(remoto))
    n = 0

    def rodar() -> subprocess.CompletedProcess:
        nonlocal n
        n += 1
        cosmos("sync", identity=HUMAN, expect_ok=True)
        la, temp = tmp_path / f"runner{n}", tmp_path / f"temp{n}"
        temp.mkdir()
        subprocess.run(["git", "clone", "-q", str(remoto), str(la)], check=True)
        wf = yaml.safe_load((la / ".github/workflows/capture.yml").read_text(encoding="utf-8"))
        [passo] = [p for p in wf["jobs"]["capture"]["steps"] if p.get("name") == "capture"]
        bin_ = temp / "bin"
        bin_.mkdir()
        (bin_ / "python").symlink_to(sys.executable)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "COSMOS_"))}
        env |= {k: v for k, v in passo["env"].items() if "${{" not in v}
        env |= {"CAPTURE_TOKEN": "segredo-de-teste", "RUNNER_TEMP": str(temp),
                "PATH": f"{bin_}{os.pathsep}{env['PATH']}",
                "GIT_CONFIG_GLOBAL": os.devnull}
        return subprocess.run(["bash", "-c", passo["run"]], cwd=la, env=env,
                              capture_output=True, text=True, encoding="utf-8", timeout=180)

    return rodar


so_linux = pytest.mark.skipif(sys.platform != "linux", reason="o workflow roda em ubuntu-latest")


def test_workflow_nasce_desligado_e_ignora_o_aviso(repo):
    texto = (repo / ".github/workflows/capture.yml").read_text(encoding="utf-8")
    assert yaml.safe_load(texto)["jobs"]["capture"]["if"] == "vars.COSMOS_CAPTURE == 'on'"
    assert "github.event" not in texto and "client_payload" not in texto


@so_linux
def test_workflow_traz_e_entrega(repo, cosmos, klip, na_nuvem):
    ligar(cosmos, klip, "klip")
    klip.coleta()
    p = na_nuvem()
    assert p.returncode == 0, p.stdout + p.stderr
    assert "klip: 1 novos" in p.stdout and "Dormir" not in p.stdout + p.stderr
    cosmos("sync", identity=HUMAN, expect_ok=True)
    [item] = (repo / "inbox").glob("INB-*.md")
    assert puxar(cosmos)["new"] == [], "o computador não repete o que a nuvem trouxe"
    assert "segredo-de-teste" not in git(repo, "log", "-p").stdout
    assert cosmos("validate", identity=HUMAN).ok
    assert "klip: 0 novos" in na_nuvem().stdout


@so_linux
def test_workflow_falha_a_vista(cosmos, klip, na_nuvem):
    p = na_nuvem()
    assert p.returncode == 1 and "nenhum app ligado" in p.stdout
    ligar(cosmos, klip, "klip")
    shutil.move(klip.pasta, klip.pasta.with_name("sumiu"))
    p = na_nuvem()
    assert p.returncode == 1 and "::error::klip" in p.stdout


@so_linux
def test_chave_do_workflow_chega_ao_git(repo):
    wf = yaml.safe_load((repo / ".github/workflows/capture.yml").read_text(encoding="utf-8"))
    texto = wf["jobs"]["capture"]["steps"][-1]["run"]
    ajudante = texto.split("GIT_CONFIG_VALUE_0='", 1)[1].split("'", 1)[0]
    env = {**os.environ, "GIT_CONFIG_COUNT": "1", "GIT_TERMINAL_PROMPT": "0",
           "GIT_CONFIG_KEY_0": "credential.https://github.com.helper",
           "GIT_CONFIG_VALUE_0": ajudante, "CAPTURE_TOKEN": "segredo-de-teste"}

    def pedir(servidor: str) -> str:
        return subprocess.run(["git", "credential", "fill"], env=env, capture_output=True, text=True,
                              input=f"protocol=https\nhost={servidor}\nusername=eu\n\n").stdout

    assert "password=segredo-de-teste" in pedir("github.com")
    assert "segredo-de-teste" not in pedir("example.invalid")


def test_segredo_capturado_no_celular_chega_sem_o_valor(repo, cosmos, klip):
    ligar(cosmos, klip, "klip")
    klip.coleta(titulo="wifi da casa", extra="- Nota: senha: tr0ub4dor, da sala\n")
    klip.coleta(chave="00000002", titulo="Receita")
    r = puxar(cosmos)
    assert len(r["new"]) == 2 and r["masked"] == 1
    texto = "".join(find_entity(repo, i).read_text(encoding="utf-8") for i in r["new"])
    assert "tr0ub4dor" not in texto and "[removido: senha]" in texto and "da sala" in texto
    assert puxar(cosmos)["updated"] == []
