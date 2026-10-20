"""Compuerta de validación: nada se publica sin pasarla.

Por periodo e indicador:

1. errores de cálculo (variable faltante, archivo ausente) → retenido;
2. comprobaciones internas fallidas que nombran al indicador (partición que suma 100,
   nacional = promedio ponderado de urbano/rural y de los departamentos, extrema ≤ total,
   identidad contable del gasto, rango) → retenido;
3. referencia externa (``referencia``): cifra oficial publicada por otra fuente (Banco Mundial
   con la cifra del INEI, BCRP con las del INEI) en la misma fecha; si falta y es
   obligatoria, o la diferencia supera la tolerancia (pp absolutos o relativa) → retenido;
4. el «ancla» de la tabla (p. ej. pobreza total nacional para la Sumaria) debe pasar su
   referencia: si no, se retienen TODOS los indicadores de esa tabla en ese periodo;
5. celdas con menos de ``minimo_observaciones`` registros → retenidas.

Estados publicados: «validado con referencia externa» (la geografía comparada) y
«cálculo propio, validado internamente» (el resto, p. ej. departamentos o extrema).
"""
from __future__ import annotations

from typing import Any

EXTERNAL = "validado con referencia externa"
INTERNAL = "cálculo propio, validado internamente"


def reference_codes(recipe: dict) -> list[str]:
    return sorted({i["referencia"]["codigo"] for i in recipe.get("indicadores") or [] if i.get("referencia")})


async def fetch_references(codes: list[str], date_from: str, date_to: str) -> tuple[dict[str, dict[str, float]], list[str]]:
    """Cifras de referencia por código y fecha (``AAAA-MM``) con los proveedores existentes."""
    from app.sources import fetch_series_async

    out: dict[str, dict[str, float]] = {}
    errors: list[str] = []
    for code in codes:  # una a una: un fallo no tumba las demás
        try:
            data = await fetch_series_async([code], date_from, date_to)
        except Exception as exc:
            errors.append(f"{code}: {type(exc).__name__}: {exc}"[:200])
            continue
        out[code] = {o["date"][:7]: float(o["value"]) for o in (data.get("observations") or {}).get(code, [])
                     if o.get("value") is not None}
    return out, errors


def _within(value: float, ref: float, spec: dict) -> tuple[bool, float]:
    diff = value - ref
    if spec.get("tolerancia_relativa") is not None:
        return abs(diff) <= float(spec["tolerancia_relativa"]) * abs(ref), diff
    return abs(diff) <= float(spec.get("tolerancia", 0.3)) + 1e-9, diff


def gate(recipe: dict, period: dict, refs: dict[str, dict[str, float]]) -> dict[str, Any]:
    """Decide qué celdas del periodo se publican.

    ``period``: resultado de ``compute_period`` como dict (fecha, valores, comprobaciones,
    errores). Devuelve ``{"indicadores": {id: {estado, motivo, referencia…, celdas}}}``."""
    date = period["fecha"]
    errors = period.get("errores") or {}
    failed_checks: dict[str, list[str]] = {}
    for chk in period.get("comprobaciones") or []:
        if not chk.get("ok"):
            for ind_id in chk.get("indicadores") or []:
                failed_checks.setdefault(ind_id, []).append(f"{chk['tipo']}: {chk.get('detalle', '')}"[:200])
    out: dict[str, dict] = {}
    anchors: dict[str, tuple[bool, str]] = {}
    inds = recipe.get("indicadores") or []
    # Primero las anclas (deciden por su tabla).
    for ind in sorted(inds, key=lambda i: not i.get("ancla")):
        iid = ind["id"]
        values = (period.get("valores") or {}).get(iid) or {}
        row: dict[str, Any] = {"estado": "retenido", "motivo": "", "celdas": {}}
        if iid in errors or ind["tabla"] in errors:
            row["motivo"] = errors.get(iid) or errors.get(ind["tabla"])
        elif failed_checks.get(iid):
            row["motivo"] = "comprobación interna fallida: " + " | ".join(failed_checks[iid])
        elif not values:
            row["motivo"] = "sin valores calculados"
        elif not ind.get("ancla") and ind["tabla"] in anchors and not anchors[ind["tabla"]][0]:
            row["motivo"] = f"el ancla de la tabla no superó la validación ({anchors[ind['tabla']][1]})"
        else:
            row["estado"] = INTERNAL
        spec = ind.get("referencia")
        if spec and spec.get("informativa") and row["estado"] != "retenido":
            # Comparación solo informativa (definición distinta de la fuente): se registra la
            # diferencia en el informe, pero no decide la publicación.
            geo = spec.get("geografia", "NACIONAL")
            ref = (refs.get(spec["codigo"]) or {}).get(date[:7])
            computed = (values.get(geo) or {}).get("valor")
            row.update(referencia_codigo=spec["codigo"], referencia=ref, calculado=computed,
                       motivo=f"referencia informativa: {spec.get('nota', '')}".strip())
            if ref is not None and computed is not None:
                row["diferencia"] = round(computed - ref, 4)
            spec = None
        if spec and row["estado"] != "retenido":
            geo = spec.get("geografia", "NACIONAL")
            ref = (refs.get(spec["codigo"]) or {}).get(date[:7])
            computed = (values.get(geo) or {}).get("valor")
            row.update(referencia_codigo=spec["codigo"], referencia_etiqueta=spec.get("etiqueta", spec["codigo"]),
                       referencia=ref, calculado=computed)
            if ref is None or computed is None:
                if spec.get("obligatoria", True):
                    row.update(estado="retenido", motivo=f"sin cifra de referencia {spec['codigo']} para {date[:7]}")
            else:
                ok, diff = _within(computed, ref, spec)
                row["diferencia"] = round(diff, 4)
                if ok:
                    row["estado"] = EXTERNAL
                    row["geografia_referencia"] = geo
                else:
                    tol = (f"±{100 * spec['tolerancia_relativa']:.1f} %" if spec.get("tolerancia_relativa") is not None
                           else f"±{spec.get('tolerancia', 0.3)} pp")
                    row.update(estado="retenido", motivo=f"difiere de {spec['codigo']} en {diff:+.3f} (tolerancia {tol})")
        if ind.get("ancla"):
            anchors[ind["tabla"]] = (row["estado"] != "retenido", row["motivo"] or row["estado"])
        if row["estado"] != "retenido":
            for geo, cell in values.items():
                if not cell.get("suficiente", True):
                    row.setdefault("celdas_retenidas", []).append(geo)
                    continue
                state = EXTERNAL if (row["estado"] == EXTERNAL and geo == row.get("geografia_referencia")) else INTERNAL
                row["celdas"][geo] = {"valor": cell["valor"], "estado": state}
        out[iid] = row
    return {"fecha": date, "indicadores": out}
