"""
Registros datados de pessoas e hábitos (Acervo §7.3.2).

Ficam no corpo do arquivo, sob `## Registros`, um item de lista por registro e o
mais recente em cima, para a pessoa ler e corrigir em qualquer editor:

    ## Registros

    - 2026-03-02: caminhada na praia
    - 2026-02-28: feito
"""
from __future__ import annotations

import datetime as _dt
import re

from .repo import ErroCosmos

TITULO = "## Registros"
TIPOS = ("person", "habit")
_DATA = re.compile(r"^- (\d{4}-\d{2}-\d{2})\b")


def partir(corpo: str) -> tuple[str, list[str], str]:
    """Texto antes, registros (cada um com as suas linhas de continuação) e texto depois."""
    linhas = corpo.splitlines()
    if TITULO not in linhas:
        return corpo.rstrip(), [], ""
    i = linhas.index(TITULO)
    fim = next((n for n in range(i + 1, len(linhas)) if linhas[n].startswith(("# ", "## "))),
               len(linhas))
    blocos: list[list[str]] = []
    for linha in linhas[i + 1:fim]:
        if linha.startswith("- ") or not blocos:
            blocos.append([linha])
        else:
            blocos[-1].append(linha)
    registros = [b for bloco in blocos if (b := "\n".join(bloco).strip())]
    return "\n".join(linhas[:i]).rstrip(), registros, "\n".join(linhas[fim:]).strip()


def montar(antes: str, registros: list[str], depois: str) -> str:
    # Ordenação estável: no mesmo dia, vale a ordem em que estão.
    ordem = sorted(registros, key=_dia, reverse=True)
    secao = f"{TITULO}\n\n" + "\n".join(ordem) if ordem else ""
    return "\n\n".join(p for p in (antes.strip("\n"), secao, depois) if p)


def _dia(registro: str) -> str:
    m = _DATA.match(registro)
    return m.group(1) if m else ""


def dias(corpo: str) -> list[str]:
    """Dias com registro, sem repetição, do mais recente ao mais antigo."""
    return sorted({d for r in partir(corpo)[1] if (d := _dia(r))}, reverse=True)


def conferir_data(texto: str | None) -> str:
    hoje = _dt.date.today()
    if not texto:
        return hoje.isoformat()
    try:
        dia = _dt.date.fromisoformat(texto)
    except ValueError:
        raise ErroCosmos(f"data inválida: `{texto}`; use AAAA-MM-DD", "schema")
    # Um dia de folga: a máquina na nuvem está em outro fuso.
    if dia > hoje + _dt.timedelta(days=1):
        raise ErroCosmos(f"`{texto}` ainda não chegou: registro é do que já aconteceu", "semantic")
    return dia.isoformat()


def acrescentar(corpo: str, dia: str, texto: str) -> str:
    antes, registros, depois = partir(corpo)
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]
    novo = f"- {dia}: " + "\n  ".join(linhas)
    return corpo if novo in registros else montar(antes, [novo, *registros], depois)


def unir(base: list[str], nosso: list[str], deles: list[str]) -> list[str]:
    """Os registros dos dois lados, menos o que um deles apagou."""
    apagados = (set(base) - set(nosso)) | (set(base) - set(deles))
    return [r for r in dict.fromkeys([*nosso, *deles]) if r not in apagados]


def resumo(fm: dict, corpo: str, hoje: _dt.date | None = None) -> dict:
    """O que a lista e o painel mostram. Calculado na leitura, nunca gravado."""
    feitos = dias(corpo)
    ultimo = feitos[0] if feitos else ""
    if fm.get("type") == "person":
        return {"relationship": str(fm.get("relationship") or ""),
                "birthday": str(fm.get("birthday") or ""), "last_contact": ultimo}
    hoje = hoje or _dt.date.today()
    semana = (hoje - _dt.timedelta(days=hoje.weekday())).isoformat()
    mes = (hoje - _dt.timedelta(days=29)).isoformat()
    ate = hoje.isoformat()
    return {"times_per_week": meta(fm), "this_week": sum(semana <= d <= ate for d in feitos),
            "last_30_days": sum(mes <= d <= ate for d in feitos), "last": ultimo}


def meta(fm: dict) -> int:
    """Vezes por semana; um valor estragado à mão vale o padrão, e o validador acusa."""
    v = fm.get("times_per_week")
    return v if isinstance(v, int) and 1 <= v <= 7 else 7


def conferir_aniversario(texto: str) -> str:
    """`AAAA-MM-DD`, ou `MM-DD` quando o ano não se sabe."""
    if texto:
        try:
            _dt.date.fromisoformat(texto if len(texto) > 5 else f"2000-{texto}")
        except ValueError:
            raise ErroCosmos(f"aniversário inválido: `{texto}`; use AAAA-MM-DD ou MM-DD", "schema")
    return texto
