"""Extracción y contraste de cifras (OE4). Funciones puras, sin E/S ni backend.

Regla de tolerancia (declarada en config.yaml → tolerancias):
    una cifra mostrada c coincide con el valor de referencia v si
        |c - v| <= max(relativa * |v|, 0.5 * 10^(-d))
    donde d es el número de decimales con que se muestra c.

Extracción de cifras en texto libre (informe del economista, notas del planificador)
--------------------------------------------------------------------------------------
1. Se eliminan primero los tokens de fecha ``AAAA-MM`` / ``AAAA-MM-DD`` / ``MM/AAAA``.
2. Se buscan números con ``RE_NUMERO`` (ver abajo): signo opcional (+, -, −, –), dígitos y
   separadores ``.`` o ``,`` internos; no puede ir pegado a letras (excluye códigos como
   ``PN01273PM`` o ``T1``) ni precedido de otro dígito/guion (excluye rangos ``2021-2024``).
   Captura además la unidad que sigue: ``%``, ``por ciento``, ``pp``/``p.p.``/``puntos
   porcentuales``, ``pb``/``puntos básicos`` y escalas ``mil``, ``millones``, ``mil millones``.
3. Formato es-PE / en: si hay ``.`` y ``,`` el último separador es el decimal; con un solo tipo
   de separador, un grupo final de exactamente 3 dígitos (``3,750`` / ``1.234``) es ambiguo y
   se generan las dos lecturas (miles y decimal); en otro caso el separador es decimal
   (``3,75`` = ``3.75`` = 3.75). Varios separadores iguales = miles (``1.234.567``).
4. Se EXCLUYEN (no son cifras a verificar): años (enteros 1900–2100 sin unidad %),
   días de mes (``15 de marzo``), duraciones/horizontes (``12 meses``, ``5 años``, ``3
   trimestres``), el ``100`` de ``base 2021=100`` y numerales de lista al inicio de línea.
5. Escalas: con ``mil``/``millones``/``mil millones`` se prueban las lecturas v, v·10³,
   v·10⁶ y v·10⁹ (las unidades BCRP suelen venir ya en millones o miles).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Iterable, Optional

# Signo, número con separadores internos; no pegado a letras/dígitos/guion por la izquierda
# ni a letras/dígitos/guion/barra por la derecha.
RE_NUMERO = re.compile(
    r"(?<![\w.,\-−–])"
    r"(?P<num>[+\-−–]?\d+(?:[.,]\d+)*)"
    r"(?![\w\-/]|[.,]\d)"
    r"(?P<unidad>\s*(?:%|por\s+ciento|p\.\s?p\.|pp\b|puntos?\s+porcentuales|pb\b|"
    r"puntos?\s+b[aá]sicos))?"
    r"(?P<escala>\s+(?:mil\s+millones|millones|mill\.|mil\b|billones))?",
    re.IGNORECASE,
)
RE_FECHA = re.compile(r"\b\d{4}-\d{1,2}(?:-\d{1,2})?\b|\b\d{1,2}/\d{4}\b")
_MESES = (
    "enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|"
    "noviembre|diciembre"
)
RE_DIA_MES = re.compile(rf"^\s+de\s+(?:{_MESES})\b", re.IGNORECASE)
RE_DURACION = re.compile(
    r"^\s*(?:meses|mes|años|año|anos|ano|días|dias|semanas|trimestres|trimestre|"
    r"décadas|decadas|periodos|períodos)\b",
    re.IGNORECASE,
)
PCT_UNIDADES = ("%", "por ciento")
PP_UNIDADES = ("pp", "p.p.", "p. p.", "punto porcentual", "puntos porcentuales")


def tolerancia(d: int, v: float, relativa: float) -> float:
    return max(relativa * abs(v), 0.5 * 10 ** (-d))


def coincide(c: float, v: float, d: int, relativa: float) -> bool:
    """Regla declarada: |c - v| <= max(relativa*|v|, media unidad del último dígito)."""
    if c is None or v is None or any(map(math.isnan, (c, v))):
        return False
    return abs(c - v) <= tolerancia(d, v, relativa) + 1e-12


def decimales_de_float(x: float, maximo: int = 10) -> int:
    """Decimales con que se serializa un float del JSON (p. ej. 3.7512 → 4)."""
    s = repr(float(x))
    if "e" in s or "E" in s:
        return maximo
    if "." not in s:
        return 0
    dec = s.split(".")[1].rstrip("0")
    return min(len(dec), maximo)


@dataclass
class Lectura:
    valor: float
    decimales: int


def interpretar_numero(token: str) -> list[Lectura]:
    """Convierte '3,75' / '3.75' / '1.234,5' / '-0,4' en una o dos lecturas (ambiguas)."""
    s = token.replace(" ", "").replace("−", "-").replace("–", "-")
    signo = -1.0 if s.startswith("-") else 1.0
    s = s.lstrip("+-")
    if not s:
        return []
    out: list[Lectura] = []
    if "." in s and "," in s:
        dec_sep = "." if s.rfind(".") > s.rfind(",") else ","
        mil_sep = "," if dec_sep == "." else "."
        ent, dec = s.replace(mil_sep, "").split(dec_sep)
        out.append(Lectura(signo * float(f"{ent}.{dec}"), len(dec)))
    elif "," in s or "." in s:
        sep = "," if "," in s else "."
        partes = s.split(sep)
        if len(partes) > 2:
            out.append(Lectura(signo * float("".join(partes)), 0))
        elif len(partes[1]) == 3:
            # Ambiguo: miles o decimal.
            out.append(Lectura(signo * float("".join(partes)), 0))
            out.append(Lectura(signo * float(f"{partes[0]}.{partes[1]}"), 3))
        else:
            out.append(Lectura(signo * float(f"{partes[0]}.{partes[1]}"), len(partes[1])))
    else:
        out.append(Lectura(signo * float(s), 0))
    return out


@dataclass
class Cifra:
    texto: str
    inicio: int
    lecturas: list[Lectura]
    unidad: str = ""
    escala: str = ""
    excluida: Optional[str] = None
    candidatos: list[float] = field(default_factory=list)

    def es_porcentual(self) -> bool:
        u = self.unidad.lower()
        return any(p in u for p in PCT_UNIDADES + PP_UNIDADES)


def _limpiar_fechas(texto: str) -> str:
    # Sustituye fechas por espacios del mismo largo (conserva posiciones).
    return RE_FECHA.sub(lambda m: " " * len(m.group(0)), texto)


def extraer_cifras(texto: str, incluir_excluidas: bool = False) -> list[Cifra]:
    """Extrae cifras de un texto en español (ver reglas en el docstring del módulo)."""
    if not texto:
        return []
    limpio = _limpiar_fechas(texto)
    cifras: list[Cifra] = []
    for m in RE_NUMERO.finditer(limpio):
        tok = m.group("num")
        unidad = (m.group("unidad") or "").strip()
        escala = (m.group("escala") or "").strip().lower()
        lecturas = interpretar_numero(tok)
        if not lecturas:
            continue
        c = Cifra(texto=m.group(0).strip(), inicio=m.start(), lecturas=lecturas,
                  unidad=unidad, escala=escala)
        resto = limpio[m.end("num"):]
        antes = limpio[max(0, m.start() - 12):m.start()]
        entero = all(l.decimales == 0 for l in lecturas) and not re.search(r"[.,]", tok)
        v0 = abs(lecturas[0].valor)
        if entero and not unidad and 1900 <= v0 <= 2100:
            c.excluida = "anio"
        elif entero and not unidad and 1 <= v0 <= 31 and RE_DIA_MES.match(resto):
            c.excluida = "dia_de_mes"
        elif entero and not unidad and RE_DURACION.match(resto):
            c.excluida = "duracion_u_horizonte"
        elif re.search(r"=\s*$", antes) and v0 == 100:
            c.excluida = "base_indice"
        elif entero and re.search(r"(^|\n)\s*$", antes) and re.match(r"^[.)]\s", resto):
            c.excluida = "numeral_de_lista"
        # Lecturas con escala
        cand: list[float] = []
        for l in lecturas:
            cand.append(l.valor)
            if escala:
                cand.extend([l.valor * 1e3, l.valor * 1e6, l.valor * 1e9])
        c.candidatos = cand
        if c.excluida is None or incluir_excluidas:
            cifras.append(c)
    return cifras


def mejor_coincidencia(
    cifra: Cifra, referencias: Iterable[tuple[str, float]], relativa: float,
    usar_absoluto: bool = True,
) -> tuple[Optional[tuple[str, float]], Optional[tuple[str, float, float]]]:
    """Devuelve (referencia_que_coincide | None, referencia_más_cercana (nombre, valor, error_rel)).

    Con ``usar_absoluto`` se comparan valores absolutos (el texto suele expresar el signo con
    palabras: «bajó 0,5 pp»)."""
    match = None
    cercana = None
    for nombre, v in referencias:
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        for lect in cifra.lecturas:
            vals = [lect.valor]
            if cifra.escala:
                vals += [lect.valor * 1e3, lect.valor * 1e6, lect.valor * 1e9]
            for c in vals:
                cc, vv = (abs(c), abs(v)) if usar_absoluto else (c, v)
                if coincide(cc, vv, lect.decimales, relativa):
                    if match is None:
                        match = (nombre, v)
                err = abs(cc - vv) / max(abs(vv), 1e-9)
                if cercana is None or err < cercana[2]:
                    cercana = (nombre, v, err)
    return match, cercana


def clasificar(
    cifra: Cifra, referencias: list[tuple[str, float]], relativa: float,
    umbral_inconsistente: float = 0.10,
) -> dict:
    """respaldada | inconsistente | no_respaldada (criterio documentado en run_oe4.py)."""
    match, cercana = mejor_coincidencia(cifra, referencias, relativa)
    if match is not None:
        clase = "respaldada"
    elif cercana is not None and cercana[2] <= umbral_inconsistente:
        clase = "inconsistente"
    else:
        clase = "no_respaldada"
    return {
        "cifra": cifra.texto,
        "lecturas": [l.valor for l in cifra.lecturas],
        "unidad": cifra.unidad,
        "escala": cifra.escala,
        "clase": clase,
        "referencia": match[0] if match else None,
        "valor_referencia": match[1] if match else None,
        "mas_cercana": cercana[0] if cercana else None,
        "valor_mas_cercano": cercana[1] if cercana else None,
        "error_relativo_mas_cercano": round(cercana[2], 6) if cercana else None,
    }


# ---------------------------------------------------------------------------
# Plantillas de descripciones de gráficos (chart_builder._generate_description y
# main._generate_description). Cada patrón extrae ranuras con nombre.
# ---------------------------------------------------------------------------

N2 = r"[+-]?\d+\.\d{2}"
PATRONES_DESCRIPCION = [
    ("evolucion", re.compile(
        rf"(?:incrementó|disminuyó) de (?P<first>{N2}) a (?P<last>{N2})\b.*?"
        rf"\((?:Δ|variación de) (?P<change>{N2})\)\. Máximo (?P<max>{N2}), "
        rf"mínimo (?P<min>{N2}), promedio (?P<avg>{N2})", re.S)),
    # «se mantuvo en X» (chart_builder, commit ae4c080): inicio y fin iguales a 2 decimales.
    # Corrección de instrumento: antes esta plantilla caía en «no_reconocida» (incorrecta).
    ("se_mantuvo", re.compile(
        rf"se mantuvo en (?P<first>{N2})\b.*?"
        rf"\((?:Δ|variación de) (?P<change>{N2})\)\. Máximo (?P<max>{N2}), "
        rf"mínimo (?P<min>{N2}), promedio (?P<avg>{N2})", re.S)),
    ("variacion", re.compile(
        rf"(?P<pos>\d+) de (?P<n>\d+) períodos(?: con variación)? positiv\w*; "
        rf"máxima (?P<maxpct>{N2})%, mínima (?P<minpct>{N2})%", re.S)),
    ("puntual", re.compile(rf"Último valor(?: disponible)? de .*?: (?P<last>{N2})\b", re.S)),
    ("promedio", re.compile(rf": promedio (?P<avg>{N2})\b", re.S)),
]


def parsear_descripcion(desc: str) -> tuple[Optional[str], dict[str, str]]:
    for nombre, pat in PATRONES_DESCRIPCION:
        m = pat.search(desc or "")
        if m:
            ranuras = {k: v for k, v in m.groupdict().items() if v is not None}
            if nombre == "se_mantuvo":
                ranuras["last"] = ranuras["first"]  # «se mantuvo en X»: X es inicio y fin
            return nombre, ranuras
    return None, {}


def estadisticos_descripcion(valores: list[Optional[float]]) -> dict[str, float]:
    """Estadísticos recalculados con la misma definición textual de la descripción."""
    v = [x for x in valores if x is not None and not math.isnan(x)]
    if not v:
        return {}
    return {
        "first": v[0], "last": v[-1], "change": v[-1] - v[0],
        "max": max(v), "min": min(v), "avg": sum(v) / len(v),
        "maxpct": max(v), "minpct": min(v),
        "pos": float(sum(1 for x in v if x > 0)), "n": float(len(v)),
    }
