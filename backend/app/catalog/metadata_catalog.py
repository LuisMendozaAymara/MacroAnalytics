"""Catálogo CSV BCRP — carga, búsqueda y metadatos por código."""

from __future__ import annotations

import csv
import os
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

from app.paths import DATA_DIR

DEFAULT_CSV = DATA_DIR / "BCRPData-metadata.csv"

# Número de series «destacadas» (portada, relleno de candidatos). Ya no hay una lista
# fija de códigos: se eligen del propio catálogo (ver ``MetadataCatalog.list_featured``).
FEATURED_COUNT = 6

HEADER_FIELD_HINTS: dict[str, tuple[str, ...]] = {
    "code": ("codigo de serie", "codigo serie", "code"),
    "category": ("categoria de serie", "categoria serie", "category"),
    "group": ("grupo de serie", "grupo serie", "group"),
    "name": ("nombre de serie", "nombre serie", "name"),
    "description": ("descripcion de la serie", "descripcion serie", "description"),
    "unit": ("unidad de medida", "unit"),
    "scale": ("escala", "scale"),
    "geography": ("geografia", "geography"),
    "source": ("fuente", "source"),
    "frequency": ("frecuencia", "frequency"),
    "updated": ("fecha de actualizacion", "updated"),
    "date_start": ("fecha de inicio", "fecha inicio", "start"),
    "date_end": ("fecha de fin", "fecha fin", "end"),
}

# Geografía del CSV («Geografía (País, Región de Perú)»): RE = serie regional
# (departamental), PE = país. Vacía en buena parte del catálogo.
GEO_REGIONAL = "RE"
GEO_COUNTRY = "PE"

REQUIRED_FIELDS = ("code", "name")


@dataclass(frozen=True)
class SeriesMeta:
    code: str
    name: str
    name_short: str
    category: str
    category_label: str
    group: str
    unit: str
    frequency: str
    value_kind: str
    date_start: str
    date_end: str
    source: str
    # Columnas del CSV que antes se ignoraban (con valor por defecto para no romper a
    # quien construye SeriesMeta a mano).
    geography: str = ""  # RE (regional) | PE (país) | ""
    description: str = ""
    updated: str = ""  # «Fecha de actualización» del catálogo (AAAA-MM-DD)

    @property
    def is_regional(self) -> bool:
        return self.geography == GEO_REGIONAL

    def to_api_dict(self) -> dict:
        return {
            "code": self.code,
            "name": self.name,
            "name_short": self.name_short,
            "category": self.category,
            "category_label": self.category_label,
            "group": self.group,
            "unit": self.unit,
            "frequency": self.frequency,
            "value_kind": self.value_kind,
            "date_start": self.date_start,
            "date_end": self.date_end,
            "geography": self.geography,
            "source": self.source,
        }


def _normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", text.lower().strip())


def _slug(text: str) -> str:
    text = _normalize_text(text)
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_") or "otros"


def _cell(row: list[str], index: Optional[int]) -> str:
    if index is None or index >= len(row):
        return ""
    return row[index].strip()


def _normalize_header_label(label: str) -> str:
    return _normalize_text(label.replace("\ufeff", ""))


def _detect_columns(header: list[str]) -> dict[str, int]:
    """Mapea campos lógicos a índices según los títulos del CSV."""
    normalized = [_normalize_header_label(col) for col in header]
    columns: dict[str, int] = {}

    for field, hints in HEADER_FIELD_HINTS.items():
        for idx, label in enumerate(normalized):
            # El CSV del BCRP termina en «;»: la última columna no tiene título y
            # «"" in hint» casaría con cualquier campo.
            if not label or idx in columns.values():
                continue
            if any(hint in label or label in hint for hint in hints):
                columns[field] = idx
                break

    missing = [field for field in REQUIRED_FIELDS if field not in columns]
    if missing:
        raise ValueError(
            "No se reconocieron columnas obligatorias en el CSV BCRP: "
            f"{', '.join(missing)}. Encabezado: {header[:8]}"
        )
    return columns


# Puntos básicos: «(pbs)», «pbs», «puntos básicos». Son niveles (p. ej. el spread
# EMBIG = 150 pbs) aunque el grupo diga «variación en pbs»; no son porcentajes.
_BASIS_POINTS_RE = re.compile(r"\bpbs?\b|\bpuntos? basicos?\b|\bbasis points?\b")


def _is_basis_points(name: str, group: str) -> bool:
    return bool(_BASIS_POINTS_RE.search(_normalize_text(f"{group} {name}")))


# Paréntesis final del nombre BCRP que expresa una unidad: «(¢US$ por libras)»,
# «(millones S/)», «(US$ por onzas troy)». Se exige un término de medida para no
# confundirlo con aclaraciones como «(moneda nacional)» o «(Arequipa)».
_PAREN_UNIT_RE = re.compile(r"\(([^()]{1,40})\)\s*$")
_UNIT_TERMS_RE = re.compile(
    r"us\$|s/|¢|%|\bmill|\bmiles\b|\bmiles de\b|tonelad|\btm[sf]?\b|barril|libra|onza|"
    r"\bkg\b|kilo|gramo|litro|galon|\bm3\b|metro|hectar|\bgwh\b|\bmwh\b|\bkwh\b|"
    r"puntos|indice|unidades|personas|dias|\btasa\b"
)


_RATE_RE = re.compile(r"\btasas? de (interes|referencia|encaje)\b|\btasa de la politica monetaria\b")


def unit_from_name(name: str) -> str:
    """Unidad tomada del paréntesis final del nombre, o "" si no parece una unidad."""
    m = _PAREN_UNIT_RE.search(name or "")
    if not m:
        return ""
    raw = m.group(1).strip()
    return raw if _UNIT_TERMS_RE.search(_normalize_text(raw)) or "$" in raw or "¢" in raw else ""


def _infer_unit(name: str, group: str, unit_col: str) -> str:
    if unit_col:
        return unit_col
    if _is_basis_points(name, group):
        return "pbs"
    # Normalizado (sin tildes): «variación»/«índice» del CSV deben coincidir.
    combined = _normalize_text(f"{group} {name}")
    if "s/. por us" in combined or "s/ por us" in combined:
        return "S/. / USD"
    if "%" in name or "var%" in combined or "variacion porcentual" in combined:
        return "%"
    if "indice" in combined:
        return "Índice"
    paren = unit_from_name(name) or unit_from_name(group)
    if paren:
        return paren
    # Las tasas de interés y de encaje se publican en porcentaje.
    if _RATE_RE.search(combined):
        return "%"
    return "—"


def _infer_value_kind(name: str, group: str) -> str:
    if _is_basis_points(name, group):
        # «variación en pbs» describe la unidad, no una tasa de variación.
        return "level"
    blob = _normalize_text(f"{group} {name}")
    if "var%" in blob or "variacion" in blob:
        if "12 meses" in blob:
            return "annual_pct"
        if "acumulad" in blob:
            return "cumulative_pct"
        if "mensual" in blob:
            return "monthly_pct"
        return "monthly_pct"
    if re.search(r"\b%\b", name) and ("vari" in blob or "var " in blob):
        return "monthly_pct"
    return "level"


def refine_unit_and_kind(name: str, group: str, unit: str, value_kind: str) -> tuple[str, str]:
    """
    Corrige metadatos ya guardados (p. ej. en Supabase) que se clasificaron con
    la versión anterior, que no reconocía «variación» con tilde: series en
    variación porcentual quedaban como «level» y sin unidad.
    """
    if _is_basis_points(name, group):
        # Versiones anteriores las guardaron como «monthly_pct» con unidad «%».
        if unit in ("", "—", "-", "%"):
            unit = "pbs"
        return unit, "level"
    kind = _infer_value_kind(name, group) if value_kind == "level" else value_kind
    if kind != "level" and unit in ("", "—", "-"):
        unit = "%"
    if unit in ("", "—", "-"):
        unit = _infer_unit(name, group, "")
        if unit == "—":
            unit = "—"
    return unit, kind


def _end_year(raw: str) -> int:
    """Año de una fecha del catálogo («Dic-2025», «T4-2025», «2025»); 0 si no se lee."""
    m = re.search(r"(\d{4})\s*$", raw or "")
    return int(m.group(1)) if m else 0


def normalize_geography(raw: str, code: str = "") -> str:
    """«RE»/«PE» del CSV. Si falta (filas importadas antes de guardar la columna), se
    usa la convención de códigos del BCRP: las series regionales empiezan por «RD»
    (en el CSV vigente RE ⇔ prefijo RD en las 4 764 filas)."""
    value = (raw or "").strip().upper()
    if value in (GEO_REGIONAL, GEO_COUNTRY):
        return value
    if code.upper().startswith("RD"):
        return GEO_REGIONAL
    return ""


def _clean_description(raw: str) -> str:
    """La «Descripción» a veces trae solo un enlace al PDF genérico de la API: se omite."""
    text = (raw or "").strip()
    if not text or text.lower().startswith("http"):
        return ""
    return text


def _normalize_frequency(raw: str) -> str:
    f = _normalize_text(raw)
    mapping = {
        "mensual": "mensual",
        "diaria": "diaria",
        "diario": "diaria",
        "trimestral": "trimestral",
        "anual": "anual",
        "semestral": "semestral",
    }
    return mapping.get(f, f or "desconocida")


def _search_score(meta: SeriesMeta, query_norm: str, tokens: list[str]) -> int:
    code = meta.code.lower()
    haystack = _normalize_text(
        " ".join([meta.code, meta.name, meta.name_short, meta.group, meta.category_label])
    )
    cat_group = _normalize_text(f"{meta.category_label} {meta.group}")
    name_blob = _normalize_text(f"{meta.name_short} {meta.group} {meta.name}")

    score = 0

    if query_norm == code:
        score += 1000
    elif code.startswith(query_norm) and len(query_norm) >= 3:
        score += 900
    elif query_norm in code:
        score += 850

    if query_norm in haystack:
        score += 700

    if query_norm in cat_group:
        score += 250

    if tokens:
        matched = sum(1 for token in tokens if token in haystack)
        if matched == len(tokens):
            score += 500 + matched * 15
        elif matched > 0:
            score += 150 + matched * 20

        matched_cat = sum(1 for token in tokens if token in cat_group)
        score += matched_cat * 35

        matched_name = sum(1 for token in tokens if token in name_blob)
        score += matched_name * 45

        if tokens and matched_name == len(tokens):
            score += 120

        for i in range(len(tokens) - 1):
            phrase = f"{tokens[i]} {tokens[i + 1]}"
            if phrase in haystack:
                score += 90
            if phrase in cat_group:
                score += 60

    return score


class MetadataCatalog:
    def __init__(
        self,
        *,
        records: dict[str, SeriesMeta],
        categories: dict[str, str],
        columns: dict[str, int],
        source: str,
        header: list[str] | None = None,
    ):
        self._by_code = records
        self._categories = categories
        self._columns = columns
        self._source = source
        self._header = header or []

    @classmethod
    def from_csv(cls, csv_path: Path) -> "MetadataCatalog":
        records, categories, columns, header = parse_csv_file(csv_path)
        return cls(
            records=records,
            categories=categories,
            columns=columns,
            source=str(csv_path),
            header=header,
        )

    @classmethod
    def from_records(
        cls,
        records: dict[str, SeriesMeta],
        *,
        categories: dict[str, str],
        columns: dict[str, int],
        source: str,
    ) -> "MetadataCatalog":
        return cls(
            records=records,
            categories=categories,
            columns=columns,
            source=source,
        )

    @property
    def source(self) -> str:
        return self._source

    @property
    def csv_path(self) -> Path:
        """Compatibilidad: ruta CSV o etiqueta Supabase."""
        if self._source.endswith(".csv") or Path(self._source).suffix == ".csv":
            return Path(self._source)
        return Path("series_metadata (Supabase)")

    @property
    def source_label(self) -> str:
        if self._source.startswith("supabase:"):
            return "Supabase · series_metadata"
        return Path(self._source).name

    @property
    def size(self) -> int:
        return len(self._by_code)

    @property
    def columns(self) -> dict[str, int]:
        return dict(self._columns)

    def get(self, code: str) -> Optional[SeriesMeta]:
        key = code.strip().upper()
        meta = self._by_code.get(key)
        if meta is None and ":" in key:
            # Series de otras fuentes (Banco Mundial, FMI, MEF, INEI): «WB:NY.GDP.PCAP.KD:PER».
            # No entran en ``iter_series`` (el ranker y los temas del BCRP no cambian), pero
            # se validan, grafican y etiquetan como cualquier serie del catálogo.
            try:
                from app.sources.catalog import get_external_catalog

                meta = get_external_catalog().meta_for(key)
            except Exception:
                meta = None
        return meta

    def require(self, code: str) -> SeriesMeta:
        meta = self.get(code)
        if not meta:
            raise KeyError(f"Serie '{code}' no está en el catálogo de metadatos BCRP.")
        return meta

    def list_categories(self) -> list[dict]:
        return [
            {"id": slug, "label": label}
            for slug, label in sorted(self._categories.items(), key=lambda x: x[1])
        ]

    def iter_series(self):
        """Itera los metadatos (orden del catálogo)."""
        return iter(self._by_code.values())

    @property
    def latest_end_year(self) -> int:
        """Año de fin más reciente del catálogo (referencia «actual» de los metadatos).

        Se calcula una vez: las penalizaciones por antigüedad son relativas a la fecha
        de corte del propio catálogo, no a años fijos escritos en el código.
        """
        cached = getattr(self, "_latest_end_year", None)
        if cached is None:
            years = [_end_year(m.date_end) for m in self._by_code.values()]
            cached = max((y for y in years if y), default=0)
            self._latest_end_year = cached
        return cached

    def list_featured(self, limit: int = FEATURED_COUNT) -> list[SeriesMeta]:
        """Series destacadas derivadas del catálogo (panorama de referencia).

        Antes era una lista fija de seis códigos; ahora salen del ranker de series de
        referencia (popularidad real si la hay, o el panorama configurado como datos).
        """
        try:
            from app.catalog.series_ranker import featured_series

            return featured_series(self, limit=limit)
        except Exception:
            return []

    def search(
        self,
        query: str = "",
        *,
        q: Optional[str] = None,
        category: Optional[str] = None,
        frequency: Optional[str] = None,
        limit: int = 50,
    ) -> list[SeriesMeta]:
        """Busca series por código o texto. Acepta `query` o alias `q` (API)."""
        raw_query = (q if q is not None else query).strip()
        query_norm = _normalize_text(raw_query)
        tokens = [t for t in re.split(r"\W+", query_norm) if len(t) >= 2]
        limit = max(1, min(limit, 200))

        scored: list[tuple[int, SeriesMeta]] = []

        for meta in self._by_code.values():
            if category and meta.category != category:
                continue
            if frequency and meta.frequency != frequency:
                continue

            if query_norm:
                score = _search_score(meta, query_norm, tokens)
                if score <= 0:
                    continue
                scored.append((score, meta))
            else:
                scored.append((0, meta))

        latest = self.latest_end_year

        def _tiebreak(item: tuple[int, "SeriesMeta"]) -> tuple[int, int, str]:
            score, meta = item
            # Prioridad de frecuencia: mensual > trimestral > anual > diaria > otras
            freq_rank = {"mensual": 0, "trimestral": 1, "anual": 2, "diaria": 3}.get(
                meta.frequency, 4
            )
            # Penalizar series con fecha de fin antigua RELATIVA al corte del catálogo
            # (antes: años fijos 2020/2010 que envejecían con el tiempo).
            end_year = _end_year(meta.date_end)
            if not end_year or not latest:
                age_penalty = 1
            else:
                lag = latest - end_year
                age_penalty = 1 if lag <= 5 else 2 if lag <= 15 else 3
            return (-score, freq_rank * age_penalty, meta.code)

        scored.sort(key=_tiebreak)
        return [meta for _, meta in scored[:limit]]


def parse_csv_file(csv_path: Path) -> tuple[dict[str, SeriesMeta], dict[str, str], dict[str, int], list[str]]:
    """Lee el CSV BCRP y devuelve registros, categorías, columnas y encabezado."""
    if not csv_path.is_file():
        raise FileNotFoundError(
            f"No se encontró el CSV de metadatos: {csv_path}. "
            "Descárguelo desde BCRPData o impórtelo a Supabase."
        )

    records: dict[str, SeriesMeta] = {}
    categories: dict[str, str] = {}

    with csv_path.open(encoding="latin-1", newline="") as f:
        reader = csv.reader(f, delimiter=";")
        header = next(reader, None) or []
        if not header:
            raise ValueError("CSV de metadatos vacío.")

        columns = _detect_columns(header)

        for row in reader:
            code = _cell(row, columns.get("code")).upper()
            name = _cell(row, columns.get("name"))
            if not code or not name:
                continue

            category_label = _cell(row, columns.get("category"))
            group = _cell(row, columns.get("group"))
            category = _slug(category_label or group or "otros")
            categories[category] = category_label or category

            unit = _infer_unit(name, group, _cell(row, columns.get("unit")))
            frequency = _normalize_frequency(_cell(row, columns.get("frequency")))
            full_name = f"{group} — {name}" if group else name
            short = name if len(name) <= 60 else name[:57] + "…"

            records[code] = SeriesMeta(
                code=code,
                name=full_name,
                name_short=short,
                category=category,
                category_label=category_label or category,
                group=group,
                unit=unit,
                frequency=frequency,
                value_kind=_infer_value_kind(name, group),
                date_start=_cell(row, columns.get("date_start")),
                date_end=_cell(row, columns.get("date_end")),
                source=_cell(row, columns.get("source")) or "BCRP",
                geography=normalize_geography(_cell(row, columns.get("geography")), code),
                description=_clean_description(_cell(row, columns.get("description"))),
                updated=_cell(row, columns.get("updated")),
            )

    return records, categories, columns, header


_catalog_singleton: MetadataCatalog | None = None


def set_catalog(catalog: MetadataCatalog) -> None:
    global _catalog_singleton
    _catalog_singleton = catalog
    get_catalog.cache_clear()


@lru_cache(maxsize=1)
def get_catalog(csv_path: Optional[str] = None) -> MetadataCatalog:
    if _catalog_singleton is not None:
        return _catalog_singleton
    path = Path(csv_path or os.environ.get("BCRP_METADATA_CSV", DEFAULT_CSV))
    catalog = MetadataCatalog.from_csv(path)
    set_catalog(catalog)
    return catalog


def reload_catalog(csv_path: Optional[str] = None) -> MetadataCatalog:
    """Recarga el catálogo (p. ej. tras reimportar en Supabase)."""
    get_catalog.cache_clear()
    global _catalog_singleton
    _catalog_singleton = None
    return get_catalog(csv_path)
