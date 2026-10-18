"""Series departamentales del mismo producto (ej. Zinc - Cajamarca, Zinc - Cusco).

Las familias regionales salen del catálogo (columna Geografía = RE, nombres
«Producto - Departamento»): ya no hay temas ni minerales escritos a mano.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.catalog.metadata_catalog import get_catalog
from app.nlq.geography import _family_label, _family_product, _norm, detect_departments


@dataclass
class RegionalGroupPlan:
    codes: list[str]
    labels: list[str]
    product: str
    theme_label: str
    analysis_type: str
    interpretation: str


def find_regional_group(query: str, *, max_regions: int = 5) -> RegionalGroupPlan | None:
    """
    Si la consulta nombra un producto con desagregación departamental (sin nombrar
    departamento), agrupa sus series regionales para comparar entre regiones.
    """
    from app.catalog import series_ranker as sr

    if detect_departments(query):
        return None
    q = _norm(query)
    products = sr.regional_products()
    if not any(sr.stem(w) in products for w in q.split()):
        return None
    found = sr.regional_family_for(query)
    if not found:
        return None
    key, _members, ref = found
    product = _family_product(key)
    if not product or _norm(product) not in q:
        return None
    codes = sr.regional_codes_for(query, max_regions=max_regions)
    if len(codes) < 2:
        return None
    cat = get_catalog()
    labels = [cat.get(c).name_short if cat.get(c) else c for c in codes]
    theme_label = _family_label(ref.code)
    return RegionalGroupPlan(
        codes=codes,
        labels=labels,
        product=_norm(product),
        theme_label=theme_label,
        analysis_type="overview" if len(codes) >= 3 else "comparison",
        interpretation=(
            f"Comparación de {theme_label.lower()} ({product}) entre "
            f"{len(codes)} regiones del Perú (series BCRP por departamento)."
        ),
    )
