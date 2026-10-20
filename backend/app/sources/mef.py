"""MEF — Portal de datos abiertos del Ministerio de Economía y Finanzas.

El portal (datosabiertos.mef.gob.pe) ya no es un CKAN: es una aplicación con un servicio
REST propio. Descubrimiento con sus endpoints de listado y con el catálogo nacional:

1. ``POST /Rest/PortalWebCategoriaDetalle/v1.0/getRecursos`` por cada categoría configurada
   → conjuntos de datos (``dataset_id``);
2. ``package_show`` del catálogo nacional (www.datosabiertos.gob.pe, API compatible con CKAN)
   → recursos CSV de cada conjunto (alojados en fs.datosabiertos.mef.gob.pe);
3. se descargan los CSV de hasta ``tamano_maximo_mb`` y se aceptan los que cumplen una
   regla de tabla de la configuración (columnas año/mes y UNA columna de valor); las series
   son el total nacional y una por cada valor de las dimensiones configuradas.

Lo demás se descarta con su motivo (estado de la corrida): recursos que no existen (404),
tablas sin regla (p. ej. cortes con año proyectado) o archivos de varios GB (ejecución del
gasto por unidad ejecutora).
"""
from __future__ import annotations

from app.sources.base import (
    HOME_COUNTRY,
    DiscoveryResult,
    ExternalIndicator,
    Provider,
    SourceNoDataError,
    allowed_domain,
    http_json,
    merge_results,
    norm,
    provider_config,
    slug,
    split_code,
)
from app.sources.tabular import download_csv, match_rule, mef_series_specs, monthly_sums

LABEL = "MEF (datos abiertos)"


async def portal_datasets(portal: str, category: str) -> list[dict]:
    out: list[dict] = []
    page, pages = 1, 1
    while page <= pages and page <= 20:
        body = {"search": "", "sort": "name asc", "tags": [], "formats": [], "page": page,
                "category": category}
        data = await http_json(f"{portal}/PortalWebCategoriaDetalle/v1.0/getRecursos",
                               method="POST", json_body=body)
        out.extend(data.get("datasets") or [])
        pages = int(data.get("pagesCount") or 1)
        page += 1
    return out


async def package_resources(catalog: str, dataset_id: str) -> tuple[str, list[dict]]:
    data = await http_json(f"{catalog}/package_show", params={"id": dataset_id})
    result = data.get("result") or []
    pkg = result[0] if isinstance(result, list) and result else (result if isinstance(result, dict) else {})
    return str(pkg.get("title") or dataset_id), list(pkg.get("resources") or [])


def _csv_resource(res: dict) -> bool:
    url = str(res.get("url") or "")
    name = norm(str(res.get("name") or url))
    return (url.lower().endswith(".csv") and allowed_domain(url)
            and "diccionario" not in name and "metadato" not in name)


class MefProvider(Provider):
    key = "MEF"
    label = LABEL

    async def discover(self, previous: dict[str, ExternalIndicator]) -> DiscoveryResult:
        cfg = provider_config("mef")
        res = DiscoveryResult()
        portal = cfg.get("portal") or "https://datosabiertos.mef.gob.pe/Rest"
        catalog = cfg.get("catalogo_nacional") or "https://www.datosabiertos.gob.pe/api/3/action"
        rules = cfg.get("tablas") or []
        max_mb = float(cfg.get("tamano_maximo_mb") or 5)
        discarded: dict[str, str] = {}
        datasets: dict[str, dict] = {}
        for cat in cfg.get("categorias") or []:
            try:
                for d in await portal_datasets(portal, cat):
                    if d.get("dataset_id"):
                        datasets.setdefault(str(d["dataset_id"]), {**d, "categoria": cat})
            except Exception as exc:
                res.errors.append(f"categoría {cat}: {exc}")
        res.stats["conjuntos_listados"] = len(datasets)
        examined = 0
        for did, d in sorted(datasets.items()):
            try:
                title, resources = await package_resources(catalog, did)
            except Exception as exc:
                discarded[did] = f"sin ficha en el catálogo nacional ({exc})"
                continue
            csvs = [r for r in resources if _csv_resource(r)]
            if not csvs:
                discarded[did] = "sin recursos CSV en dominios autorizados"
                continue
            for r in csvs:
                url = str(r["url"])
                stem = slug(url.rsplit("/", 1)[-1].rsplit(".", 1)[0])
                examined += 1
                try:
                    header, rows = await download_csv(url, max_mb)
                except Exception as exc:
                    discarded[f"{did}/{stem}"] = str(exc)[:160]
                    continue
                matched = match_rule(header, rules)
                if matched is None:
                    discarded[f"{did}/{stem}"] = "la tabla no cumple ninguna regla de la configuración"
                    continue
                rule, value_col = matched
                unit = (rule.get("unidad_por_columna") or {}).get(value_col, "—")
                for spec in mef_series_specs(header, rows, rule):
                    filt = tuple(spec["filtro"]) if spec["filtro"] else None
                    obs = monthly_sums(rows, value_col, filt=filt)
                    if len(obs) < 2:
                        continue
                    label = str(d.get("dataset") or title).strip()
                    res.indicators.append(ExternalIndicator(
                        provider="MEF",
                        id=f"{stem}.{spec['slug']}",
                        name=f"{label} — {spec['label']}",
                        unit=unit,
                        frequency="mensual",
                        category=str(rule.get("categoria") or d.get("categoria") or "Finanzas públicas"),
                        topics=[t.strip() for t in str(d.get("tags") or "").split(",") if t.strip()],
                        description=(f"{d.get('description') or ''} Suma de {value_col} por año y mes "
                                     f"(total nacional{'' if not filt else ', ' + spec['label']}).").strip(),
                        source_label=f"MEF — {label}",
                        dataset=did,
                        value_kind="level",
                        coverage={HOME_COUNTRY: [obs[0]["date"], obs[-1]["date"]]},
                        countries=[HOME_COUNTRY],
                        extra={"url": url, "valor": value_col, "filtro": spec["filtro"]},
                    ))
        res.stats.update({"recursos_examinados": examined, "incluidos": len(res.indicators),
                          "descartados": discarded})
        return res

    async def fetch(self, codes: list[str], date_from: str, date_to: str) -> dict:
        from app.sources.catalog import get_external_catalog

        cat = get_external_catalog()
        max_mb = float(provider_config("mef").get("tamano_maximo_mb") or 5)
        out = []
        for code in codes:
            ind = cat.indicator(code)
            if ind is None or split_code(code)[2] != HOME_COUNTRY:
                out.append(SourceNoDataError(f"Serie del MEF desconocida: {code}."))
                continue
            try:
                header, rows = await download_csv(ind.extra["url"], max_mb)
            except Exception as exc:
                out.append(exc)
                continue
            filt = tuple(ind.extra["filtro"]) if ind.extra.get("filtro") else None
            obs = [o for o in monthly_sums(rows, ind.extra["valor"], filt=filt)
                   if date_from[:7] <= o["date"] <= date_to[:7]]
            if not obs:
                out.append(SourceNoDataError(f"El MEF no tiene datos de {code} en {date_from}–{date_to}."))
                continue
            sm = cat.meta_for(code)
            out.append((obs, sm.name_short if sm else ind.name))
        return merge_results(codes, out)
