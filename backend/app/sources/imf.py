"""FMI — IMF DataMapper API v1 (www.imf.org/external/datamapper/api/v1, sin clave).

Descubrimiento: ``/indicators`` lista todos los indicadores con su conjunto de datos
(``dataset``); se incluyen los conjuntos configurados (WEO: World Economic Outlook; FM:
Fiscal Monitor). Para cada uno se pide ``/{indicador}`` (la API devuelve todos los países,
~120 KB) y se registra la cobertura del Perú. Las etiquetas vienen en inglés: si hay OpenAI
se traducen al español UNA vez (se guardan en el catálogo y solo se vuelven a traducir si la
etiqueta cambia), con tope de costo; sin OpenAI se conserva la etiqueta en inglés.

Proyecciones: el WEO y el Fiscal Monitor incluyen proyecciones; los valores desde el año de
la edición (p. ej. «October 2026» → 2026) son estimaciones o proyecciones del FMI.

Datos: ``/{indicador}`` en caché con caducidad; los valores se devuelven tal cual.
"""
from __future__ import annotations

import json
import os
import re
from collections import defaultdict

from app.sources.base import (
    HOME_COUNTRY,
    DiscoveryResult,
    ExternalIndicator,
    Provider,
    SourceNoDataError,
    annual_date,
    cached,
    http_json,
    infer_value_kind,
    merge_results,
    provider_config,
    split_code,
)

API = "https://www.imf.org/external/datamapper/api/v1"

# Precios de gpt-4o-mini (USD por millón de tokens) para el tope de costo de la traducción.
_PRICE_IN, _PRICE_OUT = 0.15, 0.60


def edition_year(source: str) -> int | None:
    m = re.search(r"\((?:[A-Za-z]+\s+)?((?:19|20)\d{2})\)", source or "")
    return int(m.group(1)) if m else None


def source_label(dataset: str, source: str) -> str:
    return f"FMI — {source.strip()}" if source else f"FMI ({dataset})"


def _years(values: dict) -> list[int]:
    return sorted(int(y) for y, v in (values or {}).items() if str(y).isdigit() and v is not None)


async def translate_labels(items: list[dict], max_usd: float) -> tuple[dict[str, dict], float]:
    """Traduce etiquetas y unidades del FMI al español con gpt-4o-mini (salida JSON).

    ``items``: [{"id", "label", "unit"}]. Devuelve ({id: {"nombre", "unidad"}}, costo USD).
    Sin OpenAI o con un tope insuficiente devuelve ({}, 0)."""
    if not items or max_usd <= 0:
        return {}, 0.0
    try:
        from app.nlq.llm_orchestrator import get_openai_client, is_openai_available, openai_model
    except Exception:
        return {}, 0.0
    if not is_openai_available():
        return {}, 0.0
    est = (sum(len(i["label"]) + len(i.get("unit", "")) for i in items) / 4 + 300) * (_PRICE_IN + _PRICE_OUT) / 1e6
    if est * 2 > max_usd:
        return {}, 0.0
    client = get_openai_client()
    payload = json.dumps(items, ensure_ascii=False)
    resp = await client.chat.completions.create(
        model=openai_model(),
        temperature=0,
        max_tokens=2000,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": (
                "Traduce al español (Perú) nombres de indicadores macroeconómicos del FMI y sus "
                "unidades, con la terminología estándar de un banco central (GDP → PBI, current "
                "prices → precios corrientes, percent of GDP → % del PBI). No agregues nada. "
                "Responde un objeto JSON {\"traducciones\": [{\"id\", \"nombre\", \"unidad\"}]}.")},
            {"role": "user", "content": payload},
        ],
    )
    try:
        data = json.loads(resp.choices[0].message.content or "{}")
    except ValueError:
        return {}, 0.0
    u = getattr(resp, "usage", None)
    cost = ((getattr(u, "prompt_tokens", 0) or 0) * _PRICE_IN + (getattr(u, "completion_tokens", 0) or 0) * _PRICE_OUT) / 1e6
    out = {}
    for t in data.get("traducciones") or []:
        if isinstance(t, dict) and t.get("id") and t.get("nombre"):
            out[str(t["id"])] = {"nombre": str(t["nombre"]).strip()[:200],
                                 "unidad": str(t.get("unidad") or "").strip()[:80]}
    return out, cost


class ImfProvider(Provider):
    key = "IMF"
    label = "FMI"

    async def discover(self, previous: dict[str, ExternalIndicator]) -> DiscoveryResult:
        cfg = provider_config("imf")
        res = DiscoveryResult()
        datasets = {d.upper() for d in cfg.get("conjuntos") or ["WEO"]}
        payload = await http_json(f"{API}/indicators")
        listed = {
            iid: info for iid, info in ((payload or {}).get("indicators") or {}).items()
            if isinstance(info, dict) and str(info.get("dataset") or "").upper() in datasets
        }
        res.stats["listados"] = len(listed)
        try:
            cpay = await http_json(f"{API}/countries")
            res.countries = {k.upper(): str((v or {}).get("label") or k)
                             for k, v in ((cpay or {}).get("countries") or {}).items()}
        except Exception as exc:
            res.errors.append(f"países: {exc}")
        dropped = 0
        pending_tr: list[dict] = []
        for iid, info in sorted(listed.items()):
            label_en = re.sub(r"\s+", " ", str(info.get("label") or iid)).strip()
            unit_en = str(info.get("unit") or "").strip()
            try:
                data = await http_json(f"{API}/{iid}")
            except Exception as exc:
                res.errors.append(f"{iid}: {exc}")
                prev = previous.get(f"IMF:{iid}".upper())
                if prev:
                    res.indicators.append(prev)
                continue
            values = ((data or {}).get("values") or {}).get(iid) or {}
            years = _years(values.get(HOME_COUNTRY) or {})
            if cfg.get("exigir_datos_del_pais_propio", True) and not years:
                dropped += 1
                continue
            src = str(info.get("source") or "")
            prev = previous.get(f"IMF:{iid}".upper())
            same = prev is not None and prev.name_en == label_en and prev.extra.get("unit_en") == unit_en
            name = prev.name if same else label_en
            unit = prev.unit if same else unit_en
            ind = ExternalIndicator(
                provider="IMF",
                id=iid,
                name=name,
                name_en=label_en,
                unit=unit or "—",
                frequency="anual",
                category=str(info.get("dataset") or ""),
                topics=[str(info.get("dataset") or "")],
                description=str(info.get("description") or "").strip()[:800],
                source_label=source_label(str(info.get("dataset") or ""), src),
                dataset=str(info.get("dataset") or ""),
                value_kind=infer_value_kind(label_en, unit_en),
                coverage={HOME_COUNTRY: [str(years[0]), str(years[-1])]} if years else {},
                countries="*",
                projections_from=edition_year(src),
                extra={"unit_en": unit_en, "traducido": bool(same and prev.extra.get("traducido"))},
                updated=str(info.get("last-modified") or "")[:10],
            )
            if not same:
                pending_tr.append({"id": iid, "label": label_en, "unit": unit_en})
            res.indicators.append(ind)
        if pending_tr and cfg.get("traducir_etiquetas", True):
            max_usd = float(os.getenv("SOURCES_LLM_MAX_USD", "0.02"))
            try:
                tr, cost = await translate_labels(pending_tr, max_usd)
            except Exception as exc:
                tr, cost = {}, 0.0
                res.errors.append(f"traducción de etiquetas: {type(exc).__name__}")
            res.llm_usd += cost
            for ind in res.indicators:
                t = tr.get(ind.id)
                if t:
                    ind.name = t["nombre"]
                    ind.unit = t["unidad"] or ind.unit
                    ind.extra["traducido"] = True
            res.stats["traducidos"] = len(tr)
        res.stats.update({"incluidos": len(res.indicators), "sin_datos_del_peru": dropped,
                          "paises": len(res.countries)})
        return res

    async def fetch(self, codes: list[str], date_from: str, date_to: str) -> dict:
        from app.sources.catalog import get_external_catalog

        cat = get_external_catalog()
        y0, y1 = int(date_from[:4]), int(date_to[:4])
        by_ind: dict[str, list[str]] = defaultdict(list)
        for code in codes:
            meta = cat.indicator(code)
            _p, ind, _c = split_code(code)
            by_ind[meta.id if meta else ind].append(code)
        out_by_code: dict[str, object] = {}
        for iid, group in by_ind.items():
            try:
                data = await cached(f"IMF|{iid}", lambda iid=iid: http_json(f"{API}/{iid}"))
            except Exception as exc:
                for code in group:
                    out_by_code[code] = exc
                continue
            values = ((data or {}).get("values") or {}).get(iid) or {}
            for code in group:
                _p, _i, country = split_code(code)
                series = values.get(country) or {}
                obs = [
                    {"date": annual_date(y), "value": float(series[str(y)]) if series.get(str(y)) is not None else None}
                    for y in sorted(int(k) for k in series if str(k).isdigit())
                    if y0 <= y <= y1
                ]
                if not any(o["value"] is not None for o in obs):
                    out_by_code[code] = SourceNoDataError(f"El FMI no tiene datos de {code} en {y0}–{y1}.")
                    continue
                sm = cat.meta_for(code)
                out_by_code[code] = (obs, sm.name_short if sm else code)
        return merge_results(codes, [out_by_code[c] for c in codes])
