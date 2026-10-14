"""Resolvedor universal de indicadores macro canónicos.

Identifica de forma determinista los indicadores macroeconómicos más
consultados (PBI, inflación, tipo de cambio, tasa de referencia, desempleo,
etc.) a partir del texto de la consulta y los mapea a códigos BCRP válidos.

Esto evita que búsquedas de texto libre confundan, por ejemplo, "PBI de Perú"
con series como "Ingresos Petroperú/Electroperú" solo porque comparten la
palabra "Perú". Se usa como capa prioritaria antes del LLM y del fallback.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    return text.lower().strip()


@dataclass(frozen=True)
class CanonicalIndicator:
    key: str
    label: str
    aliases: tuple[str, ...]
    codes: tuple[str, ...]
    # sectores de _SECTOR_HINTS que, si aparecen, indican una desagregación
    # distinta (no el indicador agregado) y desactivan el atajo determinista.
    own_sectors: tuple[str, ...] = field(default=())


# Orden importa poco; la detección respeta la posición en el texto.
_INDICATORS: tuple[CanonicalIndicator, ...] = (
    CanonicalIndicator(
        key="pbi",
        label="Producto Bruto Interno (PBI)",
        aliases=(
            "pbi",
            "pib",
            "producto bruto interno",
            "producto bruto",
            "actividad economica",
            "crecimiento economico",
        ),
        codes=("PN01728AM",),
        own_sectors=("pib",),
    ),
    CanonicalIndicator(
        # Inflación anual / a 12 meses: la cifra de la meta del BCRP (no la mensual).
        key="inflacion_12m",
        label="Inflación a 12 meses (IPC Lima Metropolitana)",
        aliases=(
            "inflacion anual",
            "inflacion a 12 meses",
            "inflacion de 12 meses",
            "inflacion interanual",
            "inflacion observada",
            "inflacion en los ultimos 12 meses",
        ),
        codes=("PN01273PM", "PN01271PM"),
        own_sectors=("inflacion",),
    ),
    CanonicalIndicator(
        key="inflacion",
        label="Inflación (variación % del IPC)",
        aliases=(
            "inflacion",
            "ipc",
            "indice de precios al consumidor",
            "precios al consumidor",
            "costo de vida",
        ),
        codes=("PN01271PM", "PN01270PM"),
        own_sectors=("inflacion",),
    ),
    CanonicalIndicator(
        key="tipo_cambio",
        label="Tipo de cambio (S/ por US$)",
        aliases=(
            "tipo de cambio",
            "tipo cambio",
            "dolar",
            "precio del dolar",
            "cotizacion del dolar",
            "cambio del dolar",
            "tc bancario",
        ),
        # Precio del dólar: tipo de cambio interbancario promedio (referencia del BCRP);
        # luego el bancario promedio y los de fin de periodo.
        codes=("PN01207PM", "PN01210PM", "PN01218PM", "PN01217PM"),
    ),
    CanonicalIndicator(
        key="tasa_referencia",
        label="Tasa de referencia de política monetaria",
        aliases=(
            "tasa de referencia",
            "tasa de interes de referencia",
            "tasa de politica monetaria",
            "tasa de interes bcrp",
            "tasa bcrp",
        ),
        codes=("PD04722MM",),
    ),
    CanonicalIndicator(
        key="desempleo",
        label="Tasa de desempleo",
        aliases=(
            "tasa de desempleo",
            "desempleo",
            "tasa de desocupacion",
            "desocupacion",
        ),
        codes=("PN38063GM",),
        own_sectors=("empleo",),
    ),
    CanonicalIndicator(
        # «reservas» a secas: la lectura dominante son las reservas internacionales netas.
        key="reservas",
        label="Reservas internacionales netas",
        aliases=(
            "reservas internacionales netas",
            "reservas internacionales",
            "rin",
            "reservas",
        ),
        codes=("PN00027MM", "PN00026MM"),
    ),
    CanonicalIndicator(
        key="expectativas",
        label="Expectativas empresariales (12 meses)",
        aliases=(
            "expectativas empresariales",
            "confianza empresarial",
            "expectativas de la economia",
        ),
        codes=("PD39793AM",),
    ),
)

# Sectores que, cuando aparecen, indican una desagregación sectorial y por
# tanto NO deben resolverse con el agregado canónico (se deja al LLM/aclaración).
_BREAKDOWN_SECTORS = (
    "mineria",
    "agricultura",
    "construccion",
    "pesca",
    "comercio",
    "turismo",
    "energia",
    "exportacion",
)


# Tolerancia a typos en alias («inflasion», «reserbas internasionales», «desempelo»):
# cada palabra de ≥ 6 letras admite una edición (con transposición) y debe empezar por
# la misma letra; las palabras cortas («pbi», «de», «dolar») deben coincidir exactas.
_FUZZY_MIN_WORD = 6


def _word_matches(token: str, word: str) -> bool:
    if token == word:
        return True
    if len(word) < _FUZZY_MIN_WORD or token[:1] != word[:1] or abs(len(token) - len(word)) > 1:
        return False
    from app.nlq.domain_guard import _osa_distance

    return _osa_distance(token, word) <= 1


def _alias_present(alias: str, q: str) -> int:
    """Devuelve la posición del alias como palabra(s) completa(s), o -1 si no está."""
    m = re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", q)
    if m:
        return m.start()
    words = alias.split()
    if not any(len(w) >= _FUZZY_MIN_WORD for w in words):
        return -1
    tokens = list(re.finditer(r"[a-z0-9]+", q))
    for i in range(len(tokens) - len(words) + 1):
        if all(_word_matches(tokens[i + k].group(), w) for k, w in enumerate(words)):
            return tokens[i].start()
    return -1


def detect_indicators(query: str) -> list[CanonicalIndicator]:
    """Indicadores canónicos presentes en la consulta, en orden de aparición."""
    q = _norm(query)
    found: dict[str, tuple[int, int]] = {}  # clave → (posición, largo del alias)
    for ind in _INDICATORS:
        best: tuple[int, int] | None = None
        for alias in ind.aliases:
            pos = _alias_present(alias, q)
            if pos >= 0 and (best is None or pos < best[0]
                             or (pos == best[0] and len(alias) > best[1])):
                best = (pos, len(alias))
        if best is not None:
            found[ind.key] = best
    # En la misma posición gana el alias más largo («inflación anual» → 12 meses, no
    # además «inflación» mensual como si fueran dos indicadores).
    kept = {
        k: v for k, v in found.items()
        if not any(o != k and ov[0] == v[0] and ov[1] > v[1] for o, ov in found.items())
    }
    by_key = {ind.key: ind for ind in _INDICATORS}
    return [by_key[k] for k, _ in sorted(kept.items(), key=lambda x: x[1][0])]


def _has_breakdown_sector(query: str, matched: list[CanonicalIndicator]) -> bool:
    """True si hay un sector de desagregación ajeno a los indicadores detectados."""
    from app.nlq.query_planner import _SECTOR_HINTS, normalize_text

    q = normalize_text(query)
    own = {s for ind in matched for s in ind.own_sectors}
    for sector in _BREAKDOWN_SECTORS:
        if sector in own:
            continue
        hints = _SECTOR_HINTS.get(sector, [])
        if sector in q or any(h in q for h in hints):
            return True
    return False


def resolve_codes(indicators: list[CanonicalIndicator]) -> list[tuple[CanonicalIndicator, str]]:
    """Empareja cada indicador con su primer código válido del catálogo."""
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    out: list[tuple[CanonicalIndicator, str]] = []
    for ind in indicators:
        for code in ind.codes:
            if cat.get(code):
                out.append((ind, code))
                break
    return out


def canonical_candidates(query: str, limit: int = 4) -> list[dict]:
    """Candidatos canónicos (para el prompt del LLM): las series de referencia de cada
    indicador detectado, primero la preferida de cada uno y luego las alternativas."""
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    matched = detect_indicators(query)
    ordered: list[str] = []
    for rank in range(max((len(i.codes) for i in matched), default=0)):
        for ind in matched:
            if rank < len(ind.codes) and ind.codes[rank] not in ordered:
                ordered.append(ind.codes[rank])
    out: list[dict] = []
    for code in ordered:
        meta = cat.get(code)
        if meta:
            out.append(meta.to_api_dict())
        if len(out) >= limit:
            break
    return out


def canonical_for_subject(subject: str) -> dict | None:
    """Serie de referencia si el sujeto de una comparación EMPIEZA por un indicador
    canónico («inflación anual», «tasa de referencia»). «expectativas de inflación» no
    cuenta: el indicador es otro aunque contenga la palabra «inflación»."""
    from app.catalog.metadata_catalog import get_catalog

    subj = _norm(subject)
    best: tuple[int, CanonicalIndicator] | None = None
    for ind in _INDICATORS:
        for alias in ind.aliases:
            # Los sujetos llegan sin artículos ni «de» («tasa referencia»).
            short = re.sub(r"\s+", " ", re.sub(r"\b(de|del|la|el|los|las|a)\b", " ", alias)).strip()
            if any(_alias_present(a, subj) == 0 for a in {alias, short} if a):
                if best is None or len(alias) > best[0]:
                    best = (len(alias), ind)
    if best is None:
        return None
    ind = best[1]
    cat = get_catalog()
    for code in ind.codes:
        meta = cat.get(code)
        if meta:
            return meta.to_api_dict()
    return None


@dataclass
class CanonicalPlan:
    codes: list[str]
    labels: list[str]
    analysis_type: str
    interpretation: str
    is_overview: bool


def plan(query: str) -> CanonicalPlan | None:
    """
    Plan determinista si la consulta apunta claramente a indicadores canónicos.

    Devuelve None cuando:
    - No hay indicador canónico reconocible, o
    - Hay un sector de desagregación (minería, pesca, etc.) que exige elegir una
      subserie sectorial (se delega al LLM/aclaración).
    """
    matched = detect_indicators(query)
    if not matched:
        return None
    if _has_breakdown_sector(query, matched):
        return None

    resolved = resolve_codes(matched)
    if not resolved:
        return None

    codes = [code for _ind, code in resolved]
    labels = [ind.label for ind, _code in resolved]

    if len(codes) == 1:
        analysis_type = _analysis_for_single(query)
        interp = f"Consulta directa sobre {labels[0]} (serie oficial BCRP {codes[0]})."
        return CanonicalPlan(
            codes=codes[:1],
            labels=labels[:1],
            analysis_type=analysis_type,
            interpretation=interp,
            is_overview=False,
        )

    if len(codes) == 2:
        interp = f"Comparación entre {labels[0]} y {labels[1]}."
        return CanonicalPlan(
            codes=codes[:2],
            labels=labels[:2],
            analysis_type="comparison",
            interpretation=interp,
            is_overview=False,
        )

    # 3+ indicadores → panorama multi-indicador
    interp = "Panorama con varios indicadores macro solicitados: " + ", ".join(labels[:6]) + "."
    return CanonicalPlan(
        codes=codes[:6],
        labels=labels[:6],
        analysis_type="overview",
        interpretation=interp,
        is_overview=True,
    )


def _analysis_for_single(query: str) -> str:
    q = _norm(query)
    if any(k in q for k in ("ultimo valor", "valor actual", "cuanto esta", "a cuanto esta", "dato actual")):
        return "point"
    if any(k in q for k in ("variacion", "var%", "crecimiento", "mes a mes", "cuanto subio", "cuanto bajo")):
        return "variation"
    return "evolution"
