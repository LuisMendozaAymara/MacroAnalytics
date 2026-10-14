"""Corrección conservadora de typos para la recuperación de series.

La guardia de dominio ya reconoce «esportaciones» como vocabulario económico, pero la
búsqueda (semántica y textual) seguía usando la palabra mal escrita y devolvía series
sin relación (typ_07: «esportaciones del peru 2023» → transferencias LBTR). Aquí solo
se corrigen palabras que la guardia identifica como typo de una raíz económica conocida
(no las que ya empiezan por ella), reemplazándolas por la palabra del catálogo BCRP más
parecida que empieza por esa raíz. El texto original se conserva para el LLM.
"""
from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache

from app.nlq.query_planner import normalize_text

_TOKEN_RE = re.compile(r"[a-z]+")


@lru_cache(maxsize=1)
def _catalog_vocabulary() -> Counter:
    from app.catalog.metadata_catalog import get_catalog

    vocab: Counter = Counter()
    for meta in get_catalog()._by_code.values():  # noqa: SLF001 (catálogo en memoria)
        blob = normalize_text(f"{meta.name_short} {meta.group}")
        vocab.update(t for t in _TOKEN_RE.findall(blob) if len(t) >= 5)
    return vocab


def _correct_token(token: str) -> str | None:
    from app.nlq.domain_guard import (
        _FALSE_FRIENDS,
        _STRONG_STEMS,
        _WEAK_STEMS,
        _osa_distance,
        _typo_match,
    )

    if len(token) < 6 or token in _FALSE_FRIENDS:
        return None
    vocab = _catalog_vocabulary()
    stems = _STRONG_STEMS + _WEAK_STEMS
    # Palabras del catálogo o que ya empiezan por una raíz conocida («invertir») no se tocan.
    if token in vocab or any(token.startswith(stem) for stem in stems):
        return None
    for stem in stems:
        if not _typo_match(token, stem):
            continue
        options = [w for w in vocab if w.startswith(stem) and abs(len(w) - len(token)) <= 1]
        if not options:
            continue
        best = min(options, key=lambda w: (_osa_distance(token, w), -vocab[w]))
        # Una sola edición respecto de la palabra completa («cambiado» no es «cambiario»).
        if _osa_distance(token, best) <= 1:
            return best
    return None


def correct_query_typos(query: str) -> str:
    """Devuelve la consulta normalizada con los typos corregidos (o igual si no hay)."""
    q = normalize_text(query)
    out = []
    changed = False
    for part in re.split(r"([a-z]+)", q):
        fixed = _correct_token(part) if part.isalpha() else None
        if fixed:
            out.append(fixed)
            changed = True
        else:
            out.append(part)
    return "".join(out) if changed else query
