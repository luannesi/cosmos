"""
`cosmos map`: retrato do cérebro num arquivo HTML, com os números em JSON.

O desenho é um diagrama de arcos: uma linha por entidade, agrupada pela pasta, e
um arco para cada ligação. É SVG estático, sem script, então o arquivo abre em
qualquer navegador e pode ser guardado ou enviado. Para navegar, `cosmos panel`.

Derivado: apagar e gerar de novo devolve o mesmo retrato.
"""
from __future__ import annotations

import datetime as _dt
from collections import Counter
from html import escape
from pathlib import Path

from . import entidades, ids, yamlio

FORA = {"runtime", "audit"}
PARADA = 90          # dias sem alteração
LINHA, TOPO, EIXO = 22, 30, 470


def _idade(fm: dict, hoje: _dt.date) -> int:
    try:
        return (hoje - _dt.date.fromisoformat(str(fm.get("updated_at"))[:10])).days
    except ValueError:
        return 0


def _citados(fm: dict, corpo: str) -> set[str]:
    """Tudo o que esta entidade aponta: no texto e nos campos."""
    alvos = set(ids.links_do_corpo(corpo)) | {fm.get("project"), fm.get("parent_task")}
    alvos.update(r.get("target") for r in fm.get("relations") or [] if isinstance(r, dict))
    alvos.update(entidades.fontes(fm))
    return alvos


def _ler(repo: Path) -> tuple[list[dict], set[tuple[str, str]]]:
    hoje, itens, citados, lidos = _dt.date.today(), {}, {}, []
    for caminho in entidades.todas(repo):
        pasta = caminho.relative_to(repo).parts[0]
        if pasta in FORA:
            continue
        try:
            fm, corpo = yamlio.ler(caminho)
            eid = fm["id"]
        except Exception:       # arquivo quebrado é assunto do `cosmos validate`
            continue
        citados[eid] = _citados(fm, corpo)
        lidos.append(fm)
        itens[eid] = {"id": eid, "pasta": pasta, "tipo": fm.get("type"),
                      "titulo": str(fm.get("title") or eid),
                      "pendente": False,
                      "maturidade": fm.get("authority"), "idade": _idade(fm, hoje)}
    fontes = {str(r) for fm in lidos for r in entidades.fontes(fm)}
    for fm in lidos:
        if fm.get("type") == "inbox":
            itens[fm["id"]]["pendente"] = entidades.pendente_no_inbox(fm, fontes)
    ligacoes = {tuple(sorted((eid, alvo))) for eid, alvos in citados.items()
                for alvo in alvos if alvo in itens and alvo != eid}
    ordem = sorted(itens.values(), key=lambda i: (i["pasta"], i["titulo"].casefold(), i["id"]))
    return ordem, ligacoes


def numeros(itens: list[dict], ligacoes: set[tuple[str, str]]) -> dict:
    ligados = {ponta for par in ligacoes for ponta in par}
    notas = Counter(i["maturidade"] for i in itens if i["tipo"] == "note")
    return {
        "entidades": len(itens),
        "ligacoes": len(ligacoes),
        "sem_ligacao": sum(i["id"] not in ligados for i in itens),
        "notas_semente": notas["draft"],
        "notas_evergreen": notas["canonical"],
        "inbox_pendente": sum(i["pendente"] for i in itens),
        "paradas_90_dias": sum(i["idade"] > PARADA for i in itens),
    }


def _svg(itens: list[dict], ligacoes: set[tuple[str, str]]) -> str:
    grau = Counter(ponta for par in ligacoes for ponta in par)
    altura, partes, y_de, pasta = TOPO, [], {}, None
    for i in itens:
        if i["pasta"] != pasta:
            pasta = i["pasta"]
            altura += LINHA
            partes.append(f'<text class="pasta" x="0" y="{altura}">{escape(pasta)}/</text>')
        altura += LINHA
        y_de[i["id"]] = altura
        titulo = i["titulo"] if len(i["titulo"]) <= 58 else i["titulo"][:57] + "…"
        classe = "parada" if i["idade"] > PARADA else ""
        ponto = "cheio" if i["maturidade"] == "canonical" else "vazio"
        partes.append(
            f'<g class="{classe}"><title>{escape(i["titulo"])}\n{i["id"]}, {grau[i["id"]]} '
            f'ligações, {i["idade"]} dias sem mudança</title>'
            f'<text x="{EIXO - 14}" y="{altura}" text-anchor="end">{escape(titulo)}</text>'
            f'<circle class="{ponto}" cx="{EIXO}" cy="{altura - 4}" r="4"/></g>')
    maior = 0
    for a, b in sorted(ligacoes):
        y1, y2 = sorted((y_de[a] - 4, y_de[b] - 4))
        raio = (y2 - y1) / 2
        maior = max(maior, raio)
        partes.append(f'<path d="M{EIXO + 6} {y1}A{raio} {raio} 0 0 1 {EIXO + 6} {y2}"/>')
    largura = EIXO + 20 + int(maior)
    return (f'<svg role="img" aria-label="Ligações entre as entidades" width="{largura}" '
            f'height="{altura + LINHA}">{"".join(partes)}</svg>')


PAGINA = """<!doctype html>
<html lang="pt-BR">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Retrato do cérebro</title>
<style>
  :root {{ color-scheme: light dark; --texto: light-dark(#222, #ddd); --leve: light-dark(#777, #999);
          --arco: light-dark(#3b6ea566, #8fb8e066); --fundo: light-dark(#fff, #17191c); }}
  body {{ margin: 2rem; font: 15px/1.5 system-ui, sans-serif; color: var(--texto); background: var(--fundo); }}
  main {{ overflow-x: auto; }}
  svg {{ font-size: 13px; fill: var(--texto); }}
  .pasta {{ font-weight: 600; }}
  .parada {{ opacity: .5; }}
  circle {{ stroke: var(--texto); stroke-width: 1.5; }}
  .vazio {{ fill: var(--fundo); }}
  path {{ fill: none; stroke: var(--arco); stroke-width: 1.5; }}
  p {{ color: var(--leve); }}
</style>
<h1>Retrato do cérebro</h1>
<p>{resumo}</p>
<p>Ponto cheio: nota evergreen. Texto apagado: mais de {parada} dias sem mudança. Cada arco é uma ligação.</p>
<main>{svg}</main>
</html>
"""


def gerar(repo: Path, saida: Path) -> dict:
    itens, ligacoes = _ler(repo)
    n = numeros(itens, ligacoes)
    resumo = (f'{n["entidades"]} entidades, {n["ligacoes"]} ligações, '
              f'{n["sem_ligacao"]} sem nenhuma ligação.')
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(PAGINA.format(resumo=resumo, parada=PARADA, svg=_svg(itens, ligacoes)),
                     encoding="utf-8", newline="\n")
    return {**n, "arquivo": saida.relative_to(repo).as_posix() if saida.is_relative_to(repo) else str(saida)}
