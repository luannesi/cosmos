"""
Captura de outros apps (Acervo §14.2).

O app do celular grava no próprio repositório Git; aqui o cérebro só LÊ esse
repositório e cria um item no inbox por captura nova. Nada volta para o app, e
nenhuma credencial é guardada: vale a do Git desta máquina.

Uma captura gera sempre o mesmo ID. Por isso duas máquinas não a duplicam, e o
ledger basta para saber que ela já entrou, mesmo que o item tenha sido apagado.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

from . import entidades, gitops, ids, ledger, segredos, yamlio
from .repo import ErroCosmos, Identidade

CONFIG = "metadata/registries/capture.yaml"
PRAZO_S = 180
_FMT = "%Y-%m-%dT%H:%M:%S.%fZ"


@dataclass(frozen=True)
class Arquivo:
    """Uma captura no repositório do app, conhecida só pelo caminho."""
    chave: str
    quando: _dt.datetime        # hora da pessoa, sem fuso
    caminho: str
    versao: str                 # SHA do Git: muda quando o conteúdo muda


def fuso_da_pessoa(repo: Path) -> _dt.tzinfo | None:
    """
    O fuso da pessoa, e não o da máquina: a data entra no ID, e um servidor em UTC
    daria outro ID à mesma reunião da noite. None, o da máquina, se não há fuso
    registrado ou se o sistema não tem a tabela de fusos (Windows sem `tzdata`).
    """
    nome = (yamlio.ler_yaml(repo / "runtime/policies/quotas.yaml") or {}).get("timezone")
    try:
        return ZoneInfo(str(nome)) if nome else None
    except (OSError, ValueError, KeyError):
        return None


# --------------------------------------------------------------------------- #
# Klip: coletas/AAAA-MM-DD/AAAA-MM-DD_KLIP_origem-HHMMSS-id.md                 #
# --------------------------------------------------------------------------- #

_KLIP = re.compile(r"coletas/(\d{4}-\d\d-\d\d)/\1_KLIP_[a-z0-9-]+-(\d\d)(\d\d)(\d\d)-([0-9a-f]{8})\.md")
_KLIP_ATE_3_0 = re.compile(r"coletas/(\d{4}-\d\d-\d\d)/(\d\d)-(\d\d)-(\d\d)_[^/]+_([0-9a-f]{8})\.md")


def _klip_caminho(rel: str, fuso) -> tuple[str, _dt.datetime] | None:
    m = _KLIP.fullmatch(rel) or _KLIP_ATE_3_0.fullmatch(rel)
    if not m:
        return None
    dia, h, mi, s, chave = m.groups()
    return chave, _dt.datetime.fromisoformat(f"{dia}T{h}:{mi}:{s}")


def _klip_ler(texto: str, link) -> tuple[str, str] | None:
    if not texto.startswith("# "):
        return None
    cabeca, _, corpo = texto.partition("\n")

    def campo(nome: str) -> str:
        m = re.search(rf"^- {nome}: (.+)$", corpo, re.M)
        return m.group(1).strip() if m else ""

    trecho = re.search(r"^> (.*\S.*)$", corpo, re.M)
    titulo = (campo("Título") or campo("Nota") or (trecho.group(1) if trecho else "")
              or campo("URL") or cabeca[2:])
    corpo = re.sub(r"^- Print: !\[print\]\((.+)\)$",
                   lambda m: f"- Print: {link(m.group(1))}", corpo, flags=re.M)
    return titulo, f"Origem: {cabeca[2:].strip()}, pelo Klip\n\n{corpo.strip()}"


# --------------------------------------------------------------------------- #
# Tawk: notas/AAAA-MM-DD_titulo_id.md, com o id = criação em ms, na base 36    #
# --------------------------------------------------------------------------- #

_TAWK = re.compile(r"notas/\d{4}-\d\d-\d\d_[^/]*_([0-9a-z]{6,10})\.md")


def _tawk_caminho(rel: str, fuso) -> tuple[str, _dt.datetime] | None:
    m = _TAWK.fullmatch(rel)
    if not m:
        return None
    try:
        quando = _dt.datetime.fromtimestamp(int(m.group(1), 36) / 1000, fuso)
        return m.group(1), quando.replace(tzinfo=None)
    except (ValueError, OverflowError, OSError):
        return None


def _tawk_ler(texto: str, link) -> tuple[str, str] | None:
    """As notas da pessoa e as da IA. A transcrição não entra: fica no app, com um link."""
    m = re.match(r"---\n(.*?)\n---\n", texto, re.S)
    if not m:
        return None
    campos = dict(l.split(": ", 1) for l in m.group(1).split("\n") if ": " in l)

    def parte(marca: str) -> str:
        abre = f"\n<!-- tawk:{marca} -->\n"
        if abre not in texto:
            return ""
        return texto.split(abre, 1)[1].split("\n<!-- tawk:fim -->", 1)[0].strip()

    partes = [f"## {nome}\n\n{conteudo}" for nome, conteudo in
              (("Minhas notas", parte("minhas-notas")), ("Notas da IA", parte("notas-da-ia")))
              if conteudo]
    if not partes:
        return None             # só transcrição: espera as notas
    origem = "Origem: reunião, pelo Tawk" + (
        f", pasta {campos['pasta']}" if campos.get("pasta") else "")
    return (campos.get("titulo") or "Reunião",
            "\n\n".join([origem, *partes, f"Nota completa: {link('')}"]))


APPS = {"klip": (_klip_caminho, _klip_ler), "tawk": (_tawk_caminho, _tawk_ler)}


# --------------------------------------------------------------------------- #
# leitura do repositório do app                                                #
# --------------------------------------------------------------------------- #

def endereco(url: str) -> str:
    """
    Confere o endereço e, no GitHub por HTTPS, põe a conta dona nele: é o que faz
    o Git escolher a credencial certa numa máquina com mais de uma conta.
    """
    url = url.strip()
    if url.startswith("-") or "::" in url or re.match(r"(http|git|ftp)://", url, re.I):
        raise ErroCosmos("endereço recusado: use https://, ssh ou uma pasta local", "policy")
    if re.match(r"https://", url, re.I):
        p = urlsplit(url)
        if p.password or re.match(r"(gh[a-z]_|github_pat_)", p.username or ""):
            raise ErroCosmos("o endereço traz uma chave de acesso, e ele fica gravado no "
                             "cérebro. Use o endereço sem ela: vale o login do Git", "policy")
        partes = p.path.strip("/").split("/")
        if p.hostname == "github.com" and not p.username:
            if len(partes) != 2:
                raise ErroCosmos("endereço do GitHub incompleto: https://github.com/dono/nome",
                                 "reference")
            return f"https://{partes[0]}@github.com/{'/'.join(partes)}"
    return url


def _pagina(url: str) -> str:
    """O endereço do repositório no navegador, ou vazio fora do GitHub."""
    m = re.fullmatch(r"(?:https://(?:[^@/]+@)?|git@|ssh://git@)github\.com[:/]"
                     r"([^/]+/[^/]+?)(?:\.git)?/?", url)
    return f"https://github.com/{m.group(1)}/blob/HEAD/" if m else ""


class _Copia:
    """Cópia rasa do repositório do app, dentro de `.git/`: nunca é versionada."""

    def __init__(self, repo: Path, app: str, url: str, perguntar: bool):
        comum = gitops.git(repo, "rev-parse", "--git-common-dir").stdout.strip()
        self.pasta = (repo / comum / "cosmos-capture" / f"{app}.git").resolve()
        self.url = url
        self.env = {**os.environ, "GIT_ALLOW_PROTOCOL": "https:ssh:file", "LC_ALL": "C"}
        if not perguntar:       # numa sessão de agente, ninguém responderia
            self.env |= {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}

    def _git(self, *args: str) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(["git", *args], cwd=self.pasta, env=self.env,
                                  capture_output=True, stdin=subprocess.DEVNULL,
                                  timeout=PRAZO_S)
        except subprocess.TimeoutExpired as exc:
            raise ErroCosmos("o repositório demorou demais para responder", "reference") from exc

    def atualizar(self) -> list[tuple[str, str]] | None:
        """Caminho e SHA de cada arquivo da versão atual; None se o repositório ainda está vazio."""
        if not (self.pasta / "HEAD").exists():
            self.pasta.mkdir(parents=True, exist_ok=True)
            self._git("init", "-q", "--bare")
            self._git("remote", "add", "origin", self.url)
        self._git("remote", "set-url", "origin", self.url)
        # Os prints ficam de fora: só o texto é lido.
        p = self._git("fetch", "-q", "--no-tags", "--depth=1", "--filter=blob:limit=256k",
                      "origin", "+HEAD:refs/capture/atual")
        if p.returncode != 0:
            erro = p.stderr.decode("utf-8", "replace").strip()
            if "couldn't find remote ref HEAD" in erro:
                return None
            raise ErroCosmos(erro.splitlines()[-1][:200] if erro else "leitura recusada",
                             "reference")
        saida = self._git("ls-tree", "-r", "-z", "refs/capture/atual").stdout
        linhas = saida.decode("utf-8", "replace").split("\0")
        return [(rel, meta.split()[2]) for meta, _, rel in
                (l.partition("\t") for l in linhas if l)]

    def ler(self, versao: str) -> str:
        p = self._git("cat-file", "blob", versao)
        if p.returncode != 0:
            raise ErroCosmos("um arquivo não pôde ser lido", "reference")
        return p.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


# --------------------------------------------------------------------------- #
# configuração                                                                 #
# --------------------------------------------------------------------------- #

def configurados(repo: Path) -> dict:
    return (yamlio.ler_yaml(repo / CONFIG) or {}).get("apps") or {}


def ligar(repo: Path, ident: Identidade, app: str, url: str, desde: str | None,
          sensivel: bool) -> dict:
    ident.exigir_nao_agente(CONFIG)
    try:
        desde = (_dt.date.fromisoformat(desde) if desde else _dt.date.today()).isoformat()
    except ValueError as exc:
        raise ErroCosmos("`--since` pede uma data: AAAA-MM-DD", "schema") from exc
    url = endereco(url)
    _Copia(repo, app, url, perguntar=True).atualizar()      # falha aqui, não no dia a dia
    apps = {**configurados(repo), app: {"url": url, "since": desde, "sensitive": sensivel}}
    yamlio.escrever_yaml(repo / CONFIG, {"apps": apps})
    return {"app": app, **apps[app]}


def desligar(repo: Path, ident: Identidade, app: str) -> dict:
    ident.exigir_nao_agente(CONFIG)
    apps = configurados(repo)
    if app not in apps:
        raise ErroCosmos(f"`{app}` não está ligado", "reference")
    del apps[app]
    yamlio.escrever_yaml(repo / CONFIG, {"apps": apps})
    return {"app": app, "connected": False}


# --------------------------------------------------------------------------- #
# captura                                                                      #
# --------------------------------------------------------------------------- #

def _id(app: str, a: Arquivo) -> str:
    h = hashlib.sha256(f"{app}:{a.chave}".encode()).digest()
    n = len(ids.ALFABETO)
    return f"INB-{a.quando:%Y%m%d}-" + "".join(ids.ALFABETO[b % n] for b in h[:6])


def _marca(corpo: str) -> str:
    return hashlib.sha256(corpo.strip().encode()).hexdigest()[:16]


def _titulo(texto: str) -> str:
    # `---` no frontmatter encerraria o bloco.
    limpo = re.sub(r"-{3,}", "–", " ".join(texto.split()))
    return limpo[:80] + "…" if len(limpo) > 80 else limpo


def puxar(repo: Path, ident: Identidade) -> list[dict]:
    """Traz o que é novo de cada app. Um app fora do ar não impede os outros."""
    conhecidos = {e.get("entity_id") for e in ledger.ler(repo)}
    saida = []
    for app, cfg in configurados(repo).items():
        r = {"app": app, "new": [], "updated": [], "waiting": 0}
        saida.append(r)
        if app not in APPS:
            r["error"] = "app desconhecido por esta versão do kit"
            continue
        try:
            _puxar_app(repo, ident, app, cfg, conhecidos, r)
        except ErroCosmos as exc:
            r["error"] = str(exc)
    return saida


def _puxar_app(repo: Path, ident: Identidade, app: str, cfg: dict,
               conhecidos: set, r: dict) -> None:
    do_caminho, ler = APPS[app]
    url = endereco(str(cfg["url"]))
    copia = _Copia(repo, app, url, perguntar=False)
    desde = _dt.date.fromisoformat(str(cfg["since"]))
    pagina, fuso = _pagina(url), fuso_da_pessoa(repo)

    for rel, versao in copia.atualizar() or []:
        lido = do_caminho(rel, fuso)
        if not lido or lido[1].date() < desde:
            continue
        a = Arquivo(lido[0], lido[1], rel, versao)
        eid = _id(app, a)
        path = entidades.achar(repo, eid)
        if eid in conhecidos and path is None:
            continue                                # a pessoa apagou: não volta

        fm, corpo_atual = yamlio.ler(path) if path else ({}, "")
        captura = fm.get("capture") or {}
        if path and (captura.get("version") == versao or fm.get("status") != "raw"
                     or captura.get("body") != _marca(corpo_atual)):
            continue            # nada mudou, já foi triado, ou a pessoa editou aqui

        def link(ao_lado: str) -> str:
            alvo = f"{rel.rsplit('/', 1)[0]}/{ao_lado}" if ao_lado else rel
            return pagina + quote(alvo) if pagina else f"`{alvo}` no repositório do app"

        conteudo = ler(copia.ler(versao), link)
        if conteudo is None:
            r["waiting"] += 1
            continue
        # Ninguém está aqui para responder: o valor sai, e o original continua no app.
        corpo, no_corpo = segredos.mascarar(conteudo[1])
        titulo, no_titulo = segredos.mascarar(_titulo(conteudo[0]))
        if no_corpo or no_titulo:
            r["masked"] = r.get("masked", 0) + 1
        if path:
            entidades.aplicar_opcoes(repo, fm, {"title": titulo}, ident.ator)
            if path.stem != entidades.nome_base(fm):
                path = entidades.renomear(path, fm)
        else:
            fm = entidades.criar(repo, "inbox", ident.ator, {
                "title": titulo, "sensitive": "yes" if cfg.get("sensitive") else None})
            fm["id"] = eid
            # A hora da captura, e não a de agora: duas máquinas geram o mesmo arquivo.
            fm["created_at"] = fm["updated_at"] = (
                a.quando.replace(tzinfo=fuso).astimezone(_dt.timezone.utc).strftime(_FMT))
            path = repo / "inbox" / f"{entidades.nome_base(fm)}.md"
        fm["capture"] = {"key": f"{app}:{a.chave}", "version": versao, "body": ""}
        yamlio.escrever(path, fm, corpo)
        fm["capture"]["body"] = _marca(yamlio.ler(path)[1])     # como ficou em disco
        yamlio.escrever(path, fm, corpo)
        novo = not captura
        ledger.append(repo, actor=ident.ator, surface=ident.surface, entity_id=eid,
                      action="inbox.add" if novo else "inbox.update", risk_class="A1")
        conhecidos.add(eid)
        r["new" if novo else "updated"].append(eid)
