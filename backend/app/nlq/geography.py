
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import get_close_matches
from functools import lru_cache
from typing import Optional

from app.catalog.metadata_catalog import SeriesMeta, get_catalog


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    return re.sub(r"\s+", " ", text.strip())


_QUERY_TYPO_FIXES: tuple[tuple[str, str], ...] = (
    (r"\bcbre\b", "cobre"),
    (r"\bcopr\b", "cobre"),
    (r"\bzin\b", "zinc"),
    (r"\bznc\b", "zinc"),
)


def normalize_query_tokens(query: str) -> str:
    """Corrige typos comunes antes de detectar tema geográfico o mineral."""
    q = _norm(query)
    for pattern, repl in _QUERY_TYPO_FIXES:
        q = re.sub(pattern, repl, q)
    return q


_AFTER_LOCATION = re.compile(
    r"\b(?:en|del|de|para)\s+([a-z][a-z\s-]{2,35})",
    re.IGNORECASE,
)


def _all_department_aliases() -> list[tuple[str, str]]:
    """(alias, canonical) incluyendo nombres compuestos."""
    out: list[tuple[str, str]] = []
    for canon, info in _DEPARTMENTS.items():
        for alias in info["aliases"]:
            out.append((alias, canon))
        out.append((canon, canon))
    return out


def _fuzzy_canonical(fragment: str) -> Optional[str]:
    """Resuelve un fragmento mal escrito al departamento más probable."""
    frag = _norm(fragment)
    if not frag or len(frag) < 3:
        return None
    # Coincidencia por prefijo (p. ej. «moqueg» → Moquegua)
    for alias, canon in _all_department_aliases():
        if len(frag) >= 4 and (alias.startswith(frag) or frag.startswith(alias)):
            return canon
    alias_list = sorted({a for a, _ in _all_department_aliases()})
    matches = get_close_matches(frag, alias_list, n=1, cutoff=0.78)
    if matches:
        for alias, canon in _all_department_aliases():
            if alias == matches[0]:
                return canon
    # Palabras compuestas: «la libertad», «san martin»
    words = frag.split()
    if len(words) >= 2:
        joined = " ".join(words[:3])
        matches = get_close_matches(joined, alias_list, n=1, cutoff=0.82)
        if matches:
            for alias, canon in _all_department_aliases():
                if alias == matches[0]:
                    return canon
    return None


_DEPARTMENTS: dict[str, dict] = {
    "amazonas": {"display": "Amazonas", "aliases": ["amazonas", "chachapoyas"]},
    "ancash": {"display": "Áncash", "aliases": ["ancash", "huaraz", "chimbote"]},
    "apurimac": {"display": "Apurímac", "aliases": ["apurimac", "abancay"]},
    "arequipa": {"display": "Arequipa", "aliases": ["arequipa"]},
    "ayacucho": {"display": "Ayacucho", "aliases": ["ayacucho", "huamanga"]},
    "cajamarca": {"display": "Cajamarca", "aliases": ["cajamarca"]},
    "callao": {"display": "Callao", "aliases": ["callao"]},
    "cusco": {"display": "Cusco", "aliases": ["cusco", "cuzco"]},
    "huancavelica": {"display": "Huancavelica", "aliases": ["huancavelica"]},
    "huanuco": {"display": "Huánuco", "aliases": ["huanuco"]},
    "ica": {"display": "Ica", "aliases": ["ica"]},
    "junin": {"display": "Junín", "aliases": ["junin", "huancayo"]},
    "la libertad": {"display": "La Libertad", "aliases": ["la libertad", "trujillo"]},
    "lambayeque": {"display": "Lambayeque", "aliases": ["lambayeque", "chiclayo"]},
    "lima": {"display": "Lima", "aliases": ["lima"]},
    "loreto": {"display": "Loreto", "aliases": ["loreto", "iquitos", "maynas"]},
    "madre de dios": {"display": "Madre de Dios", "aliases": ["madre de dios"]},
    "moquegua": {"display": "Moquegua", "aliases": ["moquegua", "monquegua", "moqueg"]},
    "pasco": {"display": "Pasco", "aliases": ["pasco", "cerro de pasco"]},
    "piura": {"display": "Piura", "aliases": ["piura"]},
    "puno": {"display": "Puno", "aliases": ["puno"]},
    "san martin": {"display": "San Martín", "aliases": ["san martin", "tarapoto", "moyobamba"]},
    "tacna": {"display": "Tacna", "aliases": ["tacna"]},
    "tumbes": {"display": "Tumbes", "aliases": ["tumbes"]},
    "ucayali": {"display": "Ucayali", "aliases": ["ucayali", "pucallpa"]},
}


# Temas SIN desagregación departamental en el BCRP (solo nacional / Lima).
# Se detectan para AVISAR al usuario en lugar de devolver silenciosamente el dato nacional.
_NATIONAL_ONLY_THEMES: list[dict] = [
    {
        "label": "inflación / IPC",
        "keywords": ["inflacion", "ipc", "indice de precios", "precios al consumidor", "costo de vida", "canasta"],
        "note": "El BCRP solo publica el IPC e inflación para Lima Metropolitana; no hay una serie de inflación por departamento.",
        "national_codes": ["PN01271PM", "PN01270PM"],
    },
    {
        "label": "tipo de cambio",
        "keywords": ["tipo de cambio", "dolar", "cambio del dolar", "tc bancario"],
        "note": "El tipo de cambio es un precio de mercado nacional; el BCRP no lo desagrega por departamento.",
        "national_codes": ["PN01207PM", "PN01218PM"],
    },
    {
        "label": "tasa de referencia / política monetaria",
        "keywords": ["tasa de referencia", "tasa de interes de referencia", "politica monetaria"],
        "note": "La tasa de referencia es un instrumento de política monetaria nacional; no tiene versión departamental.",
        "national_codes": ["PD04722MM"],
    },
    {
        "label": "PBI agregado",
        "keywords": ["pbi", "producto bruto interno", "producto bruto", "actividad economica", "actividad economica"],
        "note": (
            "El BCRP publica el PBI mensual solo a nivel nacional. Para el detalle regional puedes usar "
            "indicadores departamentales como producción minera, electricidad, crédito, exportaciones o recaudación."
        ),
        "national_codes": ["PN01728AM"],
    },
]


# Temas CON desagregación departamental: (etiqueta, término de grupo en el catálogo, keywords de intención)
_DEPT_THEMES: list[dict] = [
    {
        "label": "Producción minera",
        "group": "produccion de productos mineros segun departamentos",
        "keywords": ["mineria", "minero", "mineral", "cobre", "oro", "plata", "zinc", "plomo", "estano", "hierro", "molibdeno", "produccion minera"],
        "subitems": ["cobre", "oro", "plata", "zinc", "plomo", "estano", "hierro", "molibdeno"],
    },
    {
        "label": "Producción de electricidad",
        "group": "produccion de electricidad por departamento",
        "keywords": ["electricidad", "energia electrica", "generacion electrica", "gwh"],
    },
    {
        "label": "Venta de energía eléctrica",
        "group": "venta de energia electrica por departamento",
        "keywords": ["venta de energia", "consumo electrico", "consumo de energia"],
    },
    {
        "label": "Crédito del sistema financiero",
        "group": "credito directo del sistema financiero al sector privado por departamentos",
        "keywords": ["credito", "creditos", "prestamo", "prestamos", "colocaciones"],
    },
    {
        "label": "Depósitos del sistema financiero",
        "group": "depositos en el sistema financiero por departamentos",
        "keywords": ["deposito", "depositos", "ahorro", "ahorros"],
    },
    {
        "label": "Turismo (arribos a hospedajes)",
        "group": "arribos a los establecimientos de hospedaje segun departamentos",
        "keywords": ["turismo", "turista", "hospedaje", "hotel", "arribo", "arribos", "pernoctacion"],
    },
    {
        "label": "Recaudación tributaria (SUNAT)",
        "group": "ingresos tributarios recaudados por sunat",
        "keywords": ["recaudacion", "sunat", "tributo", "tributos", "impuesto", "igv", "renta"],
    },
    {
        "label": "Exportaciones",
        "group": "exportaciones por departamento",
        "keywords": ["exportacion", "exportaciones", "export", "envios al exterior"],
    },
    {
        "label": "Gasto de gobiernos locales",
        "group": "gastos no financieros de gobiernos locales por departamentos",
        "keywords": ["gasto", "gasto publico", "gobierno local", "municipal", "municipalidad"],
    },
    {
        "label": "Inversión pública",
        "group": "inversion bruta fija",
        "keywords": ["inversion", "inversion publica", "obra publica", "obras"],
    },
    {
        "label": "Afiliados al SPP (pensiones)",
        "group": "afiliados activos del sistema privado de pensiones por departamentos",
        "keywords": ["pension", "pensiones", "afiliado", "afiliados", "spp", "afp"],
    },
    {
        "label": "Desembarque de anchoveta (pesca)",
        "group": "desembarque de anchoveta",
        "keywords": ["anchoveta", "pesca", "desembarque", "harina de pescado", "pesquero"],
    },
]


@dataclass
class GeoOption:
    code: str
    label: str
    description: str
    analysis_type: str = "evolution"


@dataclass
class GeoAnalysis:
    departments: list[str] = field(default_factory=list)  # nombres display
    status: str = "none"  # none | specific | clarify | unsupported
    primary_series: list[str] = field(default_factory=list)
    analysis_type: str = "evolution"
    options: list[GeoOption] = field(default_factory=list)
    theme_label: str = ""
    note: str = ""
    national_codes: list[str] = field(default_factory=list)
    interpretation: str = ""


@lru_cache(maxsize=1)
def _alias_index() -> list[tuple[str, str, re.Pattern]]:
    """Lista de (canonical, alias, patrón word-boundary) ordenada por longitud desc."""
    items: list[tuple[str, str, re.Pattern]] = []
    for canon, info in _DEPARTMENTS.items():
        for alias in info["aliases"]:
            pat = re.compile(r"\b" + re.escape(alias) + r"\b")
            items.append((canon, alias, pat))
    items.sort(key=lambda x: len(x[1]), reverse=True)
    return items


def detect_departments(query: str) -> list[str]:
    """Departamentos detectados (canónicos), con coincidencia por palabra completa o fuzzy."""
    q = normalize_query_tokens(query)
    found: list[str] = []
    for canon, _alias, pat in _alias_index():
        if canon in found:
            continue
        if pat.search(q):
            found.append(canon)

    # «cobre en moquegua» / typo «en moqueg» — fragmento tras en/de/del
    for m in _AFTER_LOCATION.finditer(q):
        fragment = m.group(1).strip()
        # Cortar en conectores («y arequipa», «vs cusco»)
        fragment = re.split(r"\b(?:y|vs|versus|contra|con)\b", fragment, maxsplit=1)[0].strip()
        canon = _fuzzy_canonical(fragment)
        if canon and canon not in found:
            found.append(canon)
            continue
        # «produccion de cobre en arekipa»: el fragmento tras el primer «de» arrastra
        # «cobre en arekipa»; se prueba también cada tramo tras otra preposición. Solo
        # tramos de ≥ 6 letras (evita «junio» → Junín).
        for part in re.split(r"\b(?:en|de|del|para)\b", fragment)[1:]:
            part = part.strip()
            if len(part) < 6:
                continue
            canon = _fuzzy_canonical(part)
            if canon and canon not in found:
                found.append(canon)

    return found


def is_lima_macro_reference(depts: list[str], theme: Optional[dict]) -> bool:
    """True si «Lima» es solo la geografía de un indicador macro, no un departamento.

    Lima Metropolitana es el ámbito propio del IPC, la inflación y el empleo/desempleo
    que publica el BCRP: «Variación mensual del IPC de Lima» o «desempleo en Lima
    Metropolitana» no piden producción departamental. Antes se enrutaban a la ruta
    geográfica y acababan en «Oro - Lima» (RD12990DM). Solo cuenta como consulta
    departamental si hay un tema con desagregación por departamento (crédito,
    depósitos, minería…).
    """
    return bool(depts) and set(depts) == {"lima"} and theme is None


def _display(canon: str) -> str:
    return _DEPARTMENTS.get(canon, {}).get("display", canon.title())


def _dept_aliases(canon: str) -> list[str]:
    return _DEPARTMENTS.get(canon, {}).get("aliases", [canon])


def _is_departmental(meta: SeriesMeta) -> bool:
    g = _norm(meta.group)
    # Excluir "venta de departamentos por distrito" (inmuebles), no es geográfico.
    if "venta de departamentos" in g:
        return False
    return "departamento" in g


def _name_matches_dept(meta: SeriesMeta, canon: str) -> bool:
    blob = _norm(f"{meta.name} {meta.group}")
    return any(re.search(r"\b" + re.escape(a) + r"\b", blob) for a in _dept_aliases(canon))


def _series_quality(meta: SeriesMeta) -> tuple:
    """Clave de orden: preferir mensual, nivel (no var%), reciente, nombre corto."""
    freq_rank = {"mensual": 0, "trimestral": 1, "anual": 2}.get(meta.frequency, 3)
    is_var = 1 if ("var%" in _norm(meta.name) or meta.value_kind.endswith("_pct")) else 0
    try:
        end_year = int((meta.date_end or "").split("-")[-1])
    except (ValueError, AttributeError):
        end_year = 0
    return (freq_rank, is_var, -end_year, len(meta.name))


def _detect_theme(query: str) -> Optional[dict]:
    q = normalize_query_tokens(query)
    for theme in _DEPT_THEMES:
        if any(kw in q for kw in theme["keywords"]):
            return theme
    return None


def _series_for_theme_dept(theme: dict, canon: str, cat) -> list[SeriesMeta]:
    """Series del catálogo que pertenecen al grupo del tema y mencionan el departamento."""
    group_norm = theme["group"]
    matches: list[SeriesMeta] = []
    for meta in cat._by_code.values():  # noqa: SLF001 (catálogo en memoria)
        if group_norm not in _norm(meta.group):
            continue
        if not _name_matches_dept(meta, canon):
            continue
        matches.append(meta)
    matches.sort(key=_series_quality)
    return matches


def _best_series_for_theme_dept(
    theme: dict, canon: str, cat, subitem: Optional[str] = None
) -> Optional[SeriesMeta]:
    matches = _series_for_theme_dept(theme, canon, cat)
    if subitem:
        narrowed = [m for m in matches if re.search(r"\b" + subitem + r"\b", _norm(m.name))]
        if narrowed:
            return narrowed[0]
    return matches[0] if matches else None


def _available_series_for_dept(canon: str, cat, limit: int = 8) -> list[GeoOption]:
    """Un indicador representativo por tema disponible para el departamento."""
    options: list[GeoOption] = []
    seen: set[str] = set()
    for theme in _DEPT_THEMES:
        best = _best_series_for_theme_dept(theme, canon, cat)
        if best and best.code not in seen:
            seen.add(best.code)
            options.append(
                GeoOption(
                    code=best.code,
                    label=f"{theme['label']} — {_display(canon)}",
                    description=f"{best.name_short} · {best.unit} · {best.frequency}",
                )
            )
        if len(options) >= limit:
            break
    return options


def analyze_geography(query: str) -> GeoAnalysis:
    """
    Analiza la intención geográfica de la consulta:
    - "unsupported": el indicador pedido no tiene desagregación departamental (ej. inflación).
    - "specific": hay una(s) serie(s) departamental(es) concreta(s) para ejecutar.
    - "clarify": se mencionó un departamento pero el tema es genérico → ofrecer opciones.
    - "none": no hay intención geográfica.
    """
    depts = detect_departments(query)
    if not depts:
        return GeoAnalysis(status="none")

    # Lima suele ser referencia nacional (IPC Lima, etc.); si es el único "departamento"
    # y no hay tema departamental claro, no forzamos ruta geográfica.
    dept_displays = [_display(d) for d in depts]
    cat = get_catalog()
    q = normalize_query_tokens(query)
    theme = _detect_theme(query)
    if is_lima_macro_reference(depts, theme):
        return GeoAnalysis(status="none", departments=dept_displays)

    # 1) ¿El usuario pide un indicador que NO se desagrega por departamento?
    for nt in _NATIONAL_ONLY_THEMES:
        if any(kw in q for kw in nt["keywords"]):
            # Si además hay un tema departamental explícito (ej. "produccion minera en Cusco"),
            # priorizamos el departamental y no marcamos como no soportado.
            if theme:
                break
            options = _available_series_for_dept(depts[0], cat, limit=6)
            note = (
                f"{nt['note']} Por eso no puedo mostrar «{nt['label']}» para {dept_displays[0]}."
            )
            return GeoAnalysis(
                departments=dept_displays,
                status="unsupported",
                theme_label=nt["label"],
                note=note,
                national_codes=[c for c in nt["national_codes"] if cat.get(c)],
                options=options,
                interpretation=(
                    f"Preguntaste por «{nt['label']}» en {dept_displays[0]}, "
                    "pero el BCRP no publica ese indicador a nivel departamental."
                ),
            )

    # 2) Tema departamental explícito → ejecutar (o comparar entre 2 departamentos)
    if theme:
        subitems: list[str] = theme.get("subitems", [])
        specified = [s for s in subitems if re.search(r"\b" + s + r"\b", q)] if subitems else []

        # Comparación entre dos departamentos para el mismo tema
        if len(depts) >= 2:
            picks: list[str] = []
            for d in depts[:2]:
                best = _best_series_for_theme_dept(theme, d, cat, subitem=specified[0] if specified else None)
                if best:
                    picks.append(best.code)
            if len(picks) >= 2:
                sub = f" ({specified[0]})" if specified else ""
                return GeoAnalysis(
                    departments=dept_displays[:2],
                    status="specific",
                    primary_series=picks[:2],
                    analysis_type="comparison",
                    theme_label=theme["label"],
                    interpretation=(
                        f"Comparación de {theme['label'].lower()}{sub} entre "
                        f"{dept_displays[0]} y {dept_displays[1]} (datos del BCRP por departamento)."
                    ),
                )

        matches = _series_for_theme_dept(theme, depts[0], cat)
        if matches:
            # 2a) El usuario especificó un sub-ítem (ej. "cobre") → ejecutar esa serie
            if specified:
                narrowed = [
                    m for m in matches
                    if any(re.search(r"\b" + s + r"\b", _norm(m.name)) for s in specified)
                ]
                if narrowed:
                    return GeoAnalysis(
                        departments=dept_displays[:1],
                        status="specific",
                        primary_series=[narrowed[0].code],
                        analysis_type="evolution",
                        theme_label=theme["label"],
                        interpretation=(
                            f"{narrowed[0].name_short} en {dept_displays[0]} "
                            "(serie del BCRP por departamento)."
                        ),
                    )

            # 2b) Tema con sub-ítems (minerales) sin especificar → aclarar (uno por sub-ítem)
            if subitems:
                options: list[GeoOption] = []
                for s in subitems:
                    per = [m for m in matches if re.search(r"\b" + s + r"\b", _norm(m.name))]
                    if per:
                        options.append(
                            GeoOption(
                                code=per[0].code,
                                label=per[0].name_short,
                                description=f"{per[0].unit} · {per[0].frequency}",
                            )
                        )
                if len(options) >= 2:
                    return GeoAnalysis(
                        departments=dept_displays[:1],
                        status="clarify",
                        theme_label=theme["label"],
                        options=options,
                        interpretation=(
                            f"{theme['label']} en {dept_displays[0]}: "
                            "¿qué producto/mineral quieres analizar?"
                        ),
                    )

            # 2c) Tema sin sub-ítems → ejecutar la serie principal (nivel mensual)
            return GeoAnalysis(
                departments=dept_displays[:1],
                status="specific",
                primary_series=[matches[0].code],
                analysis_type="evolution",
                theme_label=theme["label"],
                interpretation=(
                    f"{theme['label']} en {dept_displays[0]} (serie del BCRP por departamento)."
                ),
            )

    # 3) Departamento mencionado sin tema claro → ofrecer lo disponible para ese departamento
    if depts[0] != "lima":
        options = _available_series_for_dept(depts[0], cat, limit=8)
        if options:
            return GeoAnalysis(
                departments=dept_displays[:1],
                status="clarify",
                theme_label="indicadores regionales",
                options=options,
                interpretation=(
                    f"Mencionaste {dept_displays[0]}. El BCRP ofrece varios indicadores "
                    f"por departamento; elige cuál quieres analizar."
                ),
            )

    return GeoAnalysis(status="none", departments=dept_displays)


def geographic_candidates(query: str, limit: int = 12) -> list[dict]:
    """Series departamentales candidatas (para enriquecer el prompt del LLM)."""
    depts = detect_departments(query)
    if not depts:
        return []
    cat = get_catalog()
    theme = _detect_theme(query)
    if is_lima_macro_reference(depts, theme):
        return []
    out: list[SeriesMeta] = []
    seen: set[str] = set()

    themes = [theme] if theme else _DEPT_THEMES
    for d in depts[:2]:
        for th in themes:
            if th is None:
                continue
            for m in _series_for_theme_dept(th, d, cat)[:4]:
                if m.code not in seen:
                    seen.add(m.code)
                    out.append(m)
            if len(out) >= limit:
                break
    return [m.to_api_dict() for m in out[:limit]]
