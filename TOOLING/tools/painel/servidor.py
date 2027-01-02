"""
Servidor local do painel: biblioteca padrão do Python, sem instalar nada.

Escuta só em 127.0.0.1. Pedido com `Host` ou `Origin` de fora é recusado, porque
um site aberto no mesmo navegador consegue chamar portas locais. A página só
recebe identificadores: quem resolve o caminho do arquivo é o servidor.

Toda gravação passa pela CLI do cérebro (`escrita.py`): a página só escolhe entre
ações com nome, e nunca monta um comando.

Com `--phone`, abre uma segunda porta, também só em 127.0.0.1, para uma rede privada
entre os aparelhos da pessoa entregar ali. Nessa porta nada é respondido sem a chave
do aparelho (`acesso.py`), e a porta do computador continua fechada para fora: é por
isso que são duas, em vez de uma que tentasse adivinhar de onde o pedido veio.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from ..cosmos import gitops
from .acesso import SEM_USO, Acesso, conferir_nome
from .escrita import Escritor, Recusa, acervo
from .leitura import Leitor

PORTA = 5220
PORTA_CELULAR = 5219
TENTATIVAS = 10
COOKIE = "__Host-cosmos"
MAX_TEXTO = 20_000
PAGINA = Path(__file__).resolve().parent / "pagina"

# Lista fechada: nada fora dela é servido. Tipos fixos porque, no Windows, o
# registro pode dizer que .js é texto puro e o navegador recusa o módulo.
ARQUIVOS = {
    "/": ("pagina-principal.html", "text/html"),
    "/estilo-painel.css": ("estilo-painel.css", "text/css"),
    "/app-painel.js": ("app-painel.js", "text/javascript"),
    "/mapa-disco.js": ("mapa-disco.js", "text/javascript"),
    "/texto-markdown.js": ("texto-markdown.js", "text/javascript"),
    "/icone-painel.svg": ("icone-painel.svg", "image/svg+xml"),
}
# O que um aparelho ainda sem autorização recebe: a tela que pede o código.
ENTRADA = {"/": ("entrada-celular.html", "text/html"), "/entrada-celular.js": ("entrada-celular.js", "text/javascript"),
           **{k: ARQUIVOS[k] for k in ("/estilo-painel.css", "/icone-painel.svg")}}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def abrir_no_editor(path: Path) -> None:
    if os.name == "nt":
        os.startfile(path)      # type: ignore[attr-defined]
        return
    programa = "open" if sys.platform == "darwin" else "xdg-open"
    try:
        subprocess.Popen([programa, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        raise Recusa(500, "este computador não tem um programa padrão para abrir o arquivo")


class Pedido(BaseHTTPRequestHandler):
    server: "Servidor"
    server_version, sys_version = "Cosmos", ""

    def log_message(self, *args) -> None:
        pass

    def _responder(self, codigo: int, corpo: bytes, tipo: str, cookie: str = "") -> None:
        self.send_response(codigo)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Type", f"{tipo}; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(corpo)

    def _json(self, dados, codigo: int = 200, cookie: str = "") -> None:
        self._responder(codigo, json.dumps(dados, ensure_ascii=False).encode(), "application/json", cookie)

    def _arquivo(self, nome: str, tipo: str) -> None:
        self._responder(200, (PAGINA / nome).read_bytes(), tipo)

    def _enderecos(self) -> set[str]:
        """De onde esta porta aceita pedido: o próprio computador, ou o nome dele na rede privada."""
        if self.server.celular:
            return {f"https://{self.server.acesso.nome}"} if self.server.acesso.nome else set()
        porta = self.server.server_address[1]
        return {f"http://127.0.0.1:{porta}", f"http://localhost:{porta}"}

    def _aparelho(self) -> dict | None:
        m = re.search(rf"(?:^|;\s*){COOKIE}=([\w-]+)", self.headers.get("Cookie", ""))
        return self.server.acesso.quem(m[1]) if m else None

    def _atender(self, rota) -> None:
        try:
            enderecos = self._enderecos()
            if self.headers.get("Host", "").lower() not in {e.partition("://")[2] for e in enderecos}:
                raise Recusa(403, "endereço não permitido")
            origem = self.headers.get("Origin")
            if origem is not None and origem not in enderecos:
                raise Recusa(403, "origem não permitida")
            self.aparelho = self._aparelho() if self.server.celular else None
            rota()
        except Recusa as exc:
            self._json({"erro": str(exc)}, exc.codigo)
        except (BrokenPipeError, ConnectionError):
            pass
        except Exception as exc:
            print(f"[cosmos:panel] {type(exc).__name__}: {exc}", file=sys.stderr)
            self._json({"erro": "o painel falhou ao ler o cérebro; veja o terminal"}, 500)

    def do_GET(self) -> None:
        self._atender(self._get)

    def do_POST(self) -> None:
        self._atender(self._post)

    def _get(self) -> None:
        url = urlsplit(self.path)
        if self.server.celular and not self.aparelho:
            if url.path not in ENTRADA:
                raise Recusa(401, "este aparelho não está autorizado")
            return self._arquivo(*ENTRADA[url.path])
        consulta = {k: v[0] for k, v in parse_qs(url.query).items()}
        leitor = self.server.leitor
        if url.path in ARQUIVOS:
            self._arquivo(*ARQUIVOS[url.path])
        elif url.path == "/api/estado":
            est = leitor.estado()
            igual = consulta.get("versao") == est["versao"]
            self._json({"versao": est["versao"], "igual": True} if igual
                       else {**est, "celular": self.server.celular})
        elif url.path == "/api/item":
            it = leitor.item(consulta.get("id", ""))
            if not it:
                raise Recusa(404, "este item não existe mais")
            self._json(it)
        elif url.path == "/api/busca":
            self._json(leitor.buscar(consulta.get("q", "")[:200]))
        elif url.path == "/api/saude":
            self._json(leitor.saude())
        elif url.path == "/api/copia":
            self._json(leitor.copia())
        elif url.path == "/api/aparelhos":
            self._so_no_computador()
            acesso = self.server.acesso
            self._json({"ligado": bool(acesso), "endereco": f"https://{acesso.nome}" if acesso else "",
                        "aparelhos": acesso.aparelhos() if acesso else []})
        else:
            raise Recusa(404, "página não encontrada")

    def _post(self) -> None:
        # Exigir JSON obriga outro site a pedir licença (preflight), que não damos.
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            raise Recusa(415, "o pedido precisa ser JSON")
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
            if not 0 <= tamanho <= MAX_TEXTO * 6:
                raise Recusa(413, "texto grande demais")
            dados = json.loads(self.rfile.read(tamanho) or b"{}")
        except ValueError:
            raise Recusa(400, "pedido inválido")
        if not isinstance(dados, dict):
            raise Recusa(400, "pedido inválido")

        if self.server.celular and not self.aparelho:
            if self.path != "/api/entrar":
                raise Recusa(401, "este aparelho não está autorizado")
            codigo = re.sub(r"\D", "", str(dados.get("codigo") or ""))
            return self._json({"entrou": True}, cookie=self._cookie(
                self.server.acesso.entrar(codigo, str(dados.get("nome") or ""))))

        if self.path == "/api/captura":
            self._json({"id": self.server.escritor.capturar(self._texto(dados))})
        elif self.path == "/api/tarefa":
            texto, prazo = self._texto(dados), dados.get("prazo", "")
            if not isinstance(prazo, str):
                raise Recusa(400, "pedido inválido")
            self._json({"id": self.server.escritor.criar_tarefa(texto, prazo)})
        elif self.path == "/api/cerebro":
            self.server.escritor.cerebro(str(dados.get("acao") or ""))
            self._json(self.server.leitor.copia())
        elif self.path == "/api/acao":
            pedido = {k: v for k, v in dados.items() if k not in ("id", "acao")}
            self._json({"recibo": self.server.escritor.agir(str(dados.get("id") or ""),
                                                            str(dados.get("acao") or ""), pedido)})
        elif self.path == "/api/desfazer":
            self.server.escritor.desfazer(dados.get("recibo"))
            self._json({"desfeito": True})
        elif self.path == "/api/sair" and self.aparelho:
            self.server.acesso.retirar(self.aparelho["id"])
            self._json({"saiu": True}, cookie=self._cookie("", 0))
        elif self.path == "/api/aparelhos":
            self._so_no_computador()
            if not self.server.acesso:
                raise Recusa(409, "o painel não está ligado para o celular")
            if dados.get("acao") == "codigo":
                self._json({"codigo": self.server.acesso.gerar_codigo()})
            elif dados.get("acao") == "retirar":
                self.server.acesso.retirar(str(dados.get("id") or ""))
                self._json({"retirado": True})
            else:
                raise Recusa(400, "pedido inválido")
        elif self.path == "/api/abrir":
            self._so_no_computador()
            path = self.server.leitor.caminho(str(dados.get("id") or ""))
            if not path:
                raise Recusa(404, "este item não existe mais")
            abrir_no_editor(path)
            self._json({"aberto": True})
        else:
            raise Recusa(404, "página não encontrada")

    @staticmethod
    def _cookie(chave: str, vale: int = SEM_USO) -> str:
        return f"{COOKIE}={chave}; Path=/; Max-Age={vale}; HttpOnly; Secure; SameSite=Lax"

    def _so_no_computador(self) -> None:
        if self.server.celular:
            raise Recusa(403, "isto só se faz no computador")

    @staticmethod
    def _texto(dados: dict) -> str:
        texto = str(dados.get("texto") or "").replace("\0", "").strip()
        if not texto:
            raise Recusa(400, "escreva algo para capturar")
        if len(texto) > MAX_TEXTO:
            raise Recusa(413, f"o limite é de {MAX_TEXTO} caracteres: guarde como arquivo")
        return texto


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # No Windows, reutilizar o endereço deixaria dois painéis na mesma porta.
    allow_reuse_address = os.name != "nt"

    def __init__(self, repo: Path, porta: int, acesso: Acesso | None = None, celular: bool = False,
                 escritor: Escritor | None = None):
        self.acesso, self.celular = acesso, celular
        self.leitor = Leitor(repo, sem_locais=celular)
        self.escritor = Escritor(self.leitor.repo, self.leitor, escritor and escritor.trava)
        super().__init__(("127.0.0.1", porta), Pedido)


def criar(repo: Path, porta: int | None, acesso: Acesso | None = None) -> Servidor:
    """Porta pedida é respeitada; sem pedido, usa a primeira livre a partir da padrão."""
    if porta is not None:
        return Servidor(repo, porta, acesso)
    for p in range(PORTA, PORTA + TENTATIVAS):
        try:
            return Servidor(repo, p, acesso)
        except OSError:
            continue
    return Servidor(repo, 0, acesso)


def montar(repo: Path, porta: int | None, celular: str | None) -> list[Servidor]:
    """O painel do computador e, só quando pedido, a porta do celular."""
    if celular is None:
        return [criar(repo, porta)]
    interna = gitops.pasta_interna(repo)
    if not interna:
        raise ValueError("esta pasta não tem histórico do Git")
    acesso = Acesso(interna / "cosmos-celular.json")
    if celular:
        acesso.nome = conferir_nome(celular)
    if not acesso.nome:
        raise ValueError("diga o nome deste computador na rede privada: --phone meu-pc.rede.ts.net. "
                         "No Claude Code, /celular mostra o passo a passo")
    computador = criar(repo, porta, acesso)
    try:
        return [computador, Servidor(repo, PORTA_CELULAR, acesso, celular=True, escritor=computador.escritor)]
    except OSError as exc:
        computador.server_close()
        raise ValueError(f"a porta {PORTA_CELULAR}, do celular, já está em uso ({exc}): "
                         "encerre o outro painel antes") from exc


def servir(repo: Path, porta: int | None = None, abrir: bool = True, celular: str | None = None) -> int:
    srv, *outros = montar(repo, porta, celular)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"Painel do Cosmos em {url}", flush=True)
    for outro in outros:
        print(f"No celular: https://{outro.acesso.nome}/ (a rede privada entrega em 127.0.0.1:{PORTA_CELULAR})\n"
              "Para autorizar um aparelho, abra Ajustes no painel deste computador.", flush=True)
        threading.Thread(target=outro.serve_forever, daemon=True).start()
    print("Ctrl+C encerra.", flush=True)
    if abrir:
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for s in (srv, *outros):
            s.server_close()
    return 0
