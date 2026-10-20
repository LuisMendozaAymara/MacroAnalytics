"""Verificación determinista de las citas [n] del informe del analista.

Regla: cada [n] debe corresponder a un fragmento entregado al modelo, y toda cifra de una
oración con cita debe estar en alguno de los fragmentos citados o en los datos de la
consulta. Una cifra que solo aparece en un fragmento pero se escribió sin cita también se
marca (dato documental sin atribuir). No modifica el texto: solo advierte.
"""
from __future__ import annotations

import re

_CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_NUM_RE = re.compile(r"(?<![\w])[-+−]?\d+(?:[.,]\d+)*(?:\s?%)?")
_MESES = (
    "enero|febrero|marzo|abril|mayo|junio|julio|agosto|setiembre|septiembre|octubre|"
    "noviembre|diciembre"
)
_SENT_RE = re.compile(r"(?<=[.!?…])\s+(?=\S)")
# Miles separados por espacio, como en los informes del INEI («1 327 933»).
_MILES_ESPACIO_RE = re.compile(r"(?<![\d.,])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?![\d])")


def _unir_miles(text: str) -> str:
    return _MILES_ESPACIO_RE.sub(lambda m: re.sub(r"\s", "", m.group(0)), text or "")


def valores(token: str) -> tuple[set[float], int]:
    """Interpretaciones numéricas de una cifra escrita (coma o punto decimal, separador de
    miles) → (valores posibles en valor absoluto, decimales de la lectura decimal)."""
    t = token.strip().rstrip("%").strip().replace("−", "-").lstrip("+-")
    if not t:
        return set(), 0
    commas, dots = t.count(","), t.count(".")
    vals: set[float] = set()
    dec = 0
    try:
        if commas and dots:
            dec_sep = "," if t.rfind(",") > t.rfind(".") else "."
            mil_sep = "." if dec_sep == "," else ","
            entero, _, frac = t.replace(mil_sep, "").partition(dec_sep)
            vals.add(float(f"{entero}.{frac}"))
            dec = len(frac)
        elif commas + dots == 1:
            sep = "," if commas else "."
            entero, frac = t.split(sep)
            vals.add(float(f"{entero}.{frac}"))
            dec = len(frac)
            if len(frac) == 3:  # 1,234 / 1.234 también pueden ser miles
                vals.add(float(entero + frac))
        elif commas + dots > 1:
            vals.add(float(t.replace(",", "").replace(".", "")))
        else:
            vals.add(float(t))
    except ValueError:
        return set(), 0
    return vals, dec


def cifras(text: str) -> list[str]:
    """Cifras «verificables» de un texto: con decimales, con % o enteros ≥ 13 que no sean
    años (1950–2049) ni días de una fecha («15 de octubre»). Ignora las citas [n]."""
    t = _CITATION_RE.sub(" ", text or "")
    out: list[str] = []
    for m in _NUM_RE.finditer(t):
        tok = m.group(0)
        bare = tok.rstrip("%").strip()
        resto = t[m.end():m.end() + 16].lower()
        if re.fullmatch(r"[-+−]?\d+", bare):
            n = int(bare.lstrip("+-−"))
            if "%" not in tok and (n < 13 or 1950 <= n <= 2049):
                continue
            if n <= 31 and re.match(rf"\s+de\s+({_MESES})", resto):
                continue
        out.append(tok)
    return out


def _en(token: str, fuente_vals: list[tuple[set[float], int]]) -> bool:
    """La cifra del informe coincide con alguna de la fuente (exacta o redondeada a los
    decimales con que la escribió el informe)."""
    vals, dec = valores(token)
    for v in vals:
        for src, _ in fuente_vals:
            for s in src:
                if abs(s - v) < 1e-9 or abs(round(s, dec) - v) < 1e-9:
                    return True
    return False


def _valores_de(text: str) -> list[tuple[set[float], int]]:
    text = _unir_miles(text)
    return [valores(tok) for tok in cifras(text)] + [
        valores(tok) for tok in re.findall(r"(?<![\w])\d+(?:[.,]\d+)*", _CITATION_RE.sub(" ", text or ""))
    ]


def verificar_citas(text: str, fragmentos: list[str], datos: str = "") -> dict:
    """Chequeo de citas y cifras documentales.

    ``fragmentos``: texto entregado al modelo para cada número [1], [2]… (en orden).
    ``datos``: el resto del contexto (cifras de la serie, estadísticos, coyuntura).
    """
    frag_vals = [_valores_de(f) for f in fragmentos]
    todos_frag = [v for fv in frag_vals for v in fv]
    datos_vals = _valores_de(datos)
    sin_respaldo: list[dict] = []
    sin_cita: list[dict] = []
    for sent in _SENT_RE.split(text or ""):
        citas = sorted({
            int(n) for grp in _CITATION_RE.findall(sent) for n in re.split(r"\s*,\s*", grp)
        })
        validas = [n for n in citas if 1 <= n <= len(fragmentos)]
        for tok in cifras(_unir_miles(sent)):
            if _en(tok, datos_vals):
                continue
            if citas:
                citados = [v for n in validas for v in frag_vals[n - 1]]
                if not _en(tok, citados):
                    sin_respaldo.append({"cifra": tok.strip(), "citas": citas, "oracion": sent.strip()[:200]})
            elif _en(tok, todos_frag):
                sin_cita.append({"cifra": tok.strip(), "oracion": sent.strip()[:200]})
    return {
        "citation_numbers_ok": not sin_respaldo and not sin_cita,
        "unsupported_numbers": sin_respaldo,
        "uncited_doc_numbers": sin_cita,
    }
