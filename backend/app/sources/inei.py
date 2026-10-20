"""INEI — tablas agregadas publicadas en el catálogo nacional de datos abiertos.

Acceso verificado (2026-10):
- www.inei.gob.pe, m.inei.gob.pe e inei.gob.pe no responden desde fuera (la conexión se
  corta antes de HTTP); no hay API pública del INEI para sus cuadros estadísticos.
- En www.datosabiertos.gob.pe (API compatible con CKAN: ``package_list``/``package_show``;
  ``package_search`` no está disponible) el INEI publica sobre todo MICRODATOS (ENAHO,
  ENDES, EPEN, ENA, censos, registros): reconstruir pobreza o empleo desde ellos exige el
  diseño muestral y los factores de expansión, y las cifras no serían «las que devuelve la
  fuente», así que se excluyen.

Descubrimiento automático (por si el INEI publica cuadros agregados): paquetes del INEI por
el patrón de organización de la configuración, se descartan los de microdatos por su título
y se aceptan solo CSV con UNA fila por año y columnas numéricas (cada columna es una serie
anual, valores tal cual). Indicadores de origen INEI (pobreza monetaria, población) llegan
hoy a través del Banco Mundial (WDI), que los reproduce con su fuente.
"""
from __future__ import annotations

import asyncio

from app.sources.base import (
    HOME_COUNTRY,
    DiscoveryResult,
    ExternalIndicator,
    Provider,
    SourceNoDataError,
    allowed_domain,
    annual_date,
    http_json,
    merge_results,
    norm,
    provider_config,
    slug,
    split_code,
)
from app.sources.tabular import download_csv, period_table, to_number

LABEL = "INEI"


class IneiProvider(Provider):
    key = "INEI"
    label = LABEL

    async def discover(self, previous: dict[str, ExternalIndicator]) -> DiscoveryResult:
        cfg = provider_config("inei")
        res = DiscoveryResult()
        catalog = cfg.get("catalogo_nacional") or "https://www.datosabiertos.gob.pe/api/3/action"
        pattern = norm(cfg.get("patron_organizacion") or "instituto-nacional-de-estad").replace(" ", "-")
        excluded_words = [norm(w) for w in cfg.get("excluir_titulos") or []]
        max_mb = float(cfg.get("tamano_maximo_mb") or 5)
        periods = list(cfg.get("columnas_periodo") or ["ANIO"])
        data = await http_json(f"{catalog}/package_list")
        names = [str(n) for n in data.get("result") or []]
        inei = [n for n in names if pattern in norm(n).replace(" ", "-") or "inei" in norm(n).split()]
        microdata = [n for n in inei if any(w in norm(n) for w in excluded_words)]
        candidates = [n for n in inei if n not in microdata][: int(cfg.get("maximo_paquetes_por_corrida") or 200)]
        discarded: dict[str, str] = {}
        for name in candidates:
            try:
                pkg = await http_json(f"{catalog}/package_show", params={"id": name})
            except Exception as exc:
                discarded[name] = f"ficha no disponible ({exc})"
                continue
            result = pkg.get("result") or []
            p = result[0] if isinstance(result, list) and result else {}
            title = str(p.get("title") or name)
            if any(w in norm(title) for w in excluded_words):
                discarded[name] = "microdatos (por el título)"
                continue
            for r in p.get("resources") or []:
                url = str(r.get("url") or "")
                if not (url.lower().endswith(".csv") and allowed_domain(url)):
                    continue
                try:
                    header, rows = await download_csv(url, max_mb)
                except Exception as exc:
                    discarded[f"{name}/{url.rsplit('/', 1)[-1]}"] = str(exc)[:160]
                    continue
                table = period_table(header, rows, periods)
                if table is None:
                    discarded[f"{name}/{url.rsplit('/', 1)[-1]}"] = "no es una tabla con una fila por año"
                    continue
                stem = slug(url.rsplit("/", 1)[-1].rsplit(".", 1)[0])
                years = sorted(int(r[table["periodo"]]) for r in rows)
                for col in table["columnas"]:
                    res.indicators.append(ExternalIndicator(
                        provider="INEI", id=f"{stem}.{slug(col)}", name=f"{title} — {col}",
                        unit="—", frequency="anual", category="INEI", topics=[],
                        description=str(p.get("notes") or "")[:600], source_label=f"INEI — {title}",
                        dataset=name, coverage={HOME_COUNTRY: [str(years[0]), str(years[-1])]},
                        countries=[HOME_COUNTRY],
                        extra={"url": url, "periodo": table["periodo"], "columna": col},
                    ))
            await asyncio.sleep(0)
        res.stats.update({
            "paquetes_catalogo": len(names),
            "paquetes_inei": len(inei),
            "descartados_microdatos": len(microdata),
            "examinados": len(candidates),
            "incluidos": len(res.indicators),
            "descartados": discarded,
            "motivo": (
                "El INEI no publica cuadros agregados legibles por máquina en el catálogo "
                "nacional (solo microdatos) e inei.gob.pe no es accesible; los indicadores de "
                "origen INEI se consultan vía Banco Mundial."
            ) if not res.indicators else "",
        })
        return res

    async def fetch(self, codes: list[str], date_from: str, date_to: str) -> dict:
        from app.sources.catalog import get_external_catalog

        cat = get_external_catalog()
        max_mb = float(provider_config("inei").get("tamano_maximo_mb") or 5)
        out = []
        for code in codes:
            ind = cat.indicator(code)
            if ind is None or split_code(code)[2] != HOME_COUNTRY:
                out.append(SourceNoDataError(f"Serie del INEI desconocida: {code}."))
                continue
            try:
                _h, rows = await download_csv(ind.extra["url"], max_mb)
            except Exception as exc:
                out.append(exc)
                continue
            y0, y1 = int(date_from[:4]), int(date_to[:4])
            obs = sorted(
                ({"date": annual_date(r[ind.extra["periodo"]]), "value": to_number(r.get(ind.extra["columna"], ""))}
                 for r in rows if str(r.get(ind.extra["periodo"], "")).isdigit()
                 and y0 <= int(r[ind.extra["periodo"]]) <= y1),
                key=lambda o: o["date"],
            )
            if not any(o["value"] is not None for o in obs):
                out.append(SourceNoDataError(f"El INEI no tiene datos de {code} en {y0}–{y1}."))
                continue
            sm = cat.meta_for(code)
            out.append((obs, sm.name_short if sm else ind.name))
        return merge_results(codes, out)
