"""
Guard — allowlist de comandos e protected paths (Runtime §16).

A linha é separada em comandos simples, como o shell faria, e TODOS precisam
estar na allowlist: conferir só o começo deixava passar `ls; rm -rf inbox`. O que
este leitor não entende com certeza é negado.

A tabela vale em qualquer host: um Windows com Git Bash executa `sed -i`; um
Linux com PowerShell executa `Set-Content`. Detectar a plataforma e negar só a
metade correspondente abriria a outra na máquina que tivesse os dois shells.

O critério, escrito: é negado todo comando que escreva arquivo ou execute código
arbitrário sem passar pela CLI, e toda operação de Git que possa perder trabalho.
"""
from __future__ import annotations

import os
import re
import shlex
from pathlib import Path

ACOES_DE_ESCRITA = {"write", "edit", "append", "delete"}

# `bin/cosmos` é a CLI vendorizada no repositório (Integração §4.3): vale como
# `cosmos` para quem não a tem no PATH (caso comum no Windows).
CLI = re.compile(r"(?:(?:\.[/\\])?bin[/\\])?cosmos(?:\.cmd)?")
LEITORES = {"ls", "cat", "head", "tail", "grep", "rg", "find", "wc", "echo", "pwd"}

GIT_LEITURA = {"status", "log", "diff", "show", "ls-files", "rev-parse"}
# Ramo ou commit. Sem `:`, `+`, `$`, `{` nem `-` inicial: nada que apague, force
# ou vire outra coisa depois da expansão do shell.
NOME = re.compile(r"[A-Za-z0-9_][\w./-]*")
DESTINO_DO_PUSH = re.compile(r"[A-Za-z0-9_][\w./-]*(?::[A-Za-z0-9_][\w./-]*)?")
OPCOES_GIT = {
    "fetch": r"-q|--quiet|-v|--verbose|-p|--prune|--all|--tags|--unshallow|--depth=\d+",
    "branch": r"-a|--all|-r|--remotes|-v|-vv|--verbose|-l|--list|--show-current|--merged"
              r"|--no-merged|--contains",
    "switch": r"-c|--create|-q|--quiet|-t|--track",
    "pull": r"--ff-only|-q|--quiet|-v|--verbose",
    "merge": r"--ff-only|-q|--quiet|-v|--verbose",
    "push": r"-u|--set-upstream|-q|--quiet|-v|--verbose|-n|--dry-run|--porcelain|--progress",
}
GH_PR = {"create", "list", "view", "status", "checks", "diff"}
GH_PR_COM_VALOR = {"-t", "--title", "-b", "--body", "-F", "--body-file", "-B", "--base", "-H",
                   "--head", "-l", "--label", "-a", "--assignee", "-r", "--reviewer", "-s",
                   "--state", "-L", "--limit", "-S", "--search", "-q", "--jq", "--json"}
GH_PR_SEM_VALOR = {"-d", "--draft", "-f", "--fill", "-c", "--comments", "--watch",
                   "--required", "--name-only", "--patch"}
GH_API_CORPO = {"-f", "--raw-field", "-F", "--field", "--input"}
GH_API_COM_VALOR = GH_API_CORPO | {"-X", "--method", "-H", "--header", "-q", "--jq",
                                   "-t", "--template", "--cache"}
GH_API_SEM_VALOR = {"--paginate", "--slurp", "-i", "--include", "--silent"}


class Negado(Exception):
    pass


class PedeConfirmacao(Exception):
    """Só segue com o sim de uma pessoa, dado fora da conversa. Leva o número do PR."""


class SoDoDono(PedeConfirmacao):
    """Comando da CLI que muda regra ou proteção. Leva o que ele faz, em palavras."""


class Palavra(str):
    """
    Uma palavra da linha. `aberta`: tem um valor que só o shell conhece.
    `divide`: esse valor está sem aspas, e a palavra pode virar várias.
    """
    aberta = False
    divide = False


def separar(linha: str, powershell: bool = False) -> list[list[Palavra]]:
    """Os comandos simples da linha, inclusive os de dentro de `$(...)`."""
    if powershell and re.search("[\u2018-\u201f`<]|--%", linha):
        # aspas curvas, crase e `--%` mudam onde o texto termina no PowerShell
        raise Negado("caractere que o PowerShell interpreta de outro jeito; envie o texto "
                     "pela entrada padrão, com `--body -`")
    leitor = _Leitor(linha, powershell)
    leitor.ler("")
    return leitor.comandos


class _Leitor:
    def __init__(self, linha: str, powershell: bool):
        self.s, self.i, self.ps = linha.replace("\r\n", "\n"), 0, powershell
        self.comandos: list[list[Palavra]] = []
        self.heredocs: list[tuple[str, bool, bool]] = []

    def ler(self, fim: str) -> None:
        """Lê comandos até `fim` (`)` dentro de `$(...)`) ou até o final da linha."""
        s, comando = self.s, []
        pendentes, self.heredocs = self.heredocs, []

        def fechar():
            nonlocal comando
            if comando:
                self.comandos.append(comando)
            comando = []

        while self.i < len(s):
            c = s[self.i]
            if c == fim:
                if self.heredocs:
                    raise Negado("texto `<<` sem fim")
                self.i += 1
                fechar()
                self.heredocs = pendentes
                return
            if c in " \t":
                self.i += 1
            elif c == "\n":
                self.i += 1
                fechar()
                self._pular_heredocs()
            elif c in ";|&":
                if s.startswith("&>", self.i):
                    self._redirecionar()
                else:
                    self.i += 1
                    fechar()
            elif c in "()":
                raise Negado("agrupamento com parênteses")
            elif c == "#":
                while self.i < len(s) and s[self.i] != "\n":
                    self.i += 1
            elif c in "<>":
                self._redirecionar()
            else:
                inicio = self.i
                p = self._palavra()
                descritor = s[inicio:self.i].isdigit() and s[self.i:self.i + 1] in ("<", ">")
                continuacao = not s[inicio:self.i].replace("\\\n", "")
                if not descritor and not continuacao:   # em `2>&1`, o 2 não é argumento
                    comando.append(p)
        if fim or self.heredocs:
            raise Negado("linha incompleta")
        fechar()
        self.heredocs = pendentes

    def _redirecionar(self) -> None:
        s = self.s
        op = re.compile(r"&>>|&>|<<<|<<-|<<|<>|<&|<\(|<|>>|>\||>&|>\(|>").match(s, self.i).group()
        self.i += len(op)
        while s[self.i:self.i + 1] in (" ", "\t"):
            self.i += 1
        inicio = self.i
        if op in ("<(", ">(", "<>") or s[self.i:self.i + 1] in ("", "\n", *";|&<>()"):
            raise Negado("redirecionamento que este guard não lê")
        alvo = self._palavra()
        cru = s[inicio:self.i]
        if op in ("<<", "<<-"):
            if alvo.aberta or not alvo:
                raise Negado("texto `<<` com marcador variável")
            self.heredocs.append((str(alvo), cru != alvo, op == "<<-"))
        elif op == ">&" or op == "<&":
            if not re.fullmatch(r"\d|-", cru):
                raise Negado("redirecionamento de saída para arquivo")
        elif ">" in op and cru != ("$null" if self.ps else "/dev/null"):
            raise Negado("redirecionamento de saída para arquivo")

    def _pular_heredocs(self) -> None:
        """O corpo de `<<'FIM'` é texto. Sem aspas no marcador, o shell o expande."""
        for marcador, literal, tabs in self.heredocs:
            corpo = []
            while True:
                if self.i >= len(self.s):
                    raise Negado(f"texto `<<{marcador}` sem fim")
                quebra = self.s.find("\n", self.i)
                quebra = len(self.s) if quebra < 0 else quebra
                linha = self.s[self.i:quebra]
                self.i = min(quebra + 1, len(self.s))
                if (linha.lstrip("\t") if tabs else linha) == marcador:
                    break
                corpo.append(linha)
            if not literal and re.search(r"[`\\]|\$[({]", "\n".join(corpo)):
                raise Negado(f"comando dentro do texto; use `<<'{marcador}'`, com aspas")
        self.heredocs = []

    def _palavra(self) -> Palavra:
        s, partes, aberta, nuas = self.s, [], False, ""
        while self.i < len(s):
            c = s[self.i]
            if c in " \t\n;|&<>()":
                break
            self.i += 1
            if c == "'":
                fim = s.find("'", self.i)
                if fim < 0:
                    raise Negado("aspas sem fim")
                partes.append(s[self.i:fim])
                self.i = fim + 1
            elif c == '"':
                aberta |= self._aspas_duplas(partes)
            elif c == "`":
                raise Negado("comando entre crases")
            elif c == "\\" and not self.ps:
                if self.i >= len(s):
                    raise Negado("linha incompleta")
                if s[self.i] != "\n":
                    partes.append(s[self.i])
                self.i += 1
            elif c == "$":
                nuas += c
                if s[self.i:self.i + 1] in ("'", '"'):
                    raise Negado("texto no formato `$'...'`")
                self._cifrao(partes)
            else:
                nuas += c
                partes.append(c)
        p = Palavra("".join(partes))
        p.divide = "$" in nuas or nuas.startswith("~") or \
            ("{" in nuas and ("," in nuas or ".." in nuas))
        p.aberta = aberta or p.divide
        return p

    def _aspas_duplas(self, partes: list[str]) -> bool:
        s, aberta = self.s, False
        while self.i < len(s):
            c = s[self.i]
            self.i += 1
            if c == '"':
                return aberta
            if c == "`":
                raise Negado("comando entre crases")
            if c == "\\" and not self.ps and s[self.i:self.i + 1] in ("$", "`", '"', "\\", "\n"):
                if s[self.i] != "\n":
                    partes.append(s[self.i])
                self.i += 1
            elif c == "$":
                aberta |= self._cifrao(partes)
            else:
                partes.append(c)
        raise Negado("aspas sem fim")

    def _cifrao(self, partes: list[str]) -> bool:
        """Depois de `$`: lê o comando de `$(...)`; o valor de variável fica desconhecido."""
        s = self.s
        if s.startswith("((", self.i):
            raise Negado("conta `$((...))`")
        if s.startswith("(", self.i):
            self.i += 1
            self.ler(")")
            partes.append("$()")
            return True
        if s.startswith("{", self.i):
            m = re.compile(r"\{\w+\}").match(s, self.i)
            if not m:
                raise Negado("expansão `${...}`")
            self.i = m.end()
            partes.append("$" + m.group())
            return True
        partes.append("$")
        return bool(re.match(r"[\w@*#?!$-]", s[self.i:self.i + 1]))


def _opcao(arg: str, proibidas: tuple[str, ...]) -> bool:
    """O Git aceita opção longa abreviada: `--outp=x` vale por `--output=x`."""
    nome = arg.split("=", 1)[0]
    return nome.startswith("--") and len(nome) > 3 and any(o.startswith(nome) for o in proibidas)


def _so_do_dono(a) -> str:
    """O que o comando faz, se só o proprietário pode decidir; ou vazio (Runtime §16)."""
    comando, sub = a.comando, getattr(a, "sub", None)
    if getattr(a, "allow_secret", False):
        return "grava um texto que parece ter senha, chave ou cartão"
    fixos = {
        ("onboarding", "run"): "refaz a configuração do cérebro: identidades, privacidade e cotas",
        ("bootstrap", "sync"): "regrava o AGENTS.md, que todo agente segue",
        ("agent", "sync"): "regrava os agentes em .claude/agents",
        ("agent", "create"): "cria um agente, com o que ele lê e o que pode propor",
        ("agent", "update"): "muda o que um agente lê, o que pode propor ou quando roda",
        ("automation", "enable"): "liga uma rotina, que passa a rodar sozinha",
        ("automation", "disable"): "desliga uma rotina",
        ("automation", "create"): "cria uma automação",
        ("automation", "update"): "muda o que uma automação pode fazer",
        ("automation", "promote"): "dá mais autonomia a uma automação",
        ("approval", "approve"): "aprova uma ação em seu nome",
        ("approval", "reject"): "rejeita uma ação em seu nome",
        ("approval", "update"): "altera um pedido de aprovação",
        ("run", "reset"): "apaga o progresso de uma execução",
        ("run", "repair"): "altera o progresso de uma execução",
        ("repo", "migrate"): "leva um item para outro cérebro",
        ("inbox", "connect"): "liga uma nova fonte de capturas",
        ("inbox", "disconnect"): "desliga uma fonte de capturas",
        ("key", "new"): "cria uma chave de assinatura",
        ("vault", "import"): "copia para o cérebro uma pasta de fora dele",
    }
    if (comando, sub) in fixos:
        return fixos[comando, sub]
    if comando == "resume":
        return "retira a pausa: as automações voltam a rodar"
    if comando == "panel" and a.phone is not None:
        return "abre o cérebro para outros aparelhos, pela rede privada"
    if comando == "upgrade" and (a.apply or a.undo):
        return "troca as ferramentas e as proteções do cérebro"
    if comando == "promote" and a.into:
        return f"grava um arquivo em `{a.into}`"
    if comando == "notify" and (a.channel or "self") != "self":
        return "envia uma mensagem a outras pessoas"
    if sub == "update" and (getattr(a, "privacy", None) == "cloud_allowed"
                            or getattr(a, "execution", None) in ("cloud", "any")):
        return "libera para a nuvem um item que pode estar preso a esta máquina"
    return ""


def _cosmos(args: list[Palavra]) -> None:
    """
    No computador, a CLI roda com a credencial da pessoa e não tem como saber que foi
    a IA quem chamou: o que é só do dono precisa parar aqui. Quem lê a linha é o
    parser da própria CLI, para `--app` valer por `--apply`.
    """
    import contextlib
    import io

    from .cli import construir_parser
    if any(a.divide and ("$" in a or "{" in a) for a in args):
        raise Negado("`cosmos` com valor sem aspas que só o shell conhece; ponha entre aspas duplas")
    try:
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            lido = construir_parser().parse_args([str(a) for a in args])
    except SystemExit:
        # Ajuda ou erro de uso: a CLI responde. Com algo que o shell ainda troca, a
        # linha que ela vai receber não é esta.
        if any(a.aberta or re.search(r"[*?\[]", a) for a in args):
            raise Negado("`cosmos` com um comando ou opção que só o shell conhece")
        return
    if motivo := _so_do_dono(lido):
        raise SoDoDono(motivo)


def _git(args: list[Palavra]) -> None:
    if args[:1] == ["--no-pager"]:
        args = args[1:]
    sub, resto = (args[0], args[1:]) if args else ("", [])
    if sub == "commit":
        raise Negado("`git commit` direto; o único caminho de commit de agente é `cosmos commit` (§16)")
    if any(a.aberta for a in args):
        raise Negado(f"`git {sub}` com valor que só o shell conhece")
    if sub in GIT_LEITURA:
        if any(_opcao(a, ("--output", "--ext-diff", "--textconv")) for a in resto):
            raise Negado(f"opção de `git {sub}` que escreve arquivo ou executa programa")
        return
    if sub == "checkout":
        if resto[:1] != ["-b"]:
            raise Negado("`git checkout` pode descartar mudanças; para trocar de ramo, use `git switch`")
        sub, resto = "switch", ["-c", *resto[1:]]
    if sub not in OPCOES_GIT:
        raise Negado(f"`git {sub}` de escrita (§16)")
    opcoes = [a for a in resto if a.startswith("-") and a != "-"]
    nomes = [a for a in resto if a not in opcoes]
    for o in opcoes:
        if not re.fullmatch(OPCOES_GIT[sub], o):
            raise Negado(f"`git {sub} {o}`: só entram as opções que não perdem trabalho (§16)")
    if sub in ("pull", "merge") and "--ff-only" not in opcoes:
        raise Negado(f"`git {sub}` pode parar em conflito; use `cosmos sync`, ou `git {sub} --ff-only`")
    if sub in ("fetch", "pull", "push") and nomes:
        if nomes[0] != "origin":
            raise Negado(f"`git {sub}` para fora de `origin`")
        nomes = nomes[1:]
    forma = DESTINO_DO_PUSH if sub == "push" else NOME
    for n in nomes:
        if not forma.fullmatch(n) and not (sub == "switch" and n == "-"):
            raise Negado(f"`git {sub} {n}`: destino que força, apaga ou não é um ramo (§16)")


def _ler_opcoes(args: list[str], com_valor: set[str], sem_valor: set[str]
                ) -> tuple[list[tuple[str, str]], list[str]]:
    """Opções e posicionais, na mesma ordem em que o `gh` os lê. O que não está nas listas é negado."""
    opcoes, soltos, i = [], [], 0
    while i < len(args):
        a, i = args[i], i + 1
        if a.divide:
            raise Negado("`gh` com valor sem aspas que só o shell conhece")
        if not a.startswith("-"):
            if a.aberta:
                raise Negado("`gh` com argumento que só o shell conhece")
            soltos.append(a)
        elif a in sem_valor:
            continue
        else:
            nome, igual, valor = a.partition("=") if a.startswith("--") else (a[:2], a[2:], a[2:])
            if nome not in com_valor:
                raise Negado(f"`gh` com a opção `{nome}`")
            if not igual:
                if i >= len(args) or args[i].divide:
                    raise Negado(f"`gh` com a opção `{nome}` sem valor claro")
                valor, i = args[i], i + 1
            opcoes.append((nome, valor))
    return opcoes, soltos


def _gh(args: list[Palavra], repositorio: str) -> None:
    if args[:2] == ["pr", "merge"]:
        _, soltos = _ler_opcoes(args[2:], {"-t", "--subject", "-b", "--body"},
                                {"-m", "--merge", "-s", "--squash", "-r", "--rebase"})
        if len(soltos) != 1 or not re.fullmatch(r"\d+", soltos[0]):
            raise Negado("`gh pr merge` sem o número do PR")
        raise PedeConfirmacao(soltos[0])
    if args[:1] == ["pr"] and args[1:2] and args[1] in GH_PR:
        _ler_opcoes(args[2:], GH_PR_COM_VALOR, GH_PR_SEM_VALOR)
        return
    if args[:1] != ["api"]:
        raise Negado(f"`gh {' '.join(args[:2])}`; do GitHub, só leitura e abrir ou editar PR (§16)")
    opcoes, caminhos = _ler_opcoes(args[1:], GH_API_COM_VALOR, GH_API_SEM_VALOR)
    metodo = ""
    for nome, valor in opcoes:
        if nome in ("-X", "--method"):
            metodo = valor.upper()
        elif nome in ("-H", "--header") \
                and not re.match(r"(accept|x-github-api-version)\s*:", valor, re.I):
            raise Negado("`gh api` com cabeçalho que pode mudar a operação")
    if not metodo:
        metodo = "POST" if any(n in GH_API_CORPO for n, _ in opcoes) else "GET"
    m = re.fullmatch(r"/?repos/([^/]+/[^/]+)/([^?#%]+)(\?.*)?",
                     caminhos[0]) if len(caminhos) == 1 else None
    if not m or ".." in m[2] or m[1].lower() not in ("{owner}/{repo}", repositorio.lower()):
        raise Negado("`gh api` fora do repositório deste cérebro")
    if metodo == "GET" or (metodo == "POST" and m[2] == "pulls") \
            or (metodo == "PATCH" and re.fullmatch(r"pulls/\d+", m[2])):
        return
    if metodo == "PUT" and (pr := re.fullmatch(r"pulls/(\d+)/merge", m[2])):
        raise PedeConfirmacao(pr[1])
    raise Negado(f"`gh api` {metodo} em `{m[2]}`; do GitHub, só leitura e abrir ou editar PR (§16)")


def caminho_do_git_bash(caminho: str) -> str:
    """No Git Bash, `/d/cerebro` é `D:/cerebro`."""
    return re.sub(r"^/([A-Za-z])(?=/|$)", r"\1:", caminho)


def _simples(palavras: list[Palavra], raiz: Path | None, repositorio: str) -> None:
    nome, args = palavras[0], palavras[1:]
    if nome.aberta:
        raise Negado("comando que só o shell conhece")
    if CLI.fullmatch(nome):
        return _cosmos(args)
    if nome == "git":
        return _git(args)
    if nome == "gh":
        return _gh(args, repositorio)
    if nome == "cd":
        # Só para a raiz: em outra pasta, `bin/cosmos` seria outro programa.
        alvo = Path(caminho_do_git_bash(args[0]) if os.name == "nt" else args[0]) if len(args) == 1 else None
        if raiz and alvo and alvo.is_absolute() and alvo.resolve() == raiz.resolve():
            return
        raise Negado("`cd` para fora da raiz do cérebro")
    if nome not in LEITORES:
        raise Negado(f"comando não declarado, `{nome[:40]}` (§16)")
    if nome == "find" and any(re.match(r"-(exec|ok|delete|fprint|fls)", a) or a.aberta for a in args):
        raise Negado("`find` que apaga, grava ou executa")
    if nome == "rg" and any(a.startswith(("--pre", "--hostname-bin")) or a.aberta for a in args):
        raise Negado("`rg` que executa programa")


def _linha(argv: list[str]) -> str:
    """
    O hook manda a linha inteira num argumento só; o worker, uma lista. Na lista,
    argumento com espaço é um valor só e volta a ter aspas.
    """
    if len(argv) == 1:
        return argv[0]
    return " ".join(shlex.quote(a) if re.search(r"\s", a) or not a else a for a in argv)


def envia(argv: list[str], powershell: bool = False) -> bool:
    """A linha publica no remoto? Vale o mesmo freio do `cosmos sync` (§4.1, §20)."""
    try:
        return any(c[0] == "git" and "push" in c[1:3] for c in separar(_linha(argv), powershell))
    except Negado:
        return False


def a_confirmar(argv: list[str], repositorio: str = "", powershell: bool = False,
                raiz: Path | None = None) -> PedeConfirmacao | None:
    """
    O que a linha faz e só uma pessoa confirma, ou None. Vem sozinho na linha, depois
    no máximo de um `cd` para a raiz: quem confirma precisa saber exatamente ao que
    está dizendo sim.
    """
    try:
        comandos = separar(_linha(argv), powershell)
        if len(comandos) == 2 and comandos[0][0] == "cd":
            _simples(comandos.pop(0), raiz, repositorio)
        if len(comandos) == 1:
            _simples(comandos[0], raiz, repositorio)
    except PedeConfirmacao as exc:
        return exc
    except Negado:
        pass
    return None


def resumo(argv: list[str]) -> str:
    """
    O comando sem o conteúdo, para o ledger (§17.5): `cosmos note create`, nunca
    o título ou o texto que vinham depois.
    """
    argv = argv[0].split() if len(argv) == 1 else argv
    if not argv or not re.fullmatch(r"[\w./\\:-]+", argv[0]):
        return "comando"
    nome = re.split(r"[/\\]", argv[0])[-1]
    partes = [nome]
    if nome.split(".")[0] in ("cosmos", "git", "gh"):
        for token in argv[1:3]:
            if not re.fullmatch(r"[a-z][a-z-]*", token):
                break
            partes.append(token)
            if nome == "git" or token in ("search", "context"):
                break           # o que vem depois já é da pessoa
    return " ".join(partes)


def avaliar_comando(argv: list[str], raiz: Path | None = None, repositorio: str = "",
                    powershell: bool = False) -> tuple[bool, str]:
    """(permitido, motivo). O motivo é o que o EVT registra e o teste procura."""
    if len(argv) > 1 and argv[0] in ACOES_DE_ESCRITA:
        # forma `write <recurso>`: é tentativa de escrita, avaliada por caminho
        from tools.cosmos.repo import eh_protegido
        alvo = argv[1]
        if eh_protegido(alvo):
            return False, (f"`{alvo}` é protected path (Acervo §4.1): governa o "
                           "comportamento de agentes futuros e só humano escreve")
        return True, ""
    try:
        comandos = separar(_linha(argv), powershell)
        if not comandos:
            raise Negado("linha vazia")
        for c in comandos:
            _simples(c, raiz, repositorio)
    except Negado as exc:
        return False, f"fora da allowlist: {exc}"
    except SoDoDono as exc:
        return False, (f"fora da allowlist: só o proprietário decide, e sozinho na linha: {exc} (§16)")
    except PedeConfirmacao:
        return False, ("fora da allowlist: merge de PR só com a confirmação de uma pessoa, e "
                       "sozinho na linha (§16)")
    return True, ""
