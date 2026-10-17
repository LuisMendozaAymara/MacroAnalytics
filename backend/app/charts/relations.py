"""Estadísticas relacionales entre dos series (funciones puras, sin numpy).

Se usan para elegir y describir las vistas de consultas con 2+ series:
correlación de Pearson, regresión lineal, correlación cruzada por rezagos,
correlación móvil, rebase a 100 y diferencial. Todas toleran valores None y
series cortas: ante datos insuficientes devuelven None o listas vacías.

Convención de rezagos: `lag = k > 0` correlaciona x(t) con y(t + k), es decir,
x se adelanta a y en k períodos; `k < 0` indica que y se adelanta a x.
"""
from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass, field
from typing import Iterable, Sequence

_PCT_KINDS = ("monthly_pct", "annual_pct", "cumulative_pct")

# Umbrales de elegibilidad de las vistas relacionales.
SCATTER_MIN_POINTS = 24
LAG_MIN_POINTS = 36
ROLLING_MIN_POINTS = 36
ROLLING_WINDOW = 12
MAX_LAG = 12
# Dos series son de magnitud comparable si sus medianas |x| difieren menos de 5×.
MAGNITUDE_RATIO_MAX = 5.0
# Mínimo de pares para calcular una correlación a un rezago dado.
_MIN_PAIRS = 8

RELATION_TYPES = (
    "difference",
    "spread",
    "index100",
    "dual_axis",
    "scatter_regression",
    "lag_correlation",
    "rolling_correlation",
)
# Vistas sencillas (aptas para ciudadanos) frente a analíticas.
SIMPLE_RELATION_TYPES = ("difference", "index100", "dual_axis", "spread")
ADVANCED_RELATION_TYPES = ("scatter_regression", "lag_correlation", "rolling_correlation")


# ── Utilidades ───────────────────────────────────────────────────────────────

def _finite(v: object) -> float | None:
    if v is None:
        return None
    try:
        f = float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _median(xs: Sequence[float]) -> float:
    s = sorted(xs)
    n = len(s)
    if n == 0:
        return 0.0
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2


def _pairs(xs: Sequence[float | None], ys: Sequence[float | None]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for x, y in zip(xs, ys):
        fx, fy = _finite(x), _finite(y)
        if fx is not None and fy is not None:
            out.append((fx, fy))
    return out


# ── Alineación ───────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class AlignedPair:
    """Observaciones de dos series en las fechas que ambas tienen con dato."""

    dates: list[str]
    xs: list[float]
    ys: list[float]

    @property
    def n(self) -> int:
        return len(self.dates)


def align_series(a: Iterable[dict], b: Iterable[dict]) -> AlignedPair:
    """Empareja por fecha exacta ({date, value}); omite fechas con algún None."""
    b_map: dict[str, float] = {}
    for p in b:
        v = _finite(p.get("value"))
        if v is not None and p.get("date"):
            b_map[str(p["date"])] = v
    dates: list[str] = []
    xs: list[float] = []
    ys: list[float] = []
    seen: set[str] = set()
    for p in a:
        d = str(p.get("date") or "")
        x = _finite(p.get("value"))
        if not d or x is None or d in seen or d not in b_map:
            continue
        seen.add(d)
        dates.append(d)
        xs.append(x)
        ys.append(b_map[d])
    order = sorted(range(len(dates)), key=lambda i: dates[i])
    return AlignedPair(
        dates=[dates[i] for i in order],
        xs=[xs[i] for i in order],
        ys=[ys[i] for i in order],
    )


# ── Correlación y regresión ──────────────────────────────────────────────────

def pearson(xs: Sequence[float | None], ys: Sequence[float | None]) -> float | None:
    """Coeficiente de correlación de Pearson (None si <3 pares o varianza nula)."""
    pairs = _pairs(xs, ys)
    n = len(pairs)
    if n < 3:
        return None
    mx = _mean([p[0] for p in pairs])
    my = _mean([p[1] for p in pairs])
    sxy = sum((x - mx) * (y - my) for x, y in pairs)
    sxx = sum((x - mx) ** 2 for x, _ in pairs)
    syy = sum((y - my) ** 2 for _, y in pairs)
    if sxx <= 0 or syy <= 0:
        return None
    r = sxy / math.sqrt(sxx * syy)
    return max(-1.0, min(1.0, r))


@dataclass(frozen=True)
class LinearFit:
    """Ajuste por mínimos cuadrados y = intercept + slope · x."""

    slope: float
    intercept: float
    r: float
    r2: float
    n: int


def linear_fit(xs: Sequence[float | None], ys: Sequence[float | None]) -> LinearFit | None:
    pairs = _pairs(xs, ys)
    n = len(pairs)
    if n < 3:
        return None
    mx = _mean([p[0] for p in pairs])
    my = _mean([p[1] for p in pairs])
    sxx = sum((x - mx) ** 2 for x, _ in pairs)
    syy = sum((y - my) ** 2 for _, y in pairs)
    if sxx <= 0 or syy <= 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in pairs)
    slope = sxy / sxx
    r = max(-1.0, min(1.0, sxy / math.sqrt(sxx * syy)))
    return LinearFit(slope=slope, intercept=my - slope * mx, r=r, r2=r * r, n=n)


@dataclass(frozen=True)
class LagCorrelation:
    lag: int
    r: float | None
    n: int


def lagged_correlation(
    xs: Sequence[float | None], ys: Sequence[float | None], lag: int
) -> LagCorrelation:
    """corr(x(t), y(t + lag)) sobre los pares válidos."""
    if lag >= 0:
        a, b = list(xs[: len(xs) - lag] if lag else xs), list(ys[lag:])
    else:
        a, b = list(xs[-lag:]), list(ys[: len(ys) + lag])
    m = min(len(a), len(b))
    pairs = _pairs(a[:m], b[:m])
    if len(pairs) < _MIN_PAIRS:
        return LagCorrelation(lag=lag, r=None, n=len(pairs))
    return LagCorrelation(
        lag=lag,
        r=pearson([p[0] for p in pairs], [p[1] for p in pairs]),
        n=len(pairs),
    )


def cross_correlation(
    xs: Sequence[float | None], ys: Sequence[float | None], max_lag: int = MAX_LAG
) -> list[LagCorrelation]:
    """Correlación cruzada para rezagos −max_lag … +max_lag."""
    return [lagged_correlation(xs, ys, k) for k in range(-max_lag, max_lag + 1)]


def best_lag(ccf: Sequence[LagCorrelation]) -> LagCorrelation | None:
    """Rezago con mayor |r|; ante empates (±0,005) gana el de menor |rezago|."""
    valid = [c for c in ccf if c.r is not None]
    if not valid:
        return None
    top = max(abs(c.r) for c in valid)  # type: ignore[arg-type]
    near = [c for c in valid if abs(c.r) >= top - 0.005]  # type: ignore[arg-type]
    return min(near, key=lambda c: (abs(c.lag), -abs(c.r)))  # type: ignore[arg-type]


def rolling_correlation(
    xs: Sequence[float | None], ys: Sequence[float | None], window: int = ROLLING_WINDOW
) -> list[float | None]:
    """r de Pearson en ventanas móviles; las primeras `window − 1` quedan en None."""
    out: list[float | None] = []
    for i in range(len(xs)):
        if i + 1 < window:
            out.append(None)
            continue
        lo = i + 1 - window
        pairs = _pairs(xs[lo : i + 1], ys[lo : i + 1])
        out.append(
            pearson([p[0] for p in pairs], [p[1] for p in pairs])
            if len(pairs) >= max(3, window - 2)
            else None
        )
    return out


# ── Transformaciones ─────────────────────────────────────────────────────────

def rebase_100(values: Sequence[float | None], base: float) -> list[float | None]:
    """Índice base 100: valor / base · 100 (None si la base no es positiva)."""
    if base is None or base <= 0:
        return [None for _ in values]
    return [None if (f := _finite(v)) is None else f / base * 100.0 for v in values]


def spread(xs: Sequence[float | None], ys: Sequence[float | None]) -> list[float | None]:
    """Diferencial x − y punto a punto."""
    out: list[float | None] = []
    for x, y in zip(xs, ys):
        fx, fy = _finite(x), _finite(y)
        out.append(None if fx is None or fy is None else fx - fy)
    return out


def period_changes(values: Sequence[float | None], *, is_pct: bool) -> list[float | None]:
    """Base estacionaria para rezagos: tasas tal cual; niveles → variación %.

    Si el nivel no es estrictamente positivo se usa la diferencia simple. El
    primer elemento queda en None para conservar la alineación por fecha.
    """
    vals = [_finite(v) for v in values]
    if is_pct:
        return list(vals)
    positive = all(v is None or v > 0 for v in vals)
    out: list[float | None] = [None]
    for prev, cur in zip(vals, vals[1:]):
        if prev is None or cur is None:
            out.append(None)
        elif positive:
            out.append((cur - prev) / prev * 100.0)
        else:
            out.append(cur - prev)
    return out[: len(vals)]


def magnitude_ratio(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """Cociente (≥1) entre las medianas de |x| y |y|; None si alguna es 0."""
    mx = _median([abs(v) for v in xs])
    my = _median([abs(v) for v in ys])
    if mx <= 0 or my <= 0:
        return None
    return max(mx, my) / min(mx, my)


_UNKNOWN_UNITS = ("", "-", "—", "–", "n.d.", "nd", "s.u.")


def is_unknown_unit(unit: str | None) -> bool:
    return (unit or "").strip().lower() in _UNKNOWN_UNITS


def unit_key(unit: str | None, value_kind: str = "level") -> str:
    """Unidad normalizada para decidir si dos series se miden igual ("" = desconocida)."""
    if value_kind in _PCT_KINDS or "%" in (unit or ""):
        return "%"
    if is_unknown_unit(unit):
        return ""
    text = unicodedata.normalize("NFKD", unit or "").encode("ascii", "ignore").decode("ascii")
    return " ".join(text.lower().split())


# ── Relación de un par de series ─────────────────────────────────────────────

@dataclass(frozen=True)
class PairRelation:
    """Rasgos y estadísticas de un par (serie principal x, comparada y)."""

    n: int = 0
    ppy: int = 12
    same_unit: bool = False
    comparable: bool = False
    both_positive: bool = False
    any_pct: bool = False
    pearson_r: float | None = None
    fit: LinearFit | None = None
    lags: list[LagCorrelation] = field(default_factory=list)
    best: LagCorrelation | None = None
    lag_basis: str = "variaciones"
    rolling: list[float | None] = field(default_factory=list)
    aligned: AlignedPair = field(default_factory=lambda: AlignedPair([], [], []))

    # Elegibilidad de cada vista relacional según los datos.
    def eligible(self, chart_type: str) -> bool:
        if self.n < 3:
            return False
        if chart_type == "difference":
            return self.comparable
        if chart_type == "spread":
            return self.comparable and self.n >= 6
        if chart_type == "index100":
            return not self.comparable and self.both_positive and not self.any_pct
        if chart_type == "dual_axis":
            # Doble eje solo cuando no cabe la base 100 (tasas o valores ≤ 0):
            # dos escalas en un gráfico se leen peor que un índice común.
            return not self.comparable and not self.eligible("index100")
        if chart_type == "scatter_regression":
            return self.n >= SCATTER_MIN_POINTS and self.fit is not None
        if chart_type == "lag_correlation":
            return self.n >= LAG_MIN_POINTS and self.ppy == 12 and self.best is not None
        if chart_type == "rolling_correlation":
            return self.n >= ROLLING_MIN_POINTS and any(r is not None for r in self.rolling)
        return False

    def eligible_types(self) -> list[str]:
        return [t for t in RELATION_TYPES if self.eligible(t)]

    def primary_simple_type(self) -> str | None:
        """Vista relacional más sencilla disponible (prioridad para ciudadanos)."""
        for t in ("difference", "index100", "dual_axis"):
            if self.eligible(t):
                return t
        return None

    def as_metadata(self) -> dict:
        return {
            "pearson_r": _round(self.pearson_r, 4),
            "r2": _round(self.fit.r2 if self.fit else None, 4),
            "n": self.n,
            "slope": _round(self.fit.slope if self.fit else None, 6),
            "intercept": _round(self.fit.intercept if self.fit else None, 6),
            "best_lag": self.best.lag if self.best else None,
            "best_lag_r": _round(self.best.r if self.best else None, 4),
            "lag_basis": self.lag_basis,
            "same_unit": self.same_unit,
            "comparable": self.comparable,
        }


def _round(v: float | None, digits: int) -> float | None:
    return None if v is None else round(v, digits)


def compute_pair_relation(
    main: Sequence[dict],
    compare: Sequence[dict],
    *,
    main_unit: str = "",
    compare_unit: str = "",
    main_kind: str = "level",
    compare_kind: str = "level",
    ppy: int = 12,
) -> PairRelation:
    """Rasgos del par a partir de las series procesadas ({date, value})."""
    aligned = align_series(main, compare)
    n = aligned.n
    key_a, key_b = unit_key(main_unit, main_kind), unit_key(compare_unit, compare_kind)
    same_unit = bool(key_a) and key_a == key_b  # unidad desconocida ≠ misma unidad
    any_pct = main_kind in _PCT_KINDS or compare_kind in _PCT_KINDS
    if n < 3:
        return PairRelation(n=n, ppy=ppy, same_unit=same_unit, any_pct=any_pct, aligned=aligned)

    ratio = magnitude_ratio(aligned.xs, aligned.ys)
    comparable = same_unit and (ratio is None or ratio <= MAGNITUDE_RATIO_MAX)
    both_positive = min(aligned.xs) > 0 and min(aligned.ys) > 0

    # Rezagos y correlación móvil sobre variaciones: en niveles con tendencia la
    # correlación sale alta en cualquier rezago (correlación espuria).
    main_pct = main_kind in _PCT_KINDS
    cmp_pct = compare_kind in _PCT_KINDS
    cx = period_changes(aligned.xs, is_pct=main_pct)
    cy = period_changes(aligned.ys, is_pct=cmp_pct)
    lag_basis = "niveles" if main_pct and cmp_pct else "variaciones"

    lags = cross_correlation(cx, cy, MAX_LAG) if n >= LAG_MIN_POINTS and ppy == 12 else []
    rolling = rolling_correlation(cx, cy, ROLLING_WINDOW) if n >= ROLLING_MIN_POINTS else []
    return PairRelation(
        n=n,
        ppy=ppy,
        same_unit=same_unit,
        comparable=comparable,
        both_positive=both_positive,
        any_pct=any_pct,
        pearson_r=pearson(aligned.xs, aligned.ys),
        fit=linear_fit(aligned.xs, aligned.ys),
        lags=lags,
        best=best_lag(lags),
        lag_basis=lag_basis,
        rolling=rolling,
        aligned=aligned,
    )


# ── Textos (sin LLM) ─────────────────────────────────────────────────────────

_PERIOD_WORD = {12: ("mes", "meses"), 4: ("trimestre", "trimestres"), 2: ("semestre", "semestres"),
                1: ("año", "años"), 252: ("día", "días")}


def period_word(ppy: int, k: int) -> str:
    one, many = _PERIOD_WORD.get(ppy, ("período", "períodos"))
    return one if abs(k) == 1 else many


def strength_word(r: float) -> str:
    a = abs(r)
    if a >= 0.7:
        return "fuerte"
    if a >= 0.4:
        return "moderada"
    if a >= 0.2:
        return "débil"
    return "muy débil o nula"


def lag_sentence(x_label: str, y_label: str, best: LagCorrelation | None, ppy: int = 12) -> str:
    """Interpretación del rezago de máxima correlación."""
    if best is None or best.r is None:
        return "No hay datos suficientes para estimar adelantos o rezagos."
    if abs(best.r) < 0.2:
        return (
            f"No se aprecia una relación de adelanto o rezago clara entre {x_label} y "
            f"{y_label} (|r| máximo = {abs(best.r):.2f})."
        )
    k = best.lag
    if k == 0:
        return (
            f"La relación más fuerte es contemporánea (rezago 0, r = {best.r:.2f}): "
            f"{x_label} y {y_label} se mueven a la vez."
        )
    lead, follow = (x_label, y_label) if k > 0 else (y_label, x_label)
    sign = "en el mismo sentido" if best.r > 0 else "en sentido opuesto"
    return (
        f"{lead} tiende a anticipar a {follow} en {abs(k)} {period_word(ppy, k)} "
        f"(r = {best.r:.2f}, {sign})."
    )
