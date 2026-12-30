"""
União campo a campo de duas edições do mesmo arquivo (Acervo §17.3, ordem 5).

Parte da versão que as duas máquinas tinham em comum: o que só um lado mudou
entra sem conflito. Usada onde duas máquinas escrevem no mesmo arquivo por
rotina: Área State, pessoas e hábitos.
"""
from __future__ import annotations

from . import ids, registros

_NADA = object()
CARIMBOS = ("updated_at", "updated_by")


def _tres(base, nosso, deles):
    """O valor, quando só um lado mudou (ou os dois igual); None se disputam."""
    if nosso == deles or deles == base:
        return (nosso,)
    if nosso == base:
        return (deles,)
    if isinstance(nosso, list) and isinstance(deles, list):
        b = base if isinstance(base, list) else []
        return ([x for i, x in enumerate(nosso + deles) if x not in (nosso + deles)[:i]
                 and not (x in b and (x not in nosso or x not in deles))],)
    return None


def campos(base: dict, nosso: dict, deles: dict) -> tuple[dict, dict]:
    """Frontmatter unido e, por campo em disputa, o valor que perdeu (o mais antigo)."""
    recente, antigo = ((nosso, deles) if str(nosso.get("updated_at") or "")
                       >= str(deles.get("updated_at") or "") else (deles, nosso))
    saida, perdidos = {}, {}
    for k in dict.fromkeys([*nosso, *deles]):
        n, d = nosso.get(k, _NADA), deles.get(k, _NADA)
        if k in CARIMBOS:
            v = recente.get(k, _NADA)
        elif achado := _tres(base.get(k, _NADA), n, d):
            v = achado[0]
        else:
            v = recente.get(k, _NADA)
            perdidos[k] = antigo.get(k)
        if v is not _NADA:
            saida[k] = v
    return saida, perdidos


def texto(base: str, nosso: str, deles: str, os_dois) -> str:
    achado = _tres(base.strip(), nosso.strip(), deles.strip())
    return achado[0] if achado else os_dois()


def corpo_com_registros(base: str, nosso: str, deles: str, os_dois) -> str:
    """`os_dois(a, b)` junta dois textos que mudaram dos dois lados."""
    (ba, br, bd), (na, nr, nd), (da, dr, dd) = map(registros.partir, (base, nosso, deles))
    antes = texto(ba, na, da, lambda: os_dois(na, da))
    depois = texto(bd, nd, dd, lambda: os_dois(nd, dd))
    return registros.montar(antes, registros.unir(br, nr, dr), depois)


def registrar(fm: dict, perdidos: dict) -> None:
    for campo, valor in perdidos.items():
        fm.setdefault("conflicts", []).append(
            {"field": campo, "values": [fm.get(campo), valor], "detected_at": ids.agora()})
