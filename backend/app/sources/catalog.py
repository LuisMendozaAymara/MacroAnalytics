"""Catálogo de las fuentes externas (Banco Mundial, FMI, MEF, INEI) en memoria.

- Los catálogos se guardan como JSON por proveedor. La semilla versionada está en
  ``data/catalogos/`` y las actualizaciones automáticas escriben en
  ``data/cache/catalogos/`` (no versionado); se carga la más reciente de las dos.
- Las entradas son de nivel INDICADOR; las series por país se derivan de ellas
  (``WB:NY.GDP.PCAP.KD:CHL``) y se exponen como ``SeriesMeta`` para que el resto del
  sistema (validación, cobertura, gráficos, etiquetas) las trate igual que las del BCRP.
- Búsqueda léxica BM25 por indicador (nombre, unidad, temas, descripción), con las
  equivalencias del vocabulario del planificador («PIB» → «PBI»), y cobertura del concepto
  por el nombre para decidir si una fuente responde con claridad.
"""
from __future__ import annotations

import json
import math
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Optional

from app.paths import DATA_DIR
from app.sources.base import (
    EXTERNAL_PROVIDERS,
    HOME_COUNTRY,
    ExternalIndicator,
    load_config,
    norm,
    split_code,
)

SEED_DIR = DATA_DIR / "catalogos"
CACHE_DIR = DATA_DIR / "cache" / "catalogos"
PROVIDER_FILES = {"WB": "wb.json", "IMF": "imf.json", "MEF": "mef.json", "INEI": "inei.json"}
COUNTRIES_FILE = "paises.json"

PROVIDER_LABELS = {
    "BCRP": "Banco Central de Reserva del Perú",
    "WB": "Banco Mundial (WDI)",
    "IMF": "FMI",
    "MEF": "MEF (datos abiertos)",
    "INEI": "INEI",
}
# Nombre corto de la institución (textos para el usuario: «según el Banco Mundial»).
PROVIDER_SHORT = {"BCRP": "BCRP", "WB": "Banco Mundial", "IMF": "FMI", "MEF": "MEF", "INEI": "INEI"}


def _read_json(path: Path) -> Optional[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _newest(name: str, *, seed_only: bool = False) -> Optional[dict]:
    """El JSON más reciente entre la caché de actualizaciones y la semilla versionada."""
    best: Optional[dict] = None
    for base in ((SEED_DIR,) if seed_only else (CACHE_DIR, SEED_DIR)):
        data = _read_json(base / name)
        if data is None:
            continue
        if best is None or str(data.get("generado", "")) > str(best.get("generado", "")):
            best = data
    return best


def write_provider_file(provider: str, payload: dict, *, seed: bool = False) -> Path:
    base = SEED_DIR if seed else CACHE_DIR
    base.mkdir(parents=True, exist_ok=True)
    name = PROVIDER_FILES.get(provider, COUNTRIES_FILE if provider == "PAISES" else f"{provider.lower()}.json")
    path = base / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=False), encoding="utf-8")
    tmp.replace(path)
    return path


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# ---------------------------------------------------------------------------
# Tokens de búsqueda (mismas reglas que el ranker del catálogo BCRP)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _equivalences() -> tuple[tuple[re.Pattern[str], str], ...]:
    pairs: dict[str, str] = {}
    try:
        from app.catalog.series_ranker import vocabulary

        for pat, rep in vocabulary().equivalences:
            pairs[pat.pattern] = rep
    except Exception:
        pass
    out = [(re.compile(p), r) for p, r in pairs.items()]
    for k, v in (load_config().get("equivalencias_busqueda") or {}).items():
        out.append((re.compile(rf"\b{re.escape(norm(k))}\b"), norm(v)))
    out.sort(key=lambda t: len(t[0].pattern), reverse=True)
    return tuple(out)


def search_tokens(text: str) -> list[str]:
    from app.catalog.series_ranker import tokens

    t = norm(text)
    for pat, rep in _equivalences():
        t = pat.sub(rep, t)
    return tokens(t)


_PARENS = re.compile(r"\([^()]*\)")


@lru_cache(maxsize=1)
def _filler() -> frozenset[str]:
    from app.catalog.series_ranker import tokens

    words = load_config().get("palabras_relleno") or []
    return frozenset(t for w in words for t in tokens(w))


def concept_tokens(text: str) -> set[str]:
    """Palabras de contenido del concepto (sin relleno de la pregunta ni números)."""
    return {t for t in search_tokens(text) if t not in _filler() and not t.isdigit()}


def _query_tokens(text: str) -> list[str]:
    """Tokens de la consulta + sinónimos del vocabulario («inflación» → «IPC»)."""
    toks = search_tokens(text)
    try:
        from app.catalog.series_ranker import tokens, vocabulary

        syn = vocabulary().synonyms
        q = norm(text)
        extra: list[str] = []
        for key, alts in syn.items():
            if re.search(rf"\b{re.escape(key)}\b", q):
                for a in alts:
                    extra.extend(tokens(a))
        toks = toks + [t for t in extra if t not in toks]
    except Exception:
        pass
    return toks


# ---------------------------------------------------------------------------
# Catálogo
# ---------------------------------------------------------------------------


@dataclass
class ExternalHit:
    key: str  # PROVEEDOR:INDICADOR
    score: float
    coverage: float  # fracción (IDF) de las palabras del concepto en el núcleo del nombre
    bm25: float = 0.0
    coverage_full: float = 0.0  # ídem con la unidad del nombre («% del PIB»)


class ExternalCatalog:
    def __init__(self, indicators: list[ExternalIndicator], countries: dict[str, str],
                 generated: dict[str, str] | None = None):
        self.indicators: dict[str, ExternalIndicator] = {i.key: i for i in indicators}
        self.countries = {k.upper(): v for k, v in countries.items()}
        self.countries.setdefault(HOME_COUNTRY, "Perú")
        self.generated = dict(generated or {})
        self._meta_cache: dict[str, object] = {}
        self._bm25 = None
        self._keys: list[str] = []
        self._name_toks: dict[str, frozenset[str]] = {}
        self._lock = threading.Lock()
        self._idf: dict[str, float] = {}
        self._idf_missing = 1.0
        self._core_toks: dict[str, frozenset[str]] = {}

    # -- consulta por código ------------------------------------------------
    @property
    def size(self) -> int:
        return len(self.indicators)

    def counts(self) -> dict[str, int]:
        out = {p: 0 for p in EXTERNAL_PROVIDERS}
        for ind in self.indicators.values():
            out[ind.provider] = out.get(ind.provider, 0) + 1
        return out

    def indicator(self, code_or_key: str) -> Optional[ExternalIndicator]:
        provider, ind, _country = split_code(code_or_key)
        if provider == "BCRP":
            return None
        return self.indicators.get(f"{provider}:{ind}".upper())

    def country_name(self, iso3: str) -> str:
        return self.countries.get((iso3 or "").upper(), iso3)

    def meta_for(self, code: str):
        """``SeriesMeta`` de una serie externa (``None`` si el indicador o el país no existen)."""
        key = (code or "").strip().upper()
        if key in self._meta_cache:
            return self._meta_cache[key]
        meta = self._build_meta(key)
        self._meta_cache[key] = meta
        return meta

    def _build_meta(self, code: str):
        from app.catalog.metadata_catalog import SeriesMeta, _slug

        ind = self.indicator(code)
        if ind is None:
            return None
        provider, _i, country = split_code(code)
        if country not in self.countries or not ind.supports(country):
            return None
        cname = self.country_name(country)
        start, end = (ind.coverage.get(country) or ["", ""])[:2] if ind.coverage.get(country) else ("", "")
        name = f"{ind.name} - {cname}"
        category_label = ind.category or PROVIDER_SHORT.get(provider, provider)
        return SeriesMeta(
            code=f"{provider}:{ind.id}:{country}".upper(),
            name=f"{ind.source_label}: {name}",
            name_short=name,
            category=_slug(f"{provider} {category_label}"),
            category_label=category_label,
            group=ind.source_label,
            unit=ind.unit or "—",
            frequency=ind.frequency or "anual",
            value_kind=ind.value_kind or "level",
            date_start=str(start or ""),
            date_end=str(end or ""),
            source=ind.source_label or PROVIDER_LABELS.get(provider, provider),
            geography=country,
            description=ind.description,
            updated=ind.updated,
        )

    # -- búsqueda -------------------------------------------------------------
    def _doc_text(self, ind: ExternalIndicator) -> str:
        parts = [ind.name] * 3 + [ind.name_en] * 2 + [ind.unit, ind.category, " ".join(ind.topics),
                                                         (ind.description or "")[:300]]
        return " ".join(p for p in parts if p)

    def _ensure_index(self) -> None:
        if self._bm25 is not None or not self.indicators:
            return
        with self._lock:
            if self._bm25 is not None:
                return
            from rank_bm25 import BM25Okapi

            keys = sorted(self.indicators)
            docs = [search_tokens(self._doc_text(self.indicators[k])) for k in keys]
            self._name_toks = {
                k: frozenset(search_tokens(f"{self.indicators[k].name} {self.indicators[k].name_en}"))
                for k in keys
            }
            # Núcleo del nombre sin paréntesis: «Ahorro interno bruto (% del PIB)» no nombra
            # el PBI; «PIB (US$ a precios actuales)» sí.
            self._core_toks = {
                k: frozenset(search_tokens(_PARENS.sub(" ", f"{self.indicators[k].name} {self.indicators[k].name_en}"
                                                       + self._tags(self.indicators[k]))))
                for k in keys
            }
            self._keys = keys
            df: dict[str, int] = {}
            for toks in self._name_toks.values():
                for t in toks:
                    df[t] = df.get(t, 0) + 1
            n = len(keys)
            # IDF de las palabras en los NOMBRES: «precio» o «tasa» pesan poco en la
            # cobertura del concepto; «vivienda» (ausente) o «esperanza» pesan mucho.
            self._idf = {t: math.log((n + 1) / (c + 1)) + 1.0 for t, c in df.items()}
            self._idf_missing = math.log(n + 1) + 1.0
            self._bm25 = BM25Okapi([d or ["_"] for d in docs])

    def search(
        self,
        text: str,
        *,
        providers: Optional[tuple[str, ...]] = None,
        country: Optional[str] = None,
        k: int = 10,
        dense_rank: Optional[list[str]] = None,
    ) -> list[ExternalHit]:
        """Indicadores para un concepto, ordenados por pertinencia.

        Puntaje = 0,55·cobertura del concepto por el nombre + 0,3·BM25 normalizado +
        0,15·precisión (pocas palabras del nombre fuera del concepto) + desempates por
        preferencia de proveedor y vigencia. ``dense_rank`` (claves por similitud de
        embeddings, si hay índice denso) se suma por fusión RRF.
        """
        self._ensure_index()
        if self._bm25 is None:
            return []
        q = _query_tokens(text)
        if not q:
            return []
        import numpy as np

        scores = self._bm25.get_scores(q)
        top = float(scores.max()) if len(scores) else 0.0
        order = np.argsort(-scores, kind="stable")
        if providers:
            # Filtro por proveedor ANTES de recortar: «pbi» casa con cientos de indicadores
            # del Banco Mundial y los del FMI quedarían fuera del recorte.
            order = [i for i in order if self._keys[i].split(":", 1)[0] in providers]
        order = list(order)[: max(60, k * 4)]
        qset = concept_tokens(text)
        if not qset:
            return []
        prefs = list(load_config().get("preferencia_proveedores") or EXTERNAL_PROVIDERS)
        dense_pos = {key: i for i, key in enumerate(dense_rank or [])}
        cand_keys = [self._keys[i] for i in order if scores[i] > 0]
        cand_keys += [key for key in (dense_rank or [])[:20] if key in self.indicators and key not in cand_keys]
        bm25_of = {self._keys[i]: float(scores[i]) for i in order}
        hits: list[ExternalHit] = []
        for key in cand_keys:
            ind = self.indicators[key]
            if providers and ind.provider not in providers:
                continue
            if country and not ind.supports(country):
                continue
            name_toks = self._name_toks.get(key, frozenset())
            core = self._core_toks.get(key, frozenset())
            # Cobertura del NÚCLEO del nombre (la que decide si el indicador responde); la del
            # nombre con su unidad solo suma al puntaje («ahorro como % del PBI»).
            cov = self._weighted_coverage(qset, core)
            cov_full = self._weighted_coverage(qset, name_toks)
            prec = len(qset & core) / len(core) if core else 0.0
            b = (bm25_of.get(key, 0.0) / top) if top > 0 else 0.0
            score = 0.45 * cov + 0.1 * cov_full + 0.3 * b + 0.15 * prec
            if key in dense_pos:
                score += 0.1 / (1 + dense_pos[key] / 5)
            end = (ind.coverage.get(HOME_COUNTRY) or ["", ""])[-1]
            if end and str(end)[:4].isdigit() and int(str(end)[:4]) < datetime.now().year - 6:
                score -= 0.05  # indicador sin datos recientes del Perú
            if ind.provider in prefs:
                score -= 0.005 * prefs.index(ind.provider)
            if "total" in name_toks:
                score += 0.03  # a igualdad, el agregado antes que un desglose
            geo_name = (ind.extra or {}).get("geografia_nombre") if ind.extra.get("geografia") != "NACIONAL" else None
            if geo_name and not (concept_tokens(geo_name) & qset):
                score -= 0.02  # desglose geográfico (INEI) que la pregunta no nombra: antes el nacional
            hits.append(ExternalHit(key=key, score=round(score, 4), coverage=round(cov, 4),
                                    bm25=round(b, 4), coverage_full=round(cov_full, 4)))
        hits.sort(key=lambda h: (-h.score, h.key))
        return hits[:k]

    def name_hits(self, text: str, key: str) -> int:
        """Palabras de contenido del texto presentes en el núcleo del nombre del indicador."""
        self._ensure_index()
        return len(concept_tokens(text) & self._core_toks.get(key, frozenset()))

    @staticmethod
    def _tags(ind: ExternalIndicator) -> str:
        """Etiquetas del conjunto de datos (MEF, INEI: «Deuda Pública», «Endeudamiento»):
        nombran el tema de tablas cuyos títulos son administrativos («Saldo adeudado»)."""
        return (" " + " ".join(ind.topics)) if ind.provider in ("MEF", "INEI") else ""

    def _weighted_coverage(self, qset: set[str], name_toks: frozenset[str]) -> float:
        """Fracción (ponderada por IDF) de las palabras del concepto en el nombre."""
        if not qset:
            return 0.0
        weights = {t: self._idf.get(t, self._idf_missing) for t in qset}
        total = sum(weights.values())
        return sum(w for t, w in weights.items() if t in name_toks) / total if total else 0.0

    def documents(self) -> list[dict]:
        """Fichas RAG (``doc_type="series_ext"``) por indicador, para el índice denso."""
        out = []
        for key in sorted(self.indicators):
            ind = self.indicators[key]
            cov = ind.coverage.get(HOME_COUNTRY) or []
            content = (
                f"Indicador {key}: {ind.name}. Fuente: {ind.source_label}. "
                f"Unidad: {ind.unit}. Frecuencia: {ind.frequency}. "
                + (f"Temas: {', '.join(ind.topics)}. " if ind.topics else "")
                + (f"Nombre original: {ind.name_en}. " if ind.name_en else "")
                + (f"Datos del Perú desde {cov[0]} hasta {cov[1]}. " if len(cov) == 2 else "")
                + (ind.description or "")[:600]
            )
            out.append({"doc_type": "series_ext", "ref_id": key, "title": ind.name[:200],
                        "category": ind.category[:120] if ind.category else ind.provider,
                        "content": content})
        return out


_catalog: Optional[ExternalCatalog] = None
_catalog_lock = threading.Lock()


def load_external_catalog(*, seed_only: bool = False) -> ExternalCatalog:
    """Catálogo externo desde los JSON (``seed_only``: solo la semilla versionada, p. ej. en
    las pruebas, para que una actualización local no cambie los resultados)."""
    indicators: list[ExternalIndicator] = []
    generated: dict[str, str] = {}
    cfg = load_config()
    for provider, fname in PROVIDER_FILES.items():
        pkey = {"WB": "worldbank", "IMF": "imf", "MEF": "mef", "INEI": "inei"}[provider]
        if (cfg.get(pkey) or {}).get("habilitado") is False:
            continue
        data = _newest(fname, seed_only=seed_only)
        if not data:
            continue
        generated[provider] = str(data.get("generado", ""))
        for raw in data.get("indicadores") or []:
            try:
                indicators.append(ExternalIndicator.from_dict(raw))
            except TypeError:
                continue
    countries = (_newest(COUNTRIES_FILE, seed_only=seed_only) or {}).get("paises") or {}
    return ExternalCatalog(indicators, countries, generated)


def get_external_catalog() -> ExternalCatalog:
    global _catalog
    if _catalog is None:
        with _catalog_lock:
            if _catalog is None:
                _catalog = load_external_catalog()
    return _catalog


def set_external_catalog(catalog: Optional[ExternalCatalog]) -> None:
    """Sustituye el catálogo en memoria (tras una actualización, o en las pruebas)."""
    global _catalog
    with _catalog_lock:
        _catalog = catalog


def reload_external_catalog() -> ExternalCatalog:
    set_external_catalog(None)
    return get_external_catalog()
