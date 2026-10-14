"""
Filtra observaciones por rango y transforma según tipo de análisis y naturaleza de la serie.
"""

from typing import Optional


def process_series(
    observations: list[dict],
    date_from: str,
    date_to: str,
    analysis_type: str,
    value_kind: str = "level",
) -> list[dict]:
    filtered = [
        obs for obs in observations
        # date[:7]: las series diarias usan YYYY-MM-DD y el rango es mensual (YYYY-MM).
        if date_from[:7] <= obs["date"][:7] <= date_to[:7]
    ]

    if not filtered:
        return []

    if analysis_type == "variation":
        if value_kind in ("monthly_pct", "annual_pct", "cumulative_pct"):
            # La serie ya expresa variación según metadatos BCRP; no recalcular
            return [{"date": o["date"], "value": o["value"]} for o in filtered]
        return _compute_monthly_variation(filtered)

    if analysis_type == "point":
        valid = [o for o in filtered if o["value"] is not None]
        if not valid:
            return []
        last = valid[-1]
        return [{"date": last["date"], "value": last["value"]}]

    return [{"date": o["date"], "value": o["value"]} for o in filtered]


def _compute_monthly_variation(observations: list[dict]) -> list[dict]:
    result = []
    for i, obs in enumerate(observations):
        if i == 0:
            result.append({"date": obs["date"], "value": None})
            continue
        prev = observations[i - 1]["value"]
        curr = obs["value"]
        if prev is not None and curr is not None and prev != 0:
            variation = ((curr - prev) / abs(prev)) * 100
            result.append({"date": obs["date"], "value": round(variation, 4)})
        else:
            result.append({"date": obs["date"], "value": None})
    return result
