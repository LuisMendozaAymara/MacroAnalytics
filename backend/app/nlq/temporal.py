"""Periodo de la consulta: reglas del idioma y resolución de entidades vía la API.

Dos fuentes, con responsabilidades separadas:

1. **Idioma (reglas):** fechas absolutas («diciembre de 2024», «entre 2015 y 2019»,
   «primer trimestre de 2024», «los años setenta») y relativas a hoy («últimos seis
   meses», «lo que va del año», «desde julio»). Son constantes del español (meses,
   ordinales, números en palabras, décadas), no conocimiento del mundo.
2. **Entidades y eventos (API):** «durante el gobierno de X», «desde que asumió el actual
   presidente», «durante la pandemia», «el fenómeno El Niño costero». El programa NO
   guarda tablas de gobiernos ni de eventos: detecta la expresión con pistas
   lingüísticas y pide sus fechas al LLM con búsqueda web (Responses API,
   herramienta ``web_search``), que debe devolver desde/hasta y fuentes. El resultado
   se cachea de forma persistente (tabla ``entity_period_cache`` si hay BD; si no,
   ``data/cache/periodos_entidades.json``) con caducidad: 30 días para periodos
   cerrados y 3 días para periodos en curso. Sin LLM ni caché, el planificador
   pregunta el rango de fechas en vez de adivinarlo.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from app.core.runtime_log import debug, warn
from app.paths import DATA_DIR

# ---------------------------------------------------------------------------
# Constantes del idioma
# ---------------------------------------------------------------------------

MONTHS_ES = {
    "enero": "01", "febrero": "02", "marzo": "03", "abril": "04",
    "mayo": "05", "junio": "06", "julio": "07", "agosto": "08",
    "septiembre": "09", "setiembre": "09", "octubre": "10", "noviembre": "11",
    "diciembre": "12",
}
_MONTH_ALT = "|".join(sorted(MONTHS_ES, key=len, reverse=True))

ORDINALS = {
    "primer": 1, "primero": 1, "primera": 1, "1er": 1, "1ro": 1, "1": 1, "i": 1,
    "segundo": 2, "segunda": 2, "2do": 2, "2": 2, "ii": 2,
    "tercer": 3, "tercero": 3, "tercera": 3, "3er": 3, "3ro": 3, "3": 3, "iii": 3,
    "cuarto": 4, "cuarta": 4, "4to": 4, "4": 4, "iv": 4,
}

NUMBER_WORDS = {
    "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13,
    "catorce": 14, "quince": 15, "dieciocho": 18, "veinte": 20, "veinticuatro": 24,
    "treinta": 30, "treinta y seis": 36,
}
_NUMBER_WORDS_RE = re.compile(
    r"\b(ultim[oa]s?|pasad[oa]s?)\s+("
    + "|".join(sorted((re.escape(w) for w in NUMBER_WORDS), key=len, reverse=True))
    + r")\s+(anos?|meses?|trimestres?)\b"
)

# Décadas en palabras («los años setenta», «la década de los ochenta»).
DECADE_WORDS = {
    "veinte": 20, "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60,
    "setenta": 70, "ochenta": 80, "noventa": 90,
}

_YEAR_RE = re.compile(r"(?<!\d)(19|20)\d{2}(?!\d)")


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    return text.lower().strip()


# ---------------------------------------------------------------------------
# Meses relativos a hoy
# ---------------------------------------------------------------------------


def current_month() -> str:
    today = date.today()
    return f"{today.year}-{today.month:02d}"


def months_ago(n: int) -> str:
    today = date.today()
    y, m = divmod(today.month - 1 - n, 12)
    return f"{today.year + y}-{m + 1:02d}"


def years_ago(n: int) -> str:
    today = date.today()
    return f"{today.year - n}-{today.month:02d}"


def default_range() -> tuple[str, str]:
    """Rango por defecto cuando la consulta no fija periodo: últimos 5 años."""
    return years_ago(5), current_month()


def normalize_ym(raw: Any) -> Optional[str]:
    """«AAAA-MM», «AAAA-MM-DD» o «AAAA» → «AAAA-MM» (None si no se reconoce)."""
    if raw is None:
        return None
    s = str(raw).strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})(?:-\d{2})?", s)
    if m and 1 <= int(m.group(2)) <= 12:
        return f"{m.group(1)}-{m.group(2)}"
    if re.fullmatch(r"\d{4}", s):
        return f"{s}-01"
    return None


def parse_dates(raw_from: Any, raw_to: Any) -> tuple[str, str]:
    """Normaliza fechas propuestas por el LLM o aplica el rango por defecto."""
    df = normalize_ym(raw_from) or years_ago(5)
    dt = normalize_ym(raw_to) or current_month()
    if df > dt:
        df, dt = dt, df
    return df, dt


def number_words_to_digits(q: str) -> str:
    """«últimos seis meses» → «ultimos 6 meses» (texto ya normalizado)."""
    return _NUMBER_WORDS_RE.sub(
        lambda m: f"{m.group(1)} {NUMBER_WORDS[m.group(2)]} {m.group(3)}", q
    )


def _ordinal_period(n: int, unit: str, year: str) -> Optional[tuple[str, str]]:
    """(desde, hasta) de un trimestre o semestre numerado de un año."""
    if unit == "trimestre":
        return f"{year}-{3 * n - 2:02d}", f"{year}-{3 * n:02d}"
    if n > 2:
        return None
    return (f"{year}-01", f"{year}-06") if n == 1 else (f"{year}-07", f"{year}-12")


def _latest_month(month: str) -> str:
    """Último mes llamado así que ya ocurrió («julio» en octubre de 2026 → 2026-07)."""
    today = date.today()
    m = int(month)
    year = today.year if m <= today.month else today.year - 1
    return f"{year}-{m:02d}"


def _decade(token: str) -> Optional[int]:
    """«setenta» / «70» / «1970» / «'70» → 1970 (None si no es una década)."""
    t = token.strip("'’ ")
    if t in DECADE_WORDS:
        return 1900 + DECADE_WORDS[t]
    if re.fullmatch(r"(19|20)\d0", t):
        return int(t)
    if re.fullmatch(r"[2-9]0", t):
        return 1900 + int(t)
    return None


# ---------------------------------------------------------------------------
# Periodo explícito (reglas del idioma)
# ---------------------------------------------------------------------------


def detect_explicit_dates(text: str) -> Optional[tuple[str, str]]:
    """Rango que el texto fija explícitamente, o None si no reconoce ninguno."""
    q = normalize_text(text)
    today = current_month()
    current_year = date.today().year
    has_year = bool(_YEAR_RE.search(q))

    patterns: list[tuple[str, Any]] = [
        (
            r"este\s+ano|lo que va del?\s+ano",
            lambda m: (f"{current_year}-01", today),
        ),
        (
            # Con un año explícito, «el año anterior» es relativo a ese año («cada mes
            # de 2024 frente al mismo mes del año anterior»): manda el año escrito.
            r"ano pasado|ano anterior",
            lambda m: None if has_year else (f"{current_year - 1}-01", f"{current_year - 1}-12"),
        ),
        (
            r"\b(?:el\s+)?mes\s+(?:pasado|anterior)\b",
            lambda m: None if has_year else (months_ago(1), months_ago(1)),
        ),
        # «primer trimestre de 2024», «segundo semestre del 2023», «III trimestre 2022».
        (
            r"\b(" + "|".join(sorted(ORDINALS, key=len, reverse=True)) + r")\s+"
            r"(trimestre|semestre|mitad)\s+(?:de\s+|del\s+)?(?:ano\s+)?((?:19|20)\d{2})\b",
            lambda m: _ordinal_period(ORDINALS[m.group(1)], m.group(2), m.group(3)),
        ),
        # Décadas: «los años setenta», «la década de los ochenta», «los 90», «década de 1970».
        (
            r"\b(?:los\s+)?anos\s+('?[2-9]0(?!\d)|veinte|treinta|cuarenta|cincuenta|"
            r"sesenta|setenta|ochenta|noventa)\b"
            r"|\bdecada\s+(?:de\s+)?(?:los\s+)?((?:19|20)?\d0|veinte|treinta|cuarenta|"
            r"cincuenta|sesenta|setenta|ochenta|noventa)\b",
            lambda m: (
                (f"{d}-01", f"{d + 9}-12") if (d := _decade(m.group(1) or m.group(2))) else None
            ),
        ),
        # Relativos a hoy, salvo que haya un año escrito («la inflación de los últimos
        # doce meses a diciembre de 2024» es la de diciembre de 2024).
        (
            r"ultim[oa]s?\s+(\d+)\s*anos?",
            lambda m: None if has_year else (years_ago(int(m.group(1))), today),
        ),
        (
            r"ultim[oa]s?\s+(\d+)\s*meses?",
            lambda m: None if has_year else (months_ago(int(m.group(1))), today),
        ),
        (
            r"ultim[oa]s?\s+(\d+)\s*trimestres?",
            lambda m: None if has_year else (months_ago(3 * int(m.group(1))), today),
        ),
        # «la última semana», «este mes», «el último mes»: el mes más reciente.
        (
            r"\b(?:ultim[oa]|esta|este)\s+(?:semana|mes)\b",
            lambda m: None if has_year else (months_ago(1), today),
        ),
        (
            r"(?:desde|de)\s+(\d{4})\s+(?:hasta|a)\s+(\d{4})",
            lambda m: (f"{m.group(1)}-01", f"{m.group(2)}-12"),
        ),
        (
            r"entre\s+(?:el\s+)?(\d{4})\s+y\s+(?:el\s+)?(\d{4})",
            lambda m: (f"{m.group(1)}-01", f"{m.group(2)}-12"),
        ),
        (
            r"(?<!\d)((?:19|20)\d{2})\s+(?:a|al|hasta)\s+((?:19|20)\d{2})(?!\d)",
            lambda m: (f"{m.group(1)}-01", f"{m.group(2)}-12"),
        ),
        # Rango de meses: «desde enero de 2020 hasta junio de 2024».
        (
            rf"(?:desde|de|entre)\s+({_MONTH_ALT})\s+(?:de\s+|del\s+)?(\d{{4}})"
            rf"\s+(?:hasta|a|y)\s+({_MONTH_ALT})\s+(?:de\s+|del\s+)?(\d{{4}})",
            lambda m: (
                f"{m.group(2)}-{MONTHS_ES[m.group(1)]}",
                f"{m.group(4)}-{MONTHS_ES[m.group(3)]}",
            ),
        ),
        # Meses de un mismo año: «de enero a junio de 2025».
        (
            rf"(?:desde|de|entre)\s+({_MONTH_ALT})\s+(?:hasta|a|al|y)\s+({_MONTH_ALT})"
            rf"\s+(?:de\s+|del\s+)?(\d{{4}})",
            lambda m: (
                f"{m.group(3)}-{MONTHS_ES[m.group(1)]}",
                f"{m.group(3)}-{MONTHS_ES[m.group(2)]}",
            ),
        ),
        # Mes concreto: «diciembre de 2024», «en marzo 2023».
        (
            rf"\b({_MONTH_ALT})\s+(?:de|del)?\s*(\d{{4}})\b",
            lambda m: (
                f"{m.group(2)}-{MONTHS_ES[m.group(1)]}",
                f"{m.group(2)}-{MONTHS_ES[m.group(1)]}",
            ),
        ),
        # Cierre de un año: «a fines de 2023», «al cierre del 2022».
        (
            r"\b(?:fines|finales|cierre)\s+(?:de|del)\s+(?:ano\s+)?((?:19|20)\d{2})\b",
            lambda m: (f"{m.group(1)}-12", f"{m.group(1)}-12"),
        ),
        (
            # \b: sin él, «de» casaba dentro de «desde 2015» y daba solo ese año.
            r"\b(?:en|del?|ano)\s+(?:el\s+ano\s+)?(\d{4})(?!\s*-)",
            lambda m: (f"{m.group(1)}-01", f"{m.group(1)}-12"),
        ),
        (
            r"(\d{4})\s*[-–]\s*(\d{4})",
            lambda m: (f"{m.group(1)}-01", f"{m.group(2)}-12"),
        ),
        (r"desde\s+(\d{4})", lambda m: (f"{m.group(1)}-01", today)),
        (r"hasta\s+(\d{4})", lambda m: (years_ago(5), f"{m.group(1)}-12")),
        # Último recurso con año: un año suelto («IPC de Lima durante 2023»).
        (
            r"(?<!\d)((?:19|20)\d{2})(?!\d)",
            lambda m: (f"{m.group(1)}-01", f"{m.group(1)}-12"),
        ),
        # Sin año: meses relativos al presente. «desde julio» → del último julio a hoy;
        # «de enero a junio» → el último tramo así ya transcurrido.
        (
            rf"\b(?:desde|a partir de)\s+(?:el\s+mes\s+de\s+)?({_MONTH_ALT})\b",
            lambda m: None if has_year else (_latest_month(MONTHS_ES[m.group(1)]), today),
        ),
        (
            rf"\b(?:de|entre)\s+({_MONTH_ALT})\s+(?:a|al|hasta|y)\s+({_MONTH_ALT})\b",
            lambda m: None if has_year else _month_span_without_year(
                MONTHS_ES[m.group(1)], MONTHS_ES[m.group(2)]
            ),
        ),
    ]

    for src in (number_words_to_digits(q),):
        for pattern, extractor in patterns:
            m = re.search(pattern, src)
            if m:
                result = extractor(m)
                if isinstance(result, tuple) and len(result) == 2:
                    return result
    return None


def _month_span_without_year(m1: str, m2: str) -> tuple[str, str]:
    end = _latest_month(m2)
    year = int(end[:4]) - (1 if int(m1) > int(m2) else 0)
    return f"{year}-{m1}", end


def detect_dates_from_text(text: str) -> tuple[str, str]:
    """Rango del texto (relativo a hoy) o el rango por defecto."""
    return detect_explicit_dates(text) or default_range()


def has_explicit_year(text: str) -> bool:
    return bool(re.search(r"\d{4}", normalize_text(text)))


def has_relative_period(text: str) -> bool:
    q = number_words_to_digits(normalize_text(text))
    if re.search(
        r"ultim[oa]s?\s+\d+\s*(anos?|meses?|trimestres?)|\b(ultim[oa]|esta|este)\s+(semana|mes)\b",
        q,
    ):
        return True
    if re.search(r"este\s+ano|ano pasado|ano anterior|lo que va del?\s+ano|mes pasado", q):
        return True
    return detect_explicit_dates(text) is not None


# ---------------------------------------------------------------------------
# Expresiones que dependen de una entidad o evento (las resuelve la API)
# ---------------------------------------------------------------------------

# Pistas lingüísticas (no nombres): sustantivos de periodo político y de eventos.
_POLITICAL = r"gobierno|mandato|presidencia|gestion|administracion|regimen"
_EVENTS = (
    r"pandemia|cuarentena|confinamiento|covid(?:\s*-?\s*19)?|crisis|fenomeno|guerra|boom|"
    r"recesion|emergencia|huelga|paro|conflicto|vacancia|elecciones|superciclo|"
    r"estado de emergencia|nino costero|nino global"
)
_PREP = (
    r"durante|en|bajo|desde|hasta|antes\s+de|despues\s+de|tras|a\s+partir\s+de|con|"
    r"al\s+inicio\s+de|al\s+final\s+de|al\s+comienzo\s+de|al\s+cierre\s+de|a\s+lo\s+largo\s+de"
)
_ART = r"(?:(?:el|la|los|las|su|sus|del)\s+)?"
_QUAL = r"(?:(?:primer|primera|segundo|segunda|ultimo|ultima|actual|anterior|nuevo|nueva)\s+)?"
_ENTITY_RES = (
    # «durante el gobierno de X», «bajo el actual gobierno», «en la gestión de X».
    re.compile(
        rf"\b(?:{_PREP})\s+{_ART}{_QUAL}(?:{_POLITICAL})\b"
        rf"(?:\s+(?:de|del)\s+[^,.;?!]+|\s+(?:actual|anterior|saliente|entrante)\b[^,.;?!]*|"
        rf"(?=\s*[,.;?!]|\s*$))"
    ),
    re.compile(rf"\b{_ART}(?:actual|anterior|ultimo|ultima)\s+(?:{_POLITICAL}|presidente|presidenta)\b[^,.;?!]*"),
    # «durante la pandemia», «tras el fenómeno El Niño costero», «antes de la crisis».
    re.compile(rf"\b(?:{_PREP})\s+{_ART}{_QUAL}(?:{_EVENTS})\b[^,.;?!]*"),
    # «desde que asumió el presidente», «desde que empezó la guerra».
    re.compile(r"\b(?:desde|hasta|antes de|despues de)\s+que\s+[^,.;?!]+"),
)
# Sustantivos políticos seguidos de un nombre del catálogo, no de un periodo:
# «gasto del gobierno general», «ingresos del gobierno central».
_CATALOG_GOV_RE = re.compile(r"\bgobierno\s+(central|general|nacional|regional|local|es|s)\b")
_EXPR_CUT_RE = re.compile(
    r"\s+(?:y|e|vs\.?|versus|frente\s+a|comparad[oa]s?\s+con|contra|respecto\s+(?:a|al|de))\s+"
    r"(?:el|la|los|las)\s+(?!(?:gobierno|gestion|mandato|presidencia)\b)"
)


def find_entity_period_expression(text: str) -> Optional[str]:
    """Expresión temporal que depende de una entidad o evento externo, o None.

    Se reconoce por su forma (preposición + sustantivo de periodo o evento), sin listas
    de nombres: «durante el gobierno de Humala», «desde que asumió el actual
    presidente», «durante la pandemia», «tras el fenómeno El Niño costero».
    """
    q = normalize_text(text)
    q = re.sub(r"[¿?¡!\"«»]", " ", q)
    q = re.sub(r"\s+", " ", q).strip()
    best: Optional[re.Match[str]] = None
    for pat in _ENTITY_RES:
        for m in pat.finditer(q):
            span = m.group(0)
            if _CATALOG_GOV_RE.search(span) and not re.search(rf"(?:{_POLITICAL})\s+(?:de|del)\s", span):
                continue  # «en el gobierno general»: concepto del catálogo, no periodo
            if best is None or m.start() < best.start():
                best = m
    if best is None:
        return None
    expr = _EXPR_CUT_RE.split(best.group(0), maxsplit=1)[0]
    expr = re.sub(r"\s+", " ", expr).strip(" ,.;")
    return expr[:120] or None


def strip_entity_expression(text: str) -> str:
    """Texto sin la expresión de periodo por entidad (para extraer los conceptos)."""
    expr = find_entity_period_expression(text)
    if not expr:
        return text
    q = normalize_text(text)
    i = q.find(expr)
    if i < 0:
        return text
    return (text[:i] + " " + text[i + len(expr):]).strip()


# ---------------------------------------------------------------------------
# Periodo resuelto por la API + caché persistente
# ---------------------------------------------------------------------------


@dataclass
class ResolvedPeriod:
    expression: str
    date_from: str
    date_to: str
    label: str = ""
    ongoing: bool = False
    sources: list[dict] = field(default_factory=list)
    method: str = "web"  # web | modelo | cache
    resolved_at: str = ""
    expires_at: str = ""
    confidence: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "ResolvedPeriod":
        keys = cls.__dataclass_fields__.keys()
        return cls(**{k: d[k] for k in keys if k in d})


_CLOSED_TTL_DAYS = float(os.getenv("PERIOD_CACHE_TTL_DAYS", "30"))
_OPEN_TTL_DAYS = float(os.getenv("PERIOD_CACHE_OPEN_TTL_DAYS", "3"))
CACHE_DIR = DATA_DIR / "cache"
CACHE_FILE = CACHE_DIR / "periodos_entidades.json"
_file_lock = threading.Lock()


def cache_key(expression: str) -> str:
    q = normalize_text(expression)
    q = re.sub(r"[^a-z0-9 ]", " ", q)
    return re.sub(r"\s+", " ", q).strip()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _expired(entry: dict) -> bool:
    try:
        return datetime.fromisoformat(entry["expires_at"]) <= _now()
    except (KeyError, ValueError, TypeError):
        return True


def _read_file_cache() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_file_cache(key: str, entry: dict) -> None:
    with _file_lock:
        data = _read_file_cache()
        data[key] = entry
        # Se purgan las entradas vencidas al escribir (el archivo no crece sin límite).
        data = {k: v for k, v in data.items() if not _expired(v)}
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(CACHE_FILE)


async def _db_get(key: str) -> Optional[dict]:
    try:
        from app.core.db import get_session, is_db_available

        if not is_db_available():
            return None
        from sqlalchemy import select

        from app.core.models import EntityPeriodCache

        async with get_session() as session:
            row = (await session.execute(
                select(EntityPeriodCache).where(EntityPeriodCache.key == key)
            )).scalar_one_or_none()
            return json.loads(row.payload) if row else None
    except Exception as exc:  # la caché nunca debe romper la consulta
        debug(f"Caché de periodos (BD) no disponible: {type(exc).__name__}")
        return None


async def _db_put(key: str, entry: dict) -> bool:
    try:
        from app.core.db import get_session, is_db_available

        if not is_db_available():
            return False
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        from app.core.models import EntityPeriodCache

        expires = datetime.fromisoformat(entry["expires_at"]).replace(tzinfo=None)
        payload = json.dumps(entry, ensure_ascii=False)
        async with get_session() as session:
            ins = pg_insert(EntityPeriodCache).values(key=key, payload=payload, expires_at=expires)
            await session.execute(ins.on_conflict_do_update(
                index_elements=["key"], set_={"payload": payload, "expires_at": expires},
            ))
        return True
    except Exception as exc:
        debug(f"Caché de periodos (BD) no escrita: {type(exc).__name__}")
        return False


async def cache_get(expression: str) -> Optional[ResolvedPeriod]:
    key = cache_key(expression)
    entry = await _db_get(key)
    if entry is None or _expired(entry):
        entry = await asyncio.to_thread(lambda: _read_file_cache().get(key))
    if not entry or _expired(entry):
        return None
    period = ResolvedPeriod.from_dict(entry)
    if period.ongoing:
        # Un periodo en curso llega siempre hasta el mes actual.
        period.date_to = current_month()
    return period


async def cache_put(period: ResolvedPeriod) -> None:
    ttl = _OPEN_TTL_DAYS if period.ongoing else _CLOSED_TTL_DAYS
    period.resolved_at = _now().isoformat()
    period.expires_at = (_now() + timedelta(days=ttl)).isoformat()
    entry = period.to_dict()
    key = cache_key(period.expression)
    if not await _db_put(key, entry):
        await asyncio.to_thread(_write_file_cache, key, entry)


_PERIOD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "resoluble": {"type": "boolean"},
        "etiqueta": {"type": "string"},
        "desde": {"type": "string", "description": "AAAA-MM"},
        "hasta": {"type": "string", "description": "AAAA-MM; vacío si sigue en curso"},
        "en_curso": {"type": "boolean"},
        "confianza": {"type": "number"},
        "fuentes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {"titulo": {"type": "string"}, "url": {"type": "string"}},
                "required": ["titulo", "url"],
            },
        },
        "nota": {"type": "string"},
    },
    "required": ["resoluble", "etiqueta", "desde", "hasta", "en_curso", "confianza", "fuentes", "nota"],
}

_PERIOD_SYSTEM = """\
Resuelves expresiones temporales que dependen de personas, gobiernos o eventos (por \
ejemplo «durante el gobierno de …», «desde que asumió el actual presidente», «durante la \
pandemia») a un rango de meses. Usa la búsqueda web para verificar fechas de inicio y fin, \
sobre todo si el hecho puede ser reciente: no confíes solo en tu memoria. La consulta es \
sobre estadísticas del Perú publicadas por el BCRP, salvo que la expresión diga otra cosa.
Responde SOLO el JSON pedido:
- desde/hasta en formato AAAA-MM (mes de inicio y de fin, inclusive);
- si el periodo sigue en curso a la fecha de hoy: en_curso=true y hasta="";
- etiqueta: nombre de la entidad o del evento (p. ej. «Gobierno de …», «Pandemia de COVID-19 en el Perú»), sin el indicador económico de la consulta;
- fuentes: 1 a 3 páginas consultadas (título y URL);
- si la expresión es ambigua o no puedes verificarla: resoluble=false y explica en nota.
"""


def _validate_resolution(data: dict, expression: str) -> Optional[ResolvedPeriod]:
    if not isinstance(data, dict) or not data.get("resoluble"):
        return None
    df = normalize_ym(data.get("desde"))
    ongoing = bool(data.get("en_curso"))
    dt = current_month() if ongoing else normalize_ym(data.get("hasta"))
    if not df or not dt:
        return None
    today = current_month()
    if df > today or df < "1900-01":
        return None
    dt = min(dt, today)
    if df > dt:
        return None
    sources = []
    for s in data.get("fuentes") or []:
        url = str((s or {}).get("url") or "").strip()
        if url.startswith("http"):
            sources.append({"title": str(s.get("titulo") or "")[:200], "url": url[:500]})
    try:
        confidence = float(data.get("confianza") or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    return ResolvedPeriod(
        expression=expression,
        date_from=df,
        date_to=dt,
        label="".join(ch for ch in str(data.get("etiqueta") or expression) if ch.isprintable())[:160],
        ongoing=ongoing,
        sources=sources[:3],
        confidence=max(0.0, min(1.0, confidence)),
    )


def _usage(response: Any) -> dict[str, int]:
    u = getattr(response, "usage", None)
    if not u:
        return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    prompt = int(getattr(u, "input_tokens", 0) or getattr(u, "prompt_tokens", 0) or 0)
    completion = int(getattr(u, "output_tokens", 0) or getattr(u, "completion_tokens", 0) or 0)
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": int(getattr(u, "total_tokens", 0) or prompt + completion),
    }


def _response_sources(response: Any) -> list[dict]:
    """Citas URL que la herramienta web_search adjunta a la respuesta."""
    out: list[dict] = []
    for item in getattr(response, "output", None) or []:
        for part in getattr(item, "content", None) or []:
            for ann in getattr(part, "annotations", None) or []:
                url = getattr(ann, "url", None)
                if url:
                    out.append({"title": str(getattr(ann, "title", "") or "")[:200], "url": url})
    return out


async def _llm_resolve(expression: str, query_text: str) -> tuple[Optional[ResolvedPeriod], dict]:
    """Una llamada al LLM con búsqueda web; si la herramienta falla, sin ella."""
    from app.nlq.llm_orchestrator import get_openai_client, openai_model

    client = get_openai_client()
    user = (
        f"Fecha de hoy: {date.today().isoformat()}\n"
        f"Expresión temporal: «{expression}»\n"
        f"Consulta completa del usuario: «{query_text.strip()}»"
    )
    model = os.getenv("OPENAI_PERIOD_MODEL", "").strip() or openai_model()
    fmt = {"type": "json_schema", "name": "periodo_entidad", "schema": _PERIOD_SCHEMA, "strict": True}
    try:
        response = await client.responses.create(
            model=model,
            tools=[{"type": "web_search", "search_context_size": "low"}],
            tool_choice="required",  # verificar con la web, no solo con la memoria del modelo
            input=[
                {"role": "system", "content": _PERIOD_SYSTEM},
                {"role": "user", "content": user},
            ],
            text={"format": fmt},
            timeout=float(os.getenv("OPENAI_WEB_SEARCH_TIMEOUT_S", "45")),
        )
        data = json.loads(getattr(response, "output_text", "") or "{}")
        period = _validate_resolution(data, expression)
        if period is not None:
            period.method = "web"
            if not period.sources:
                period.sources = _response_sources(response)[:3]
            if not period.sources:
                # Sin fuentes no hay verificación: no se usa ni se guarda en la caché.
                warn(f"Periodo «{expression}» sin fuentes verificables; se pedirá el rango.")
                period = None
        return period, _usage(response)
    except Exception as exc:
        from app.nlq.llm_orchestrator import is_provider_error

        if is_provider_error(exc):
            raise
        warn(f"Resolución de periodo con búsqueda web no disponible ({type(exc).__name__}); "
             "se intenta sin ella.")
    response = await client.chat.completions.create(
        model=model,
        temperature=0,
        max_tokens=400,
        messages=[
            {"role": "system", "content": _PERIOD_SYSTEM},
            {"role": "user", "content": user},
        ],
        response_format={"type": "json_schema", "json_schema": {
            "name": "periodo_entidad", "schema": _PERIOD_SCHEMA, "strict": True,
        }},
    )
    data = json.loads(response.choices[0].message.content or "{}")
    period = _validate_resolution(data, expression)
    if period is not None and period.ongoing:
        # Sin búsqueda web no se acepta un periodo en curso: la memoria del modelo no
        # sabe quién gobierna hoy.
        period = None
    if period is not None:
        period.method = "modelo"
    return period, _usage(response)


async def resolve_entity_period(
    expression: str, query_text: str = "", *, llm_available: Optional[bool] = None
) -> tuple[Optional[ResolvedPeriod], dict]:
    """Rango de meses de una expresión que depende de una entidad o evento.

    Orden: caché persistente → LLM con búsqueda web (y se guarda) → None. Devuelve
    también el uso de tokens de la llamada (vacío si vino de la caché).
    """
    usage: dict = {}
    cached = await cache_get(expression)
    if cached is not None:
        cached.method = "cache"
        return cached, usage
    if llm_available is None:
        from app.nlq.llm_orchestrator import is_openai_available

        llm_available = is_openai_available()
    if not llm_available:
        return None, usage
    t0 = time.monotonic()
    try:
        period, usage = await _llm_resolve(expression, query_text or expression)
    except Exception as exc:
        warn(f"No se pudo resolver el periodo «{expression}»: {type(exc).__name__}: {exc}")
        return None, usage
    debug(f"Periodo «{expression}» → {period and (period.date_from, period.date_to)} "
          f"en {int((time.monotonic() - t0) * 1000)} ms")
    if period is not None:
        await cache_put(period)
    return period, usage
