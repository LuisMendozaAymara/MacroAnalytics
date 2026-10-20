"""Tablas CSV de los portales de datos abiertos (MEF, INEI): descarga acotada y agregación.

Transformaciones documentadas (docs/fuentes_de_datos.md):
- MEF: suma de la columna de valor por año y mes (total nacional y por cada valor de las
  dimensiones configuradas), redondeada a 2 decimales para quitar el ruido de coma flotante
  (los valores de origen tienen 2 decimales).
- INEI: solo tablas con UNA fila por periodo; cada columna numérica es una serie y su valor
  se toma tal cual.
"""
from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from typing import Optional

from app.sources.base import SourceError, cached, http_request, norm, slug

MB = 1024 * 1024


def decode(content: bytes) -> str:
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def read_csv(text: str) -> tuple[list[str], list[dict]]:
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;|\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    header = [h.strip() for h in (reader.fieldnames or [])]
    rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in reader]
    return header, rows


async def download_csv(url: str, max_mb: float) -> tuple[list[str], list[dict]]:
    """CSV completo (en caché con caducidad) si no supera ``max_mb``."""

    async def load():
        resp = await http_request(url, max_bytes=int(max_mb * MB))
        return read_csv(decode(resp.content))

    return await cached(f"CSV|{url}", load)


def to_number(raw: str) -> Optional[float]:
    s = (raw or "").strip()
    if not s:
        return None
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", s):  # 1.234,5
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def find_column(header: list[str], names: list[str]) -> Optional[str]:
    wanted = {norm(n) for n in names}
    for h in header:
        if norm(h) in wanted:
            return h
    return None


# ---------------------------------------------------------------------------
# MEF: tablas año/mes + valor, sumadas por dimensión
# ---------------------------------------------------------------------------


def match_rule(header: list[str], rules: list[dict]) -> Optional[tuple[dict, str]]:
    """Regla de tabla que cumple el encabezado y su columna de valor."""
    hn = {norm(h): h for h in header}
    for rule in rules:
        req = [norm(c) for c in rule.get("columnas_requeridas") or []]
        if not all(c in hn for c in req):
            continue
        if any(norm(c) in hn for c in rule.get("excluir_si_columnas") or []):
            continue
        prefix = norm(rule.get("columna_valor_prefijo") or "valor")
        value_cols = [h for h in header if norm(h).startswith(prefix)]
        if len(value_cols) != 1:
            continue
        return rule, value_cols[0]
    return None


def monthly_sums(rows: list[dict], value_col: str, *, filt: Optional[tuple[str, str]] = None,
                 year_col: str = "ANIO", month_col: str = "MES") -> list[dict]:
    """Suma de ``value_col`` por año-mes (filas que cumplen ``filt`` = (columna, valor))."""
    acc: dict[str, float] = defaultdict(float)
    seen: set[str] = set()
    for r in rows:
        if filt is not None and r.get(filt[0], "") != filt[1]:
            continue
        y, m = (r.get(year_col) or "").strip(), (r.get(month_col) or "").strip()
        if not (y.isdigit() and m.isdigit()):
            continue
        v = to_number(r.get(value_col, ""))
        if v is None:
            continue
        key = f"{int(y):04d}-{int(m):02d}"
        acc[key] += v
        seen.add(key)
    return [{"date": k, "value": round(acc[k], 2)} for k in sorted(seen)]


def mef_series_specs(header: list[str], rows: list[dict], rule: dict) -> list[dict]:
    """Series que produce una tabla: total y una por cada valor de cada dimensión."""
    specs = [{"slug": "TOTAL", "label": "total", "filtro": None}]
    for dim in rule.get("dimensiones") or []:
        col = find_column(header, [dim])
        if not col:
            continue
        values = sorted({(r.get(col) or "").strip() for r in rows} - {""})
        if len(values) < 2 or len(values) > 12:
            continue  # una dimensión sin variedad o demasiado fragmentada no aporta series
        for v in values:
            specs.append({"slug": f"{slug(dim)}_{slug(v)}", "label": f"{dim.capitalize()}: {v}",
                          "filtro": [col, v]})
    return specs


# ---------------------------------------------------------------------------
# INEI: tablas con una fila por periodo
# ---------------------------------------------------------------------------


def period_table(header: list[str], rows: list[dict], period_names: list[str]) -> Optional[dict]:
    """{"periodo": columna, "columnas": [numéricas]} si la tabla es una serie por periodo."""
    pcol = find_column(header, period_names)
    if not pcol or not rows:
        return None
    periods = [(r.get(pcol) or "").strip() for r in rows]
    if not all(re.fullmatch(r"(19|20)\d{2}", p) for p in periods) or len(set(periods)) != len(periods):
        return None
    numeric = [h for h in header if h != pcol and all(to_number(r.get(h, "")) is not None or not r.get(h) for r in rows)
               and any(to_number(r.get(h, "")) is not None for r in rows)]
    if not numeric:
        return None
    return {"periodo": pcol, "columnas": numeric}


def ensure(cond: bool, msg: str) -> None:
    if not cond:
        raise SourceError(msg)
