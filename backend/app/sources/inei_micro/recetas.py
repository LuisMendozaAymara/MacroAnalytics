"""Motor de recetas: de los ZIP de microdatos a indicadores ponderados.

Una receta (``data/inei_recetas/<id>.json``) declara, sin código:

- ``encuesta`` (clave del catálogo) y ``periodo_regex`` (qué periodos se procesan);
- ``tablas``: módulo, archivo dentro del ZIP, variables canónicas → nombres candidatos
  (por año si cambian), variables opcionales o que valen 0 si faltan, variables derivadas
  (expresiones), uniones con tablas auxiliares (deflactores) y el peso;
- ``geografias`` (nacional, área, departamento) e ``indicadores`` (proporción, media o
  total ponderados, con universo, condición, unidad y referencia de validación);
- ``comprobaciones`` internas (partición, orden, identidad contable).

Las expresiones admiten variables, números, + - * / // %, comparaciones, ``&`` ``|`` ``~``
y las funciones ``si(c, a, b)``, ``en(x, [..])``, ``ent(x)``, ``redondear(x)``,
``nvl(x, v)``; se evalúan con un intérprete propio sobre ``ast`` (sin ``eval``).

Una variable obligatoria que falta detiene la tabla con un error explícito
(``RecetaError``); una opcional que falta solo invalida los indicadores que la usan.
"""
from __future__ import annotations

import ast
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

from app.sources.inei_micro import config as C


class RecetaError(Exception):
    """Receta inaplicable a un periodo (variable faltante, archivo ausente, expresión inválida)."""


# ---------------------------------------------------------------------------
# Carga
# ---------------------------------------------------------------------------


def load_recipes(directory: Optional[Path] = None) -> list[dict]:
    out = []
    for path in sorted((directory or C.recipes_dir()).glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RecetaError(f"receta ilegible {path.name}: {exc}") from exc
        if data.get("activa", True):
            data.setdefault("id", path.stem)
            out.append(data)
    return out


def year_in(spec: str, year: int) -> bool:
    """«2004-2011», «2012-», «-2010» o «2015»."""
    spec = str(spec).strip()
    if "-" in spec:
        a, b = spec.split("-", 1)
        return (not a or year >= int(a)) and (not b or year <= int(b))
    return year == int(spec)


def table_variables(table: dict) -> dict[str, list[str]]:
    """Variables canónicas → candidatos; ``variables_mismo_nombre`` abrevia las que se llaman
    igual en el archivo (sin distinguir mayúsculas)."""
    out = {v: [v] for v in table.get("variables_mismo_nombre") or []}
    out.update({k: list(v or [k]) for k, v in (table.get("variables") or {}).items()})
    return out


def candidates_for(table: dict, canonical: str, year: int) -> list[str]:
    for span, override in (table.get("por_anio") or {}).items():
        if year_in(span, year) and canonical in override:
            return list(override[canonical])
    return table_variables(table).get(canonical) or [canonical]


# ---------------------------------------------------------------------------
# Expresiones
# ---------------------------------------------------------------------------

_BIN = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b, ast.FloorDiv: lambda a, b: a // b, ast.Mod: lambda a, b: a % b,
        ast.BitAnd: lambda a, b: a & b, ast.BitOr: lambda a, b: a | b}
_CMP = {ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b, ast.Lt: lambda a, b: a < b,
        ast.LtE: lambda a, b: a <= b, ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a >= b}


def variables_of(expr: str) -> set[str]:
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise RecetaError(f"expresión inválida «{expr}»: {exc}") from exc
    funcs = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} - funcs


def evaluate(expr: str, env: dict[str, Any]):
    """Evalúa ``expr`` con las columnas (pandas.Series) y constantes de ``env``."""
    import numpy as np
    import pandas as pd

    def to_series_bool(x):
        return x.astype(bool) if isinstance(x, pd.Series) else bool(x)

    def call(name: str, args: list):
        if name == "si":
            cond, a, b = args
            idx = next((v.index for v in (cond, a, b) if isinstance(v, pd.Series)), None)
            res = np.where(np.asarray(to_series_bool(cond)), a, b)
            return pd.Series(res, index=idx) if idx is not None else res
        if name == "en":
            x, values = args
            return x.isin(list(values)) if isinstance(x, pd.Series) else x in values
        if name == "ent":
            return np.floor(args[0])
        if name == "redondear":
            x = args[0]
            return x.round(int(args[1]) if len(args) > 1 else 0) if isinstance(x, pd.Series) else round(x)
        if name == "nvl":
            x = args[0]
            return x.fillna(args[1]) if isinstance(x, pd.Series) else (args[1] if x is None else x)
        raise RecetaError(f"función no permitida: {name}")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, (ast.List, ast.Tuple)):
            return [ev(e) for e in node.elts]
        if isinstance(node, ast.Name):
            if node.id not in env:
                raise RecetaError(f"variable faltante: {node.id}")
            return env[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            return _BIN[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp):
            v = ev(node.operand)
            if isinstance(node.op, ast.USub):
                return -v
            if isinstance(node.op, (ast.Invert, ast.Not)):
                return ~to_series_bool(v) if isinstance(v, pd.Series) else (not v)
        if isinstance(node, ast.BoolOp):
            vals = [to_series_bool(ev(v)) for v in node.values]
            out = vals[0]
            for v in vals[1:]:
                out = (out & v) if isinstance(node.op, ast.And) else (out | v)
            return out
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in _CMP:
            return _CMP[type(node.ops[0])](ev(node.left), ev(node.comparators[0]))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            return call(node.func.id, [ev(a) for a in node.args])
        raise RecetaError(f"construcción no permitida en la expresión: {ast.dump(node)[:80]}")

    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise RecetaError(f"expresión inválida «{expr}»: {exc}") from exc
    return ev(tree)


# ---------------------------------------------------------------------------
# Lectura de tablas (CSV o Stata dentro de ZIP, también anidados)
# ---------------------------------------------------------------------------


def _find_member(zf: zipfile.ZipFile, pattern: str) -> Optional[str]:
    rx = re.compile(pattern)
    names = [n for n in zf.namelist() if not n.endswith("/") and rx.search(n)]
    return sorted(names, key=len)[0] if names else None


def open_member(zip_path: Path, pattern: str, inside: Optional[str] = None) -> tuple[str, bytes]:
    """(nombre, contenido) del primer archivo del ZIP que casa con ``pattern`` (dentro de un
    ZIP interno que casa con ``inside``, si se indica)."""
    with zipfile.ZipFile(zip_path) as zf:
        if inside:
            inner = _find_member(zf, inside)
            if not inner:
                raise RecetaError(f"{zip_path.name}: no contiene un ZIP que case con {inside}")
            with zipfile.ZipFile(io.BytesIO(zf.read(inner))) as z2:
                name = _find_member(z2, pattern)
                if not name:
                    raise RecetaError(f"{zip_path.name}/{inner}: ningún archivo casa con {pattern}")
                return name, z2.read(name)
        name = _find_member(zf, pattern)
        if not name:
            raise RecetaError(f"{zip_path.name}: ningún archivo casa con {pattern}")
        return name, zf.read(name)


def _columns(name: str, data: bytes, encoding: str) -> list[str]:
    if name.lower().endswith(".dta"):
        import pandas as pd

        with pd.io.stata.StataReader(io.BytesIO(data)) as rd:
            return list(rd.variable_labels())  # claves = todas las variables (API pública)
    first = data.split(b"\n", 1)[0].decode(encoding, "replace").strip().lstrip("﻿")
    return [c.strip().strip('"') for c in first.split(csv_separator(data))]


def csv_separator(data: bytes) -> str:
    """Separador del CSV según la cabecera: el INEI pasó de «,» (hasta 2024) a «;» con coma
    decimal (2025)."""
    head = data.split(b"\n", 1)[0]
    return ";" if head.count(b";") > head.count(b",") else ","


def match_column(columns: list[str], candidates: list[str]) -> Optional[str]:
    """Primer candidato presente (sin distinguir mayúsculas; «re:<regex>» admite patrones)."""
    upper = {c.upper(): c for c in columns}
    for cand in candidates:
        if cand.startswith("re:"):
            rx = re.compile(cand[3:], re.I)
            hits = [c for c in columns if rx.search(c)]
            if len(hits) == 1:
                return hits[0]
            if len(hits) > 1:
                raise RecetaError(f"el patrón {cand} casa con varias columnas: {hits[:5]}")
        elif cand.upper() in upper:
            return upper[cand.upper()]
    return None


def read_table(zip_path: Path, table: dict, year: int, *, encoding: str = "latin-1"):
    """DataFrame con las variables canónicas de la tabla (numéricas) y el mapeo usado."""
    import pandas as pd

    name, data = open_member(zip_path, table["archivo"], table.get("dentro"))
    cols = _columns(name, data, encoding)
    optional = set(table.get("opcionales") or [])
    zero = set(table.get("cero_si_falta") or [])
    mapping: dict[str, Optional[str]] = {}
    missing: list[str] = []
    for canonical in table_variables(table):
        cands = candidates_for(table, canonical, year)
        col = match_column(cols, cands)
        mapping[canonical] = col
        if col is None and canonical not in optional and canonical not in zero:
            missing.append(f"{canonical} (candidatos: {', '.join(cands)})")
    if missing:
        raise RecetaError(f"{name} ({year}): faltan variables obligatorias: {'; '.join(missing)}")
    wanted = [c for c in mapping.values() if c]
    if name.lower().endswith(".dta"):
        df = pd.read_stata(io.BytesIO(data), columns=wanted, convert_categoricals=False,
                           convert_dates=False, preserve_dtypes=False)
    else:
        sep = csv_separator(data)
        df = pd.read_csv(io.BytesIO(data), usecols=wanted, dtype=str, encoding=encoding, sep=sep,
                         keep_default_na=False, low_memory=False)
        if sep == ";":  # coma decimal («584,1691») → punto
            df = df.apply(lambda col: col.str.replace(",", ".", regex=False))
    out = pd.DataFrame(index=df.index)
    for canonical, col in mapping.items():
        if col is None:
            if canonical in zero:
                out[canonical] = 0.0
            continue
        s = df[col]
        if s.dtype == object or str(s.dtype).startswith("str"):
            s = pd.to_numeric(s.astype(str).str.strip().replace("", None), errors="coerce")
        out[canonical] = s.astype(float)
    fill = table.get("rellenar_cero") or []
    for canonical in (list(out.columns) if fill == "*" else fill):
        if canonical in out:
            out[canonical] = out[canonical].fillna(0.0)
    return out, {"archivo": name, "variables": {k: v for k, v in mapping.items()}}


# ---------------------------------------------------------------------------
# Cálculo de un periodo
# ---------------------------------------------------------------------------


@dataclass
class PeriodResult:
    anio: int
    periodo: str
    fecha: str
    valores: dict[str, dict[str, dict]] = field(default_factory=dict)  # ind → geo → {valor, n, peso}
    comprobaciones: list[dict] = field(default_factory=list)
    errores: dict[str, str] = field(default_factory=dict)  # tabla o indicador → error
    mapeo: dict[str, dict] = field(default_factory=dict)


def _geo_codes(recipe: dict, breakdown: str) -> tuple[Optional[str], dict[str, tuple[str, str]]]:
    g = (recipe.get("geografias") or {}).get(breakdown) or {}
    codes = {str(k): (v[0], v[1]) for k, v in (g.get("codigos") or {}).items()}
    return g.get("variable"), codes


def _key(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else str(v)


def _period_date(recipe: dict, year: int, df_by_table: dict) -> str:
    rule = recipe.get("fecha") or {"tipo": "anio"}
    if rule.get("tipo") == "datos":
        df = df_by_table.get(rule["tabla"])
        if df is not None and rule.get("anio") in df and rule.get("mes") in df:
            ym = (df[rule["anio"]] * 100 + df[rule["mes"]]).dropna()
            if len(ym):
                top = int(ym.max())
                return f"{top // 100:04d}-{top % 100:02d}"
        raise RecetaError("no se pudo fechar el periodo con las variables de año y mes")
    return f"{year:04d}-01"


def compute_period(recipe: dict, files: dict[str, Path], year: int, period: str,
                   joins: Optional[dict[str, Path]] = None) -> PeriodResult:
    """Calcula todos los indicadores de la receta para un periodo.

    ``files``: tabla → ZIP descargado; ``joins``: tabla → ZIP del que salen las uniones
    (deflactores de la última edición)."""
    import numpy as np

    res = PeriodResult(anio=year, periodo=period, fecha="")
    frames: dict[str, Any] = {}
    min_n = int(recipe.get("minimo_observaciones", 30))
    for tname, table in (recipe.get("tablas") or {}).items():
        try:
            if tname not in files:
                raise RecetaError(f"módulo {table.get('modulo')} no descargado")
            df, mapping = read_table(files[tname], table, year)
            res.mapeo[tname] = mapping
            env: dict[str, Any] = {c: df[c] for c in df.columns}
            env["anio"] = year
            for name, expr in (table.get("derivadas") or {}).items():
                env[name] = evaluate(expr, env)
            for j in table.get("uniones") or []:
                _apply_join(env, j, (joins or {}).get(tname) or files[tname], year)
            for name, expr in (table.get("derivadas_tras_union") or {}).items():
                env[name] = evaluate(expr, env)
            env["__peso__"] = evaluate(table["peso"], env)
            frames[tname] = env
        except RecetaError as exc:
            res.errores[tname] = str(exc)
    try:
        res.fecha = _period_date(recipe, year, {t: e for t, e in frames.items()})
    except RecetaError as exc:
        res.errores["fecha"] = str(exc)
        return res

    for ind in recipe.get("indicadores") or []:
        env = frames.get(ind["tabla"])
        if env is None:
            continue
        try:
            res.valores[ind["id"]] = _indicator(recipe, ind, env, min_n)
        except RecetaError as exc:
            res.errores[ind["id"]] = str(exc)
        except Exception as exc:  # error de datos inesperado: se informa, no se publica
            res.errores[ind["id"]] = f"{type(exc).__name__}: {exc}"
    for chk in recipe.get("comprobaciones") or []:
        res.comprobaciones.append(_check(chk, res, frames))
    for ind in recipe.get("indicadores") or []:
        if ind["id"] in res.valores:
            res.comprobaciones.extend(_aggregation_checks(recipe, ind, res.valores[ind["id"]]))
    _ = np  # numpy cargado para las funciones del intérprete
    return res


def _apply_join(env: dict, join: dict, zip_path: Path, year: int) -> None:
    import pandas as pd

    name, data = open_member(zip_path, join["archivo"], join.get("dentro"))
    if name.lower().endswith(".dta"):
        table = pd.read_stata(io.BytesIO(data), convert_categoricals=False, preserve_dtypes=False)
    else:
        table = pd.read_csv(io.BytesIO(data))
    table.columns = [str(c).lower() for c in table.columns]
    keys = {k.lower(): v for k, v in (join.get("claves") or {}).items()}
    cols = {k.lower(): v for k, v in (join.get("columnas") or {}).items()}
    for k in list(keys) + list(cols):
        if k not in table.columns:
            raise RecetaError(f"{name}: falta la columna {k} para la unión")
    for v in keys.values():
        if v not in env:
            raise RecetaError(f"variable faltante para la unión: {v}")
    idx = next(s.index for s in env.values() if isinstance(s, pd.Series))
    left = pd.DataFrame({k: (env[v] if isinstance(env[v], pd.Series) else pd.Series(env[v], index=idx))
                         for k, v in keys.items()})
    for k in keys:
        left[k] = pd.to_numeric(left[k], errors="coerce")
        table[k] = pd.to_numeric(table[k], errors="coerce")
    merged = left.merge(table[list(keys) + list(cols)].drop_duplicates(list(keys)), how="left", on=list(keys))
    merged.index = left.index
    for src, dst in cols.items():
        env[dst] = merged[src].astype(float)
        if env[dst].isna().all():
            raise RecetaError(f"{name}: la unión no encontró {src} para {year}")


def _indicator(recipe: dict, ind: dict, env: dict, min_n: int) -> dict[str, dict]:
    import numpy as np
    import pandas as pd

    w = evaluate(ind["peso"], env) if ind.get("peso") else env["__peso__"]
    universe = (w > 0) & w.notna()
    if ind.get("universo"):
        universe &= evaluate(ind["universo"], env).astype(bool)
    kind = ind["tipo"]
    if kind == "media":
        x = evaluate(ind["valor"], env)
        if not isinstance(x, pd.Series):
            raise RecetaError("el valor de una media debe depender de los datos")
        universe &= x.notna() & np.isfinite(x)
        num = w.where(universe, 0.0) * x.where(universe, 0.0)
    else:
        cond = evaluate(ind["condicion"], env).astype(bool)
        num = w.where(universe & cond, 0.0)
    den = w.where(universe, 0.0)
    out: dict[str, dict] = {}
    scale = float(ind.get("escala", 1))
    for breakdown in ind.get("desgloses") or ["NACIONAL"]:
        var, codes = _geo_codes(recipe, breakdown)
        if breakdown == "NACIONAL" or not var:
            groups = {"NACIONAL": universe}
        else:
            g = env[var]
            groups = {codes[_key(v)][0]: universe & (g == v) for v in sorted(g[universe].dropna().unique())
                      if _key(v) in codes}
        for geo, mask in groups.items():
            n = int(mask.sum())
            d = float(den[mask].sum())
            if d <= 0:
                continue
            nm = float(num[mask].sum())
            value = 100.0 * nm / d if kind == "proporcion" else (nm / d if kind == "media" else nm / scale)
            out[geo] = {"valor": value, "n": n, "peso": d, "suficiente": n >= min_n}
    return out


def _aggregation_checks(recipe: dict, ind: dict, values: dict[str, dict]) -> list[dict]:
    """El valor nacional es el promedio ponderado (o la suma, en totales) de cada desglose."""
    out = []
    nat = values.get("NACIONAL")
    if not nat:
        return out
    for breakdown in ind.get("desgloses") or []:
        if breakdown == "NACIONAL":
            continue
        _var, codes = _geo_codes(recipe, breakdown)
        parts = [values[c] for c, _n in codes.values() if c in values]
        if not parts:
            continue
        weight = sum(p["peso"] for p in parts)
        if ind["tipo"] == "total":
            agg = sum(p["valor"] for p in parts)
        else:
            agg = sum(p["valor"] * p["peso"] for p in parts) / weight if weight else float("nan")
        cover = weight / nat["peso"] if nat["peso"] else 0.0
        ok = abs(agg - nat["valor"]) <= 1e-6 * max(1.0, abs(nat["valor"])) and abs(cover - 1) <= 1e-9
        out.append({"tipo": "agregacion", "indicadores": [ind["id"]], "desglose": breakdown, "ok": ok,
                    "detalle": f"nacional {nat['valor']:.6f} vs agregado {agg:.6f}; cobertura del peso {cover:.6f}"})
    return out


def _check(chk: dict, res: PeriodResult, frames: dict) -> dict:
    import numpy as np

    kind = chk["tipo"]
    base = {"tipo": kind, "indicadores": list(chk.get("indicadores") or [chk.get("indicador") or chk.get("a")]),
            "ok": False}
    try:
        if kind == "particion":
            env = frames[chk["tabla"]]
            w = env["__peso__"]
            var = env[chk["variable"]]
            valid = var.isin(chk["categorias"])
            total = float(w[w > 0].sum())
            shares = [100.0 * float(w[(var == c) & (w > 0)].sum()) / total for c in chk["categorias"]]
            s = sum(shares)
            ok = abs(s - 100.0) <= float(chk.get("tolerancia", 1e-6)) and bool(valid[w > 0].all())
            return {**base, "ok": ok, "detalle": f"suma de categorías {s:.8f} ({', '.join(f'{x:.4f}' for x in shares)}); "
                                                 f"sin código válido: {int((~valid[w > 0]).sum())}"}
        if kind == "orden":
            a, b = res.valores.get(chk["a"]) or {}, res.valores.get(chk["b"]) or {}
            bad = [g for g in a if g in b and a[g]["valor"] > b[g]["valor"] + 1e-9]
            return {**base, "ok": not bad and bool(a), "detalle": f"{chk['a']} ≤ {chk['b']} en {len(a)} geografías; fallan: {bad[:5]}"}
        if kind == "identidad":
            env = frames[chk["tabla"]]
            diff = (evaluate(chk["izquierda"], env) - evaluate(chk["derecha"], env)).abs()
            mx = float(np.nanmax(diff.to_numpy())) if len(diff) else 0.0
            return {**base, "ok": mx <= float(chk.get("tolerancia", 1.0)),
                    "detalle": f"máxima diferencia por registro {mx:.4f} (tolerancia {chk.get('tolerancia', 1.0)})"}
        if kind == "rango":
            vals = res.valores.get(chk["indicador"]) or {}
            bad = [g for g, v in vals.items() if not (chk["min"] <= v["valor"] <= chk["max"])]
            return {**base, "ok": not bad and bool(vals), "detalle": f"fuera de [{chk['min']}, {chk['max']}]: {bad[:5]}"}
    except (KeyError, RecetaError) as exc:
        return {**base, "detalle": f"no evaluable: {exc}"}
    return {**base, "detalle": f"tipo de comprobación desconocido: {kind}"}


def tables_needed(recipe: dict) -> dict[str, str]:
    """Tabla → código de módulo."""
    return {t: str(spec["modulo"]) for t, spec in (recipe.get("tablas") or {}).items()}


def indicator_vars(ind: dict) -> Iterable[str]:
    for k in ("universo", "condicion", "valor"):
        if ind.get(k):
            yield from variables_of(ind[k])
