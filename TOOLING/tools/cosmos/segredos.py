"""
Senha, chave e número de cartão num texto que vai para o histórico (Acervo §17.7).

O histórico do Git não esquece: apagar depois não tira. Aqui se reconhece o que tem
forma de segredo, e o aviso nunca repete o valor.
"""
from __future__ import annotations

import re

_CAMPO = re.compile(
    r"(?<![\w-])(?:senha|password|passwd|passcode|pin|token|secret|segredo|api[ _-]?key|chave de (?:api|acesso))\b"
    r"(?:\s+(?:do|da|de|dos|das|no|na)\s+[\w-]+){0,2}\s*(?:[:=]|\bé\b)\s*[\"'`]?(\S+)", re.I)
_NAO_E_VALOR = re.compile(r"https?://|\[\[|<|[A-Z]{2,4}-\d{8}-|\d{4}-\d\d-\d\d|\d\d/\d\d")
_FORMAS = [
    ("chave privada", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("chave de acesso", re.compile(
        r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|glpat-[\w-]{20,}|(?:AKIA|ASIA)[0-9A-Z]{16}"
        r"|AIza[\w-]{35}|sk-[\w-]{20,}|xox[abeprs]-[\w-]{10,}|eyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]+)")),
    ("senha num endereço", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/@]+@", re.I)),
]
_CARTAO = re.compile(r"(?<![\d.-])(?:[4-6]\d{3}|2[2-7]\d\d)(?:[ -]?\d{4}){3}(?![\d-])"
                     r"|(?<![\d.-])3[47]\d\d[ -]?\d{6}[ -]?\d{5}(?![\d-])")


def _luhn(numero: str) -> bool:
    soma = 0
    for i, c in enumerate(reversed([int(x) for x in numero if x.isdigit()])):
        soma += c if i % 2 == 0 else sum(divmod(c * 2, 10))
    return soma % 10 == 0


def _forte(valor: str) -> bool:
    """Tem cara de senha, e não de palavra: `senha: ver no gerenciador` é um lembrete."""
    valor = valor.rstrip(".,;:?)\"'`*")
    return (len(valor) >= 4 and not _NAO_E_VALOR.match(valor) and re.search(r"[^\W_]", valor) is not None
            and re.search(r"[\d@#$%&!+=^~]", valor) is not None)


def _trechos(linha: str):
    """(tipo, início, fim) do que parece segredo nesta linha."""
    for tipo, forma in _FORMAS:
        for m in forma.finditer(linha):
            yield tipo, m.start(), m.end()
    for m in _CAMPO.finditer(linha):
        if _forte(m[1]):
            yield "senha", m.start(1), m.end(1)
    for m in _CARTAO.finditer(linha):
        if _luhn(m[0]):
            yield "número de cartão", m.start(), m.end()


def tipo(linha: str) -> str:
    return next((t for t, _, _ in _trechos(linha)), "")


def mascarar(texto: str) -> tuple[str, int]:
    """O texto sem os valores, e quantas linhas mudaram. Serve ao que chega sem ninguém para perguntar."""
    linhas, n = texto.split("\n"), 0
    for i, linha in enumerate(linhas):
        if linha.startswith("-----BEGIN ") and tipo(linha):
            fim = next((j for j in range(i, len(linhas)) if linhas[j].startswith("-----END ")), len(linhas) - 1)
            linhas[i:fim + 1] = ["[removido: chave privada]"] + [""] * (fim - i)
            n += 1
            continue
        achados = sorted(_trechos(linha), key=lambda t: t[1], reverse=True)
        limite = len(linha)
        for t, a, b in achados:
            if b <= limite:
                linha, limite = f"{linha[:a]}[removido: {t}]{linha[b:]}", a
        if achados:
            linhas[i], n = linha, n + 1
    return "\n".join(linhas), n
