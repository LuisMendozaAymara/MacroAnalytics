"""Alineación de frecuencias entre series de distintas fuentes (mensual del BCRP frente a
anual del Banco Mundial o del FMI).

Para relacionar o comparar series de frecuencias distintas se agrega la de mayor frecuencia
a la frecuencia común más baja con el PROMEDIO de los periodos completos (12 meses en un año,
4 trimestres o 3 meses en un trimestre; los datos diarios se promedian primero por mes con
al menos 10 observaciones). Un periodo incompleto se omite. Con años completos, el promedio
y la suma difieren en un factor constante (12), así que la correlación, los rezagos y la
base 100 no cambian; el aviso al usuario dice que se usó el promedio.

Las cifras de la serie de menor frecuencia no se tocan.
"""
from __future__ import annotations

import dataclasses
from collections import defaultdict
from typing import Optional

_RANK = {"diaria": 0, "mensual": 1, "trimestral": 2, "semestral": 3, "anual": 4}
_LABEL = {"mensual": "mensuales", "trimestral": "trimestrales", "anual": "anuales", "diaria": "diarios"}


def lowest_frequency(freqs: list[str]) -> Optional[str]:
    known = [f for f in freqs if f in _RANK]
    if not known:
        return None
    return max(known, key=lambda f: _RANK[f])


def _period_key(date: str, target: str) -> Optional[str]:
    y, m = date[:4], int(date[5:7]) if len(date) >= 7 else 1
    if target == "anual":
        return f"{y}-01"
    if target == "trimestral":
        q_end = ((m - 1) // 3 + 1) * 3
        return f"{y}-{q_end:02d}"  # convención BCRPData: el trimestre en su último mes
    if target == "mensual":
        return date[:7]
    return None


def _daily_to_monthly(obs: list[dict]) -> list[dict]:
    acc: dict[str, list[float]] = defaultdict(list)
    for o in obs:
        if o.get("value") is not None:
            acc[o["date"][:7]].append(float(o["value"]))
    return [{"date": k, "value": round(sum(v) / len(v), 6)} for k, v in sorted(acc.items()) if len(v) >= 10]


def aggregate(obs: list[dict], source_freq: str, target: str) -> list[dict]:
    """Promedio de los periodos completos de ``obs`` en la frecuencia ``target``."""
    if source_freq == target or _RANK.get(source_freq, 9) >= _RANK.get(target, -1):
        return [dict(o) for o in obs]
    if source_freq == "diaria":
        obs, source_freq = _daily_to_monthly(obs), "mensual"
        if target == "mensual":
            return obs
    need = {("mensual", "anual"): 12, ("mensual", "trimestral"): 3, ("trimestral", "anual"): 4,
            ("semestral", "anual"): 2}.get((source_freq, target))
    if need is None:
        return [dict(o) for o in obs]
    groups: dict[str, list[float]] = defaultdict(list)
    for o in obs:
        if o.get("value") is None:
            continue
        key = _period_key(o["date"], target)
        if key:
            groups[key].append(float(o["value"]))
    return [{"date": k, "value": round(sum(v) / len(v), 6)} for k, v in sorted(groups.items()) if len(v) >= need]


def align_frequencies(raw_by_code: dict[str, list[dict]], metas: dict[str, object]
                      ) -> tuple[dict[str, list[dict]], dict[str, object], Optional[str]]:
    """Lleva todas las series a la frecuencia común más baja.

    Devuelve (observaciones alineadas, metadatos con la frecuencia nueva, aviso) o los
    mismos objetos y ``None`` si ya coinciden."""
    freqs = {c: getattr(m, "frequency", "") for c, m in metas.items() if m is not None}
    target = lowest_frequency(list(freqs.values()))
    if target is None or len(set(freqs.values())) <= 1:
        return raw_by_code, metas, None
    out = dict(raw_by_code)
    new_metas = dict(metas)
    changed: list[str] = []
    for code, freq in freqs.items():
        if freq == target or code not in raw_by_code:
            continue
        out[code] = aggregate(raw_by_code[code], freq, target)
        new_metas[code] = dataclasses.replace(metas[code], frequency=target)
        changed.append(code)
    if not changed:
        return raw_by_code, metas, None
    note = (f"Para comparar series de distinta frecuencia, los datos "
            f"{', '.join(sorted({_LABEL.get(freqs[c], freqs[c]) for c in changed}))} se agregaron a "
            f"{_LABEL.get(target, target)} con el promedio de cada periodo completo.")
    return out, new_metas, note
