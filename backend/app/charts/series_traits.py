"""Rasgos estadísticos de una serie para elegir visualizaciones según los datos.

Funciones puras, sin dependencias externas y tolerantes a valores None o a
series muy cortas: ante datos insuficientes devuelven rasgos neutros.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Sequence

_PCT_KINDS = ("monthly_pct", "annual_pct", "cumulative_pct")

_FREQ_TO_PPY = {
    "mensual": 12,
    "diaria": 252,  # días hábiles: el cliente BCRP conserva fechas YYYY-MM-DD
    "trimestral": 4,
    "semestral": 2,
    "anual": 1,
}


@dataclass(frozen=True)
class SeriesTraits:
    """Resumen cuantitativo de la serie principal de una consulta."""

    n_points: int = 0
    frequency: int = 12          # períodos por año
    volatility: float = 0.0      # σ(Δ) / σ(nivel): 0 suave … ≥1 ruidosa
    sign_changes: float = 0.0    # proporción de cambios de signo (nivel o Δ)
    trend_strength: float = 0.0  # R² del ajuste lineal
    seasonality: float = 0.0     # |autocorrelación| media a rezago estacional
    near_zero: bool = False
    crosses_zero: bool = False
    is_pct: bool = False
    recent_break: float = 0.0    # z del promedio reciente frente al previo
    flat_share: float = 0.0      # proporción de períodos sin cambio (escalones)

    @property
    def is_volatile(self) -> bool:
        return self.volatility >= 0.6

    @property
    def is_seasonal(self) -> bool:
        return self.seasonality >= SEASONAL_THRESHOLD

    @property
    def has_trend(self) -> bool:
        return self.trend_strength >= 0.6

    @property
    def has_break(self) -> bool:
        return abs(self.recent_break) >= 1.0

    def as_dict(self) -> dict:
        return {
            "n_points": self.n_points,
            "frequency": self.frequency,
            "volatility": round(self.volatility, 3),
            "sign_changes": round(self.sign_changes, 3),
            "trend_strength": round(self.trend_strength, 3),
            "seasonality": round(self.seasonality, 3),
            "near_zero": self.near_zero,
            "crosses_zero": self.crosses_zero,
            "is_pct": self.is_pct,
            "recent_break": round(self.recent_break, 3),
            "flat_share": round(self.flat_share, 3),
        }


SEASONAL_THRESHOLD = 0.3


def periods_per_year(frequency: str | None = None, dates: Sequence[str] | None = None) -> int:
    """Períodos por año desde la etiqueta de frecuencia o, si falta, desde las fechas."""
    if frequency:
        ppy = _FREQ_TO_PPY.get(str(frequency).strip().lower())
        if ppy:
            return ppy
    inferred = _infer_ppy_from_dates(dates or [])
    return inferred or 12


def _infer_ppy_from_dates(dates: Sequence[str]) -> int | None:
    months: list[int] = []
    for d in dates:
        try:
            y, m = int(str(d)[:4]), int(str(d)[5:7])
        except (TypeError, ValueError):
            continue
        months.append(y * 12 + m)
    if len(months) < 3:
        return None
    gaps = sorted(b - a for a, b in zip(months, months[1:]) if b > a)
    if not gaps:
        return None
    gap = gaps[len(gaps) // 2]
    if gap <= 1:
        return 12
    if gap <= 3:
        return 4
    if gap <= 6:
        return 2
    return 1


def _mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _std(xs: Sequence[float]) -> float:
    if len(xs) < 2:
        return 0.0
    m = _mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def _clean(values: Iterable[float | None]) -> list[float]:
    out: list[float] = []
    for v in values:
        if v is None:
            continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(f):
            out.append(f)
    return out


def _diffs(xs: Sequence[float]) -> list[float]:
    return [b - a for a, b in zip(xs, xs[1:])]


def _r_squared(xs: Sequence[float]) -> float:
    n = len(xs)
    if n < 3:
        return 0.0
    t_mean = (n - 1) / 2
    y_mean = _mean(xs)
    sxx = sum((i - t_mean) ** 2 for i in range(n))
    sxy = sum((i - t_mean) * (y - y_mean) for i, y in enumerate(xs))
    syy = sum((y - y_mean) ** 2 for y in xs)
    if sxx == 0 or syy == 0:
        return 0.0
    return max(0.0, min(1.0, (sxy * sxy) / (sxx * syy)))


def _autocorr(xs: Sequence[float], lag: int) -> float | None:
    n = len(xs)
    if lag <= 0 or n <= lag + 2:
        return None
    m = _mean(xs)
    den = sum((x - m) ** 2 for x in xs)
    if den == 0:
        return None
    num = sum((xs[i] - m) * (xs[i + lag] - m) for i in range(n - lag))
    return num / den


def _share_sign_flips(xs: Sequence[float]) -> float:
    signs = [1 if x > 0 else -1 for x in xs if x != 0]
    if len(signs) < 2:
        return 0.0
    flips = sum(1 for a, b in zip(signs, signs[1:]) if a != b)
    return flips / (len(signs) - 1)


def volatility(values: Sequence[float]) -> float:
    """σ de los cambios período a período relativa a la dispersión del nivel.

    Es una variante adimensional del coeficiente de variación de los cambios:
    ~0 para trayectorias suaves (tendencias, paseos aleatorios) y ≥1 para
    series que oscilan alrededor de su media (ruido, tasas mensuales).
    """
    if len(values) < 4:
        return 0.0
    level_sd = _std(values)
    if level_sd == 0:
        return 0.0
    return min(2.0, _std(_diffs(values)) / level_sd)


def seasonality(values: Sequence[float], ppy: int, *, is_pct: bool) -> float:
    """|Autocorrelación| media a los rezagos estacionales (12/24 o 4/8)."""
    if ppy not in (12, 4):
        return 0.0
    base = list(values) if is_pct else _diffs(values)
    if len(base) < 2 * ppy + 2:
        return 0.0
    corrs = [
        abs(c)
        for k in (1, 2)
        if (c := _autocorr(base, k * ppy)) is not None and len(base) >= k * ppy + ppy
    ]
    return max(0.0, min(1.0, _mean(corrs))) if corrs else 0.0


def recent_break(values: Sequence[float], ppy: int) -> float:
    """z del promedio del último año frente al promedio previo."""
    window = max(4, min(12, ppy))
    if len(values) < window + 6:
        return 0.0
    recent, prior = values[-window:], values[:-window]
    sd = _std(prior)
    if sd == 0:
        return 0.0
    return max(-5.0, min(5.0, (_mean(recent) - _mean(prior)) / sd))


def compute_series_traits(
    values: Iterable[float | None],
    dates: Sequence[str] | None = None,
    *,
    frequency: str | None = None,
    value_kind: str = "level",
) -> SeriesTraits:
    """Calcula los rasgos de la serie procesada (valores None se ignoran)."""
    xs = _clean(values)
    ppy = periods_per_year(frequency, dates)
    is_pct = value_kind in _PCT_KINDS
    n = len(xs)
    if n < 2:
        return SeriesTraits(n_points=n, frequency=ppy, is_pct=is_pct)

    mn, mx = min(xs), max(xs)
    crosses = mn < 0 < mx
    sd = _std(xs)
    mean_abs = _mean([abs(x) for x in xs])
    near_zero = crosses or (sd > 0 and mean_abs < 0.5 * sd) or mean_abs == 0

    d = _diffs(xs)
    sign_base = xs if crosses else d
    flat = sum(1 for v in d if abs(v) <= 1e-9 * max(1.0, mean_abs)) / len(d) if d else 0.0

    return SeriesTraits(
        n_points=n,
        frequency=ppy,
        volatility=volatility(xs),
        sign_changes=_share_sign_flips(sign_base),
        trend_strength=_r_squared(xs),
        seasonality=seasonality(xs, ppy, is_pct=is_pct),
        near_zero=near_zero,
        crosses_zero=crosses,
        is_pct=is_pct,
        recent_break=recent_break(xs, ppy),
        flat_share=flat,
    )


def traits_from_points(
    data: Sequence[dict],
    *,
    frequency: str | None = None,
    value_kind: str = "level",
) -> SeriesTraits:
    """Atajo para listas de {date, value} producidas por process_series."""
    return compute_series_traits(
        [p.get("value") for p in data],
        [p.get("date", "") for p in data if p.get("value") is not None],
        frequency=frequency,
        value_kind=value_kind,
    )
