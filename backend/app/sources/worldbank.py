"""Banco Mundial — World Bank Indicators API v2 (api.worldbank.org, sin clave).

Descubrimiento (``discover``), todo con endpoints de listado de la API:

1. ``/v2/es/topic/{tema}/indicator``: indicadores de los temas configurados (nombres y notas
   en español), solo de la fuente WDI (``fuente_id`` = 2, Indicadores del desarrollo mundial);
2. ``/v2/country/PER/indicator/{a;b;…}``: cobertura del Perú por lotes; se descartan los
   indicadores sin datos del Perú o sin datos en los últimos ``anios_maximos_sin_datos``;
3. ``/v2/es/country``: tabla de países (nombres en español) y agregados permitidos.

Datos (``fetch``): ``/v2/country/{p1;p2}/indicator/{id}?date=AAAA:AAAA`` — los valores se
devuelven tal cual (sin transformar); la fecha anual se normaliza a «AAAA-01» como en BCRPData.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import date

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
    unit_from_label,
)

API = "https://api.worldbank.org/v2"
LABEL = "Banco Mundial (WDI)"


def _rows(payload) -> list[dict]:
    if isinstance(payload, list) and len(payload) >= 2 and isinstance(payload[1], list):
        return payload[1]
    return []


def _year(raw) -> int | None:
    s = str(raw or "").strip()
    return int(s) if s.isdigit() and len(s) == 4 else None


class WorldBankProvider(Provider):
    key = "WB"
    label = LABEL

    async def _countries(self, cfg: dict) -> dict[str, str]:
        payload = await http_json(f"{API}/es/country", params={"format": "json", "per_page": 400})
        allowed_aggr = {a.upper() for a in cfg.get("agregados_permitidos") or []}
        out: dict[str, str] = {}
        for r in _rows(payload):
            iso3 = str(r.get("id") or "").upper()
            region = (r.get("region") or {}).get("id") or ""
            is_aggr = str((r.get("region") or {}).get("value") or "").strip().lower() == "agregados" or not region
            if not iso3 or (is_aggr and iso3 not in allowed_aggr):
                continue
            out[iso3] = str(r.get("name") or iso3).strip()
        return out

    async def discover(self, previous: dict[str, ExternalIndicator]) -> DiscoveryResult:
        cfg = provider_config("worldbank")
        res = DiscoveryResult()
        topics: dict[str, str] = {str(k): v for k, v in (cfg.get("temas") or {}).items()}
        source_id = str(cfg.get("fuente_id") or "2")
        listed: dict[str, dict] = {}
        topic_of: dict[str, list[str]] = defaultdict(list)
        for tid, tlabel in topics.items():
            try:
                payload = await http_json(f"{API}/es/topic/{tid}/indicator",
                                          params={"format": "json", "per_page": 2000})
            except Exception as exc:
                res.errors.append(f"tema {tid}: {exc}")
                continue
            for r in _rows(payload):
                if str((r.get("source") or {}).get("id")) != source_id:
                    continue
                iid = str(r.get("id") or "").strip()
                if not iid:
                    continue
                listed.setdefault(iid, r)
                if tlabel not in topic_of[iid]:
                    topic_of[iid].append(tlabel)
        res.stats["listados"] = len(listed)
        # Categoría = el tema más específico del indicador (el que tiene menos indicadores):
        # «Desempleo» está en Educación y en Trabajo; su categoría es Trabajo.
        topic_size: dict[str, int] = defaultdict(int)
        for labels in topic_of.values():
            for lbl in labels:
                topic_size[lbl] += 1
        try:
            res.countries = await self._countries(cfg)
        except Exception as exc:
            res.errors.append(f"países: {exc}")

        # Cobertura del Perú por lotes de indicadores.
        ids = sorted(listed)
        batch = max(1, int(cfg.get("indicadores_por_peticion") or 50))
        this_year = date.today().year
        coverage: dict[str, list[int]] = {}
        failed_batches = 0
        for i in range(0, len(ids), batch):
            chunk = ids[i:i + batch]
            try:
                payload = await http_json(
                    f"{API}/country/{HOME_COUNTRY}/indicator/{';'.join(chunk)}",
                    params={"source": source_id, "format": "json", "per_page": 20000,
                            "date": f"1960:{this_year}"},
                )
            except Exception as exc:
                failed_batches += 1
                res.errors.append(f"cobertura lote {i // batch + 1}: {exc}")
                for iid in chunk:  # se conserva lo conocido de la corrida anterior
                    prev = previous.get(f"WB:{iid}".upper())
                    if prev and prev.coverage.get(HOME_COUNTRY):
                        c = prev.coverage[HOME_COUNTRY]
                        coverage[iid] = [int(str(c[0])[:4]), int(str(c[1])[:4])]
                continue
            for row in _rows(payload):
                y = _year(row.get("date"))
                if y is None or row.get("value") is None:
                    continue
                iid = str((row.get("indicator") or {}).get("id") or "")
                cur = coverage.setdefault(iid, [y, y])
                cur[0], cur[1] = min(cur[0], y), max(cur[1], y)
        max_gap = int(cfg.get("anios_maximos_sin_datos") or 15)
        require_home = cfg.get("exigir_datos_del_pais_propio", True)
        dropped_nodata = dropped_stale = 0
        for iid in ids:
            r = listed[iid]
            cov = coverage.get(iid)
            if require_home and not cov:
                dropped_nodata += 1
                continue
            if cov and cov[1] < this_year - max_gap:
                dropped_stale += 1
                continue
            name = str(r.get("name") or iid).strip()
            unit = unit_from_label(name, str(r.get("unit") or ""))
            res.indicators.append(ExternalIndicator(
                provider="WB",
                id=iid,
                name=name,
                unit=unit,
                frequency="anual",
                category=min(topic_of[iid], key=lambda t: (topic_size[t], t)) if topic_of[iid] else "",
                topics=list(topic_of[iid]),
                description=str(r.get("sourceNote") or "").strip()[:800],
                source_label=LABEL,
                dataset="WDI",
                value_kind=infer_value_kind(name, unit),
                coverage={HOME_COUNTRY: [str(cov[0]), str(cov[1])]} if cov else {},
                countries="*",
                extra={"organizacion": str(r.get("sourceOrganization") or "")[:200]},
            ))
        res.stats.update({
            "incluidos": len(res.indicators),
            "sin_datos_del_peru": dropped_nodata,
            "sin_datos_recientes": dropped_stale,
            "lotes_fallidos": failed_batches,
            "paises": len(res.countries),
        })
        return res

    async def fetch(self, codes: list[str], date_from: str, date_to: str) -> dict:
        from app.sources.catalog import get_external_catalog

        cat = get_external_catalog()
        y0, y1 = int(date_from[:4]), int(date_to[:4])
        by_ind: dict[str, list[str]] = defaultdict(list)
        for code in codes:
            _p, ind, country = split_code(code)
            meta = cat.indicator(code)
            by_ind[meta.id if meta else ind].append(country)

        async def one_indicator(iid: str, countries: list[str]) -> dict[str, list[dict]]:
            url = f"{API}/country/{';'.join(sorted(set(countries)))}/indicator/{iid}"
            params = {"format": "json", "per_page": 20000, "date": f"{y0}:{y1}"}

            async def load():
                return await http_json(url, params=params)

            payload = await cached(f"WB|{url}|{y0}:{y1}", load)
            out: dict[str, list[dict]] = defaultdict(list)
            for row in _rows(payload):
                y = _year(row.get("date"))
                iso3 = str(row.get("countryiso3code") or "").upper()
                if y is None or not iso3:
                    continue
                v = row.get("value")
                out[iso3].append({"date": annual_date(y), "value": float(v) if v is not None else None})
            return out

        items = list(by_ind.items())
        results = await asyncio.gather(*(one_indicator(i, c) for i, c in items), return_exceptions=True)
        per_ind = dict(zip([i for i, _c in items], results))
        out = []
        for code in codes:
            _p, ind, country = split_code(code)
            meta = cat.indicator(code)
            r = per_ind.get(meta.id if meta else ind)
            if isinstance(r, BaseException):
                out.append(r)
                continue
            obs = sorted(r.get(country, []), key=lambda o: o["date"])
            if not any(o["value"] is not None for o in obs):
                out.append(SourceNoDataError(f"El Banco Mundial no tiene datos de {code} en {y0}–{y1}."))
                continue
            sm = cat.meta_for(code)
            out.append((obs, sm.name_short if sm else code))
        return merge_results(codes, out)
