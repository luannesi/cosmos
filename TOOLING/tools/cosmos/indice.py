"""
Índice derivado e busca (Acervo §15, §19).

Contrato de reconstrução: `index rebuild` regenera tudo a partir dos arquivos, e
a mesma consulta devolve o mesmo conjunto antes e depois. Disto segue a regra que
sustenta a escolha de Markdown em Git como fonte: NENHUM dado existe apenas no
índice. Um índice não reconstruível é um banco primário disfarçado.

BM25 é baseline obrigatória; vetor é opcional e não entra aqui.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from pathlib import Path

from . import anexos, areas, campos, entidades, ids, yamlio
from .repo import ErroCosmos

PALAVRA = re.compile(r"\w+", re.UNICODE)


class _SemAcento(dict):
    def __missing__(self, c: int):
        self[c] = None if unicodedata.combining(chr(c)) else c
        return self[c]


_sem_acento = _SemAcento()


def normalizar(texto: str) -> list[str]:
    texto = texto.lower()
    if not texto.isascii():
        texto = unicodedata.normalize("NFKD", texto).translate(_sem_acento)
    return PALAVRA.findall(texto)


# ------------------------------------------------------------- erro de digitação

def _a_um_erro(a: str, b: str) -> bool:
    """Uma letra a mais, a menos, trocada, ou duas vizinhas fora de ordem."""
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    if len(a) != len(b):
        return a[i:] == b[i + 1:]
    return a[i + 1:] == b[i + 1:] or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])


def _distancia(a: str, b: str, maximo: int) -> int:
    """Erros entre duas palavras, contando a troca de vizinhas como um. Passou do máximo, para."""
    antes2, antes = [], list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        linha = [i]
        for j, cb in enumerate(b, 1):
            v = min(antes[j] + 1, linha[-1] + 1, antes[j - 1] + (ca != cb))
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                v = min(v, antes2[j - 2] + 1)
            linha.append(v)
        if min(linha) > maximo:
            return maximo + 1
        antes2, antes = antes, linha
    return antes[-1]


def parecidas(termo: str, palavras) -> list[str]:
    """
    O que a pessoa quis escrever: as palavras do cérebro mais próximas. Até três letras não
    dá para adivinhar; a partir de oito, valem dois erros. Número não se corrige.
    """
    if len(termo) < 4 or any(c.isdigit() for c in termo):
        return []
    perto = [p for p in palavras if abs(len(p) - len(termo)) <= 1 and p != termo and _a_um_erro(termo, p)]
    if not perto and len(termo) >= 8:
        letras = set(termo)
        perto = [p for p in palavras if abs(len(p) - len(termo)) <= 2 and len(letras ^ set(p)) <= 4
                 and _distancia(termo, p, 2) <= 2]
    # Letra dobrada, esquecida ou fora de ordem é o engano mais comum: `corida` é corrida, não comida.
    mesmas = [p for p in perto if set(p) == set(termo)]
    return sorted(mesmas or perto)[:5]


def construir(repo: Path) -> dict:
    docs, itens, mapa = {}, [], areas.mapa(repo)
    for path in entidades.todas(repo):
        try:
            fm, corpo = yamlio.ler(path)
        except Exception:
            continue
        itens.append((fm, corpo))
        texto = " ".join([str(fm.get("title", "")), corpo,
                          " ".join(str(v) for v in fm.values() if isinstance(v, str))])
        docs[fm.get("id") or ids.id_do_nome(path.name)] = {
            "tokens": normalizar(texto),
            "path": path.relative_to(repo).as_posix(),
            "title": fm.get("title", ""),
            "type": fm.get("type", ""),
            "privacy": fm.get("privacy", "cloud_allowed"),
            "authority": fm.get("authority", "active"),
            "valid_from": str(fm.get("valid_from") or ""),
            "valid_to": str(fm.get("valid_to") or ""),
            "created": str(fm.get("created_at") or "")[:10], "updated": str(fm.get("updated_at") or fm.get("created_at") or "")[:10],
            "areas": mapa.de(fm),
        }
    for rel in anexos.soltos(repo, itens):      # sem registro, ao menos o nome é achado
        nome = rel.rsplit("/", 1)[-1]
        docs[rel] = {"tokens": normalizar(nome), "path": rel, "title": nome, "type": "file",
                     "privacy": "", "authority": "", "valid_from": "", "valid_to": "",
                     "created": "", "updated": "", "areas": []}
    return docs


def arestas(repo: Path) -> list[dict]:
    """As ligações como estão nos arquivos agora."""
    saida = []
    for path in entidades.todas(repo):
        try:
            fm, corpo = yamlio.ler(path)
        except Exception:
            continue
        for alvo in ids.links_do_corpo(corpo):
            saida.append({"from": fm.get("id"), "predicate": "links_to", "to": alvo})
        for r in fm.get("relations") or []:
            if isinstance(r, dict) and r.get("target"):
                saida.append({"from": fm.get("id"), "predicate": r.get("predicate"),
                              "to": r.get("target")})
        if fm.get("project"):
            saida.append({"from": fm.get("id"), "predicate": "belongs_to", "to": fm["project"]})
    return sorted(saida, key=lambda a: json.dumps(a, sort_keys=True))


def gravar(repo: Path, docs: dict) -> None:
    idx = repo / "indexes"
    idx.mkdir(parents=True, exist_ok=True)
    # ordenado e com separadores fixos: reconstrução byte a byte (AT-04)
    payload = {k: {kk: vv for kk, vv in sorted(v.items())} for k, v in sorted(docs.items())}
    (idx / "bm25.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8", newline="\n")

    por_tipo: dict[str, list[str]] = {}
    for eid, d in sorted(docs.items()):
        por_tipo.setdefault(d["type"], []).append(eid)
    (idx / "por-tipo.json").write_text(
        json.dumps(por_tipo, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8", newline="\n")

    g = repo / "graph"
    g.mkdir(parents=True, exist_ok=True)
    (g / "graph.json").write_text(
        json.dumps(arestas(repo), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8", newline="\n")


def rebuild(repo: Path) -> int:
    docs = construir(repo)
    gravar(repo, docs)
    return len(docs)


def vigente(d: dict, as_of: str | None) -> bool:
    """§15: `--as-of` resolve pela vigência, não pelo registro mais recente."""
    from .ids import agora
    corte = as_of or agora()[:10]
    vf, vt = d.get("valid_from") or "", d.get("valid_to") or ""
    if vf and vf[:10] > corte:
        return False
    if vt and vt[:10] <= corte:
        return False
    return True


def buscar(repo: Path, consulta: str, as_of: str | None = None, limite: int = 20, *, area: str = "", tipo: str = "",
           desde: str = "", ate: str = "") -> list[dict]:
    """
    Sempre dos arquivos: um índice gravado antes da última nota a esconderia, e "busque antes
    de criar" passaria a gerar duplicata. O período pega o que existia e foi mexido nele.
    """
    if tipo and tipo not in ids.PREFIXOS:
        raise ErroCosmos(f"`{tipo}` não é um tipo de item; use {', '.join(sorted(ids.PREFIXOS))}", "schema")
    if area:
        mapa = areas.mapa(repo, [])
        if mapa.atual(area) not in mapa.estados:
            raise ErroCosmos(f"a área `{area}` não existe; veja `cosmos area list`", "reference")
        area = mapa.atual(area)
    desde, ate = (str(campos.data(d, c) or "")[:10] for d, c in ((desde, "since"), (ate, "until")))
    docs = {k: d for k, d in construir(repo).items()
            if (not area or area in d["areas"]) and (not tipo or d["type"] == tipo)
            and (not desde or d["updated"] >= desde) and (not ate or "" < d["created"] <= ate)}
    return ranquear(docs, consulta, as_of, limite)


def ranquear(docs: dict, consulta: str, as_of: str | None = None,
             limite: int = 20) -> list[dict]:
    termos = normalizar(consulta)
    if not termos:
        return []

    elegiveis = {k: v for k, v in docs.items() if vigente(v, as_of)}
    N = max(len(elegiveis), 1)
    # Palavra que existe vale como foi escrita; só a que não está em lugar nenhum vira a parecida.
    pesos, entendido = dict.fromkeys(termos, 1.0), {}
    ausentes = {t for t in pesos if not any(t in d["tokens"] for d in elegiveis.values())}
    if ausentes:
        palavras = {p for d in elegiveis.values() for p in d["tokens"]}
        for t in ausentes:
            if perto := parecidas(t, palavras):
                entendido[t] = perto
                pesos.update({p: 0.5 for p in perto if p not in pesos})
            del pesos[t]
    df = {t: sum(1 for d in elegiveis.values() if t in d["tokens"]) for t in pesos}
    avg = sum(len(d["tokens"]) for d in elegiveis.values()) / N if elegiveis else 1
    k1, b = 1.5, 0.75

    resultados = []
    for eid, d in elegiveis.items():
        score = 0.0
        L = len(d["tokens"]) or 1
        for t, peso in pesos.items():
            f = d["tokens"].count(t)
            if not f:
                continue
            idf = math.log(1 + (N - df[t] + 0.5) / (df[t] + 0.5))
            score += peso * idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * L / avg))
        if score > 0:
            resultados.append({"id": eid, "score": round(score, 6),
                               "title": d["title"], "type": d["type"],
                               "path": d["path"], "authority": d["authority"],
                               **({"understood_as": entendido} if entendido else {})})
    resultados.sort(key=lambda r: (-r["score"], r["id"]))
    return resultados[:limite]
