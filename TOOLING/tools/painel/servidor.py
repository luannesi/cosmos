"""
Servidor local do painel: biblioteca padrão do Python, sem instalar nada.

Escuta só em 127.0.0.1. Pedido com `Host` ou `Origin` de fora é recusado, porque
um site aberto no mesmo navegador consegue chamar portas locais. A página só
recebe identificadores: quem resolve o caminho do arquivo é o servidor.

Toda gravação passa pela CLI do cérebro (`escrita.py`): a página só escolhe entre
ações com nome, e nunca monta um comando.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .escrita import Escritor, Recusa, acervo
from .leitura import Leitor

PORTA = 5220
TENTATIVAS = 10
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

    def _responder(self, codigo: int, corpo: bytes, tipo: str) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", f"{tipo}; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(corpo)

    def _json(self, dados, codigo: int = 200) -> None:
        self._responder(codigo, json.dumps(dados, ensure_ascii=False).encode(), "application/json")

    def _atender(self, rota) -> None:
        try:
            porta = self.server.server_address[1]
            locais = {f"127.0.0.1:{porta}", f"localhost:{porta}"}
            if self.headers.get("Host", "") not in locais:
                raise Recusa(403, "endereço não permitido")
            origem = self.headers.get("Origin")
            if origem is not None and origem not in {f"http://{h}" for h in locais}:
                raise Recusa(403, "origem não permitida")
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
        consulta = {k: v[0] for k, v in parse_qs(url.query).items()}
        leitor = self.server.leitor
        if url.path in ARQUIVOS:
            nome, tipo = ARQUIVOS[url.path]
            self._responder(200, (PAGINA / nome).read_bytes(), tipo)
        elif url.path == "/api/estado":
            est = leitor.estado()
            igual = consulta.get("versao") == est["versao"]
            self._json({"versao": est["versao"], "igual": True} if igual else est)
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
        elif self.path == "/api/abrir":
            path = self.server.leitor.caminho(str(dados.get("id") or ""))
            if not path:
                raise Recusa(404, "este item não existe mais")
            abrir_no_editor(path)
            self._json({"aberto": True})
        else:
            raise Recusa(404, "página não encontrada")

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

    def __init__(self, repo: Path, porta: int):
        self.leitor = Leitor(repo)
        self.escritor = Escritor(self.leitor.repo, self.leitor)
        super().__init__(("127.0.0.1", porta), Pedido)


def criar(repo: Path, porta: int | None) -> Servidor:
    """Porta pedida é respeitada; sem pedido, usa a primeira livre a partir da padrão."""
    if porta is not None:
        return Servidor(repo, porta)
    for p in range(PORTA, PORTA + TENTATIVAS):
        try:
            return Servidor(repo, p)
        except OSError:
            continue
    return Servidor(repo, 0)


def servir(repo: Path, porta: int | None = None, abrir: bool = True) -> int:
    srv = criar(repo, porta)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"Painel do Cosmos em {url}\nCtrl+C encerra.", flush=True)
    if abrir:
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0
