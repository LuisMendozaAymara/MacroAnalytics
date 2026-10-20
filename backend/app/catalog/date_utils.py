
from __future__ import annotations

import re
from datetime import date
from typing import Optional

# Mismas variantes que app/bcrp/bcrp_client.py: septiembre puede venir como
# "Sep", "Set" (setiembre), "Sept" o "Seti".
_MONTH_MAP = {
    "ene": "01", "feb": "02", "mar": "03", "abr": "04",
    "may": "05", "jun": "06", "jul": "07", "ago": "08",
    "sep": "09", "set": "09", "sept": "09", "seti": "09",
    "oct": "10", "nov": "11", "dic": "12",
}


def parse_catalog_date(raw: Optional[str]) -> Optional[str]:
    """Convierte fechas del CSV BCRP (p. ej. 'Ene-1949', 'T1-2001') a YYYY-MM."""
    if not raw or not str(raw).strip():
        return None

    text = str(raw).strip()

    if re.fullmatch(r"\d{4}-\d{2}", text):
        return text

    match = re.match(r"^T([1-4])[-.](\d{4})$", text, re.IGNORECASE)
    if match:
        quarter = int(match.group(1))
        year = int(match.group(2))
        month = {1: 3, 2: 6, 3: 9, 4: 12}[quarter]
        return f"{year}-{month:02d}"

    match = re.match(r"^([A-Za-z]{3,4})[-.](\d{4})$", text, re.IGNORECASE)
    if match:
        month = _MONTH_MAP.get(match.group(1).lower())
        if month:
            return f"{match.group(2)}-{month}"

    if re.fullmatch(r"\d{4}", text):
        return f"{text}-01"

    return None


def _max_month(codes: list[str], today: str) -> str:
    """Último mes pedible: hoy, o el fin de las proyecciones (FMI) si alguna serie las tiene."""
    if not any(":" in (c or "") for c in codes):
        return today
    try:
        from app.sources import max_month

        return max(today, max_month(codes))
    except Exception:
        return today


def _publisher(codes: list[str]) -> str:
    if not any(":" in (c or "") for c in codes):
        return "el BCRP"
    try:
        from app.sources import publisher_phrase

        return publisher_phrase(codes)
    except Exception:
        return "la fuente"


def current_month() -> str:
    today = date.today()
    return f"{today.year}-{today.month:02d}"


def _years_before(yyyy_mm: str, years: int) -> str:
    year = int(yyyy_mm[:4]) - years
    month = yyyy_mm[5:7]
    return f"{year}-{month}"


def clamp_date_range(
    codes: list[str],
    date_from: str,
    date_to: str,
) -> tuple[str, str]:
    from app.catalog.metadata_catalog import get_catalog

    eff_from = date_from
    eff_to = date_to
    today = current_month()

    cat = get_catalog()
    catalog_starts: list[str] = []

    for code in codes:
        meta = cat.get(code)
        if not meta:
            continue
        start = parse_catalog_date(meta.date_start)
        if start:
            catalog_starts.append(start)

    if catalog_starts:
        cat_min = max(catalog_starts)
        if eff_from < cat_min:
            eff_from = cat_min

    # No se recorta a la fecha final del catálogo: esos metadatos pueden estar
    # desactualizados frente a la API del BCRP, que es la fuente real. Solo se
    # evita solicitar meses futuros aún no publicados (salvo proyecciones del FMI).
    limit = _max_month(codes, today)
    if eff_to > limit:
        eff_to = limit

    if eff_from > eff_to:
        eff_from = _years_before(eff_to, 5)
        if catalog_starts and eff_from < max(catalog_starts):
            eff_from = max(catalog_starts)
        if eff_from > eff_to:
            eff_from = eff_to

    return eff_from, eff_to


def clamp_date_range_with_note(
    codes: list[str],
    date_from: str,
    date_to: str,
    *,
    requested_from: str | None = None,
    requested_to: str | None = None,
) -> tuple[str, str, str | None]:
    """
    Ajusta el rango y devuelve una nota si difiere de lo pedido o hay limitaciones.
    """
    req_from = requested_from or date_from
    req_to = requested_to or date_to
    eff_from, eff_to = clamp_date_range(codes, date_from, date_to)
    today = current_month()
    notes: list[str] = []

    if (req_from, req_to) != (eff_from, eff_to):
        notes.append(
            f"Ajustamos el periodo a {eff_from[:7]}–{eff_to[:7]} según disponibilidad "
            f"de las series (pediste {req_from[:7]}–{req_to[:7]})."
        )

    if eff_to > today:
        notes.append(
            f"Desde {today[:4]} los valores son proyecciones o estimaciones de la fuente "
            f"(hasta {eff_to[:7]})."
        )
    elif eff_to >= today and not any(":" in (c or "") for c in codes):
        # (Series de otras fuentes: anuales o con rezago; su último dato ya se ve en el
        # gráfico y «llegan hasta el mes actual» sería engañoso.)
        notes.append(
            f"Los datos más recientes publicados por {_publisher(codes)} llegan hasta {eff_to[:7]}."
        )

    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    catalog_ends: list[str] = []
    for code in codes:
        meta = cat.get(code)
        if meta and meta.date_end:
            end = parse_catalog_date(meta.date_end)
            if end:
                catalog_ends.append(end)

    if catalog_ends:
        meta_max = min(catalog_ends)
        if req_to > meta_max and eff_to <= meta_max:
            notes.append(
                f"El catálogo indica datos hasta {meta_max[:7]} para alguna serie; "
                "mostramos el rango compatible."
            )

    note = " ".join(notes) if notes else None
    return eff_from, eff_to, note
