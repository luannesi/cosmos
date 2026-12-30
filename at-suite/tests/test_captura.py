"""Capturas de outros apps (Acervo §14.2): Klip e Tawk alimentam o inbox."""
from __future__ import annotations

import datetime as dt
import shutil
import subprocess

import pytest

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
