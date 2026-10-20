"""Catálogo de la plataforma MICRODATOS: encuestas → años → periodos → módulos y documentos.

Se recorre el selector «Consulta por Encuestas» con los mismos formularios AJAX que usa la
página (``CambiaEnc.asp`` → años, ``CambiaAnio.asp`` → periodos, ``cambiaPeriodo.asp`` →
módulos, ``CambiaPeriodoDoc.asp`` → documentación). Nada está escrito a mano: la
configuración solo fija esos puntos de entrada y las reglas de lectura del HTML.

Incremental: cada corrida vuelve a pedir la lista de encuestas y los años de cada una; los
periodos y módulos se piden solo para años nuevos o recientes (``anios_recientes_a_revisar``)
y para combinaciones aún no vistas. Un tope de peticiones por corrida deja el resto para la
siguiente (``pendientes``). Las encuestas de las recetas y los productos agregados van primero.
"""
from __future__ import annotations

import html as _html
import re
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

from app.sources.base import norm, slug

_SELECT_RE = r'<select[^>]*name="{name}"[^>]*>(.*?)</select>'
_OPTION_RE = re.compile(r'<option\s+value="([^"]*)"[^>]*>(.*?)(?=<option|</select>|$)', re.I | re.S)
_TR_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.I | re.S)
_TD_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.I | re.S)


def _text(fragment: str) -> str:
    t = re.sub(r"<[^>]+>", " ", fragment or "")
    return re.sub(r"\s+", " ", _html.unescape(t)).strip()


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# ---------------------------------------------------------------------------
# Lectura del HTML (funciones puras)
# ---------------------------------------------------------------------------


def parse_options(html: str, select_name: Optional[str] = None) -> list[tuple[str, str]]:
    """Opciones (valor, etiqueta) no vacías de un combo (o de todo el fragmento)."""
    scope = html
    if select_name:
        m = re.search(_SELECT_RE.format(name=re.escape(select_name)), html, re.I | re.S)
        if not m:
            return []
        scope = m.group(1) + "</select>"
    out = []
    for value, label in _OPTION_RE.findall(scope):
        value = _html.unescape(value)
        if value.strip():
            out.append((value, _text(label)))
    return out


def parse_surveys(html: str, rules: dict) -> list[dict]:
    """Encuestas del selector: las del primer combo y, para los grupos numéricos (ENAHO
    anterior/actualizada, EPEN), las de su combo secundario."""
    groups = {str(k): v for k, v in (rules.get("combos_grupo") or {}).items()}
    out: list[dict] = []
    for value, label in parse_options(html, rules.get("combo_encuestas", "cmbEncuesta0")):
        if value in groups:
            for sub_value, sub_label in parse_options(html, groups[value]):
                out.append({"clave": f"{value}|{sub_value.strip()}", "valor": sub_value, "grupo": value,
                            "grupo_nombre": label, "nombre": sub_label or sub_value.strip()})
        else:
            out.append({"clave": f"|{value.strip()}", "valor": value, "grupo": "", "grupo_nombre": "",
                        "nombre": label or value.strip()})
    return out


def parse_rows(html: str, rules: dict) -> list[dict]:
    """Filas de la grilla de módulos (o de documentos): columnas según ``columnas_fila`` y
    enlaces de descarga por formato (``{formato}`` queda como marcador en ``ruta``)."""
    cols = rules.get("columnas_fila") or []
    dl_re = re.compile(rules.get("enlace_descarga") or r"$^")
    doc_re = re.compile(rules.get("enlace_documento") or r"$^")
    out: list[dict] = []
    for tr in _TR_RE.findall(html):
        cells = [_text(c) for c in _TD_RE.findall(tr)]
        if len(cells) < len(cols) or not cells[0].isdigit():
            continue
        row = dict(zip(cols, cells))
        formats: list[str] = []
        route = ""
        for m in dl_re.finditer(tr):
            fmt = m.group("formato").upper()
            if fmt not in formats:
                formats.append(fmt)
            full = m.group(0)
            route = full[: m.start("formato") - m.start(0)] + "{formato}" + full[m.end("formato") - m.start(0):]
        doc = doc_re.search(tr)
        entry = {"codigo": row.get("codigo_modulo", ""), "nombre": row.get("modulo", ""),
                 "codigo_encuesta": row.get("codigo_encuesta", "")}
        if formats:
            entry.update(formatos=formats, ruta=route)
        if doc:
            entry["url"] = doc.group(0)
        out.append(entry)
    return out


# ---------------------------------------------------------------------------
# Recorrido incremental
# ---------------------------------------------------------------------------


def _fill(template: dict, **values: Any) -> dict:
    return {k: str(v).format(**values) for k, v in template.items()}


async def crawl(cli, cfg: dict, previous: Optional[dict], *, max_requests: int,
                recent_years: int = 2, priority: Iterable[str] = (),
                doc_surveys: Iterable[str] | str = ()) -> dict:
    """Recorre el selector y devuelve el catálogo nuevo (fusionado con el anterior).

    ``priority``: claves de encuestas que se recorren primero (recetas y productos);
    ``doc_surveys``: encuestas cuya documentación (último año/periodo) se lista («*» = todas)."""
    rules = cfg.get("reglas") or {}
    entries = cfg.get("entradas") or {}
    prev_surveys: dict = dict((previous or {}).get("encuestas") or {})
    start = cli.peticiones
    pending: list[str] = []
    errors: list[str] = []

    def budget_left() -> bool:
        return cli.peticiones - start < max_requests

    html = await cli.get_text(entries["consulta"])
    surveys = parse_surveys(html, rules)
    if not surveys:
        raise ValueError("el selector de encuestas no devolvió opciones (¿cambió la maquetación?)")
    prio = list(priority)
    surveys.sort(key=lambda s: (prio.index(s["clave"]) if s["clave"] in prio else len(prio)))
    docs_for = {s["clave"] for s in surveys} if doc_surveys == "*" else set(doc_surveys)
    out: dict[str, dict] = {}
    for s in surveys:
        key = s["clave"]
        prev = prev_surveys.get(key) or {}
        entry = {**s, "anios": dict(prev.get("anios") or {}), "documentos": prev.get("documentos"),
                 "revisado": prev.get("revisado")}
        out[key] = entry
        if not budget_left():
            pending.append(key)
            continue
        try:
            years_html = await cli.post_form(entries["anios"], _fill(
                rules.get("parametros_anios") or {}, encuesta=s["valor"], grupo=s["grupo"] or s["valor"]))
            years = [v for v, _l in parse_options(years_html)]
            recent = set(sorted(years, reverse=True)[:recent_years])
            complete = True
            for year in sorted(years, key=lambda y: int(y) if y.isdigit() else 0, reverse=True):
                prev_year = (prev.get("anios") or {}).get(year) or {}
                if prev_year.get("periodos") and year not in recent and prev_year.get("completo"):
                    entry["anios"][year] = prev_year
                    continue
                if not budget_left():
                    complete = False
                    break
                per_html = await cli.post_form(entries["periodos"], _fill(
                    rules.get("parametros_periodos") or {}, encuesta=s["valor"], anio=year,
                    grupo=s["grupo"] or s["valor"]))
                periods = parse_options(per_html)
                year_entry = {"periodos": {}, "completo": True}
                for code, label in periods:
                    prev_per = (prev_year.get("periodos") or {}).get(code)
                    if prev_per and prev_per.get("modulos") is not None:
                        year_entry["periodos"][code] = {**prev_per, "nombre": label}
                        continue
                    if not budget_left():
                        year_entry["completo"] = complete = False
                        break
                    mod_html = await cli.post_form(entries["modulos"], _fill(
                        rules.get("parametros_modulos") or {}, encuesta=s["valor"], anio=year, periodo=code))
                    rows = parse_rows(mod_html, rules)
                    ce = next((r["codigo_encuesta"] for r in rows if r.get("codigo_encuesta")), "")
                    year_entry["periodos"][code] = {
                        "nombre": label, "codigo_encuesta": ce,
                        "modulos": [{k: v for k, v in r.items() if k != "codigo_encuesta"} for r in rows],
                    }
                entry["anios"][year] = year_entry
            # Años que el sitio ya no lista se retiran del catálogo.
            entry["anios"] = {y: entry["anios"][y] for y in years if y in entry["anios"]}
            if key in docs_for and entry["anios"] and budget_left():
                await _documents(cli, rules, entries, entry)
            entry["revisado"] = utcnow()
            if not complete:
                pending.append(key)
        except Exception as exc:  # la encuesta queda con lo anterior; se informa
            from app.sources.inei_micro.cliente import AccesoBloqueado

            if isinstance(exc, AccesoBloqueado):
                raise
            errors.append(f"{s['nombre']}: {type(exc).__name__}: {exc}"[:240])
            pending.append(key)
    return {
        "generado": utcnow(),
        "portal": entries.get("portal", ""),
        "completo": not pending,
        "pendientes": pending,
        "errores": errors,
        "peticiones": cli.peticiones - start,
        "encuestas": out,
    }


async def _documents(cli, rules: dict, entries: dict, entry: dict) -> None:
    """Documentación metodológica del último año (periodo anual si lo hay)."""
    year = max(entry["anios"], key=lambda y: int(y) if y.isdigit() else 0)
    periods = entry["anios"][year].get("periodos") or {}
    if not periods:
        return
    code = next((c for c, p in periods.items() if norm(p.get("nombre", "")).startswith("anual")), next(iter(periods)))
    prev = entry.get("documentos") or {}
    if prev.get("anio") == year and prev.get("periodo") == code and prev.get("lista") is not None:
        return
    html = await cli.post_form(entries["documentos"], _fill(
        rules.get("parametros_modulos") or {}, encuesta=entry["valor"], anio=year, periodo=code))
    docs = [{"codigo": r["codigo"], "nombre": r["nombre"], "url": r.get("url", "")}
            for r in parse_rows(html, rules)]
    entry["documentos"] = {"anio": year, "periodo": code, "lista": docs}


# ---------------------------------------------------------------------------
# Consultas sobre el catálogo
# ---------------------------------------------------------------------------


def survey_years(entry: dict) -> list[int]:
    return sorted(int(y) for y in (entry.get("anios") or {}) if str(y).isdigit())


def find_periods(catalog: dict, survey_key: str, period_regex: str) -> list[dict]:
    """(año, periodo) de una encuesta cuyo nombre de periodo casa con ``period_regex``."""
    entry = (catalog.get("encuestas") or {}).get(survey_key) or {}
    rx = re.compile(period_regex, re.I)
    out = []
    for year, ydata in (entry.get("anios") or {}).items():
        for code, p in (ydata.get("periodos") or {}).items():
            if rx.search(norm(p.get("nombre", ""))) or rx.search(p.get("nombre", "")):
                out.append({"anio": int(year), "periodo": code, "nombre": p.get("nombre", ""),
                            "codigo_encuesta": p.get("codigo_encuesta", ""),
                            "modulos": p.get("modulos") or []})
    return sorted(out, key=lambda r: (r["anio"], r["periodo"]))


def module_url(cfg: dict, module: dict, formats: list[str]) -> tuple[str, str] | None:
    """(formato, URL absoluta) del primer formato preferido que ofrece el módulo."""
    available = [f.upper() for f in module.get("formatos") or []]
    for fmt in formats:
        if fmt.upper() in available and module.get("ruta"):
            return fmt.upper(), cfg.get("sitio", "").rstrip("/") + module["ruta"].format(formato=fmt.upper())
    return None


def topics_for(entry: dict, mapping: dict) -> list[str]:
    blob = norm(" ".join([entry.get("nombre", ""), entry.get("grupo_nombre", "")] + [
        m.get("nombre", "") for y in (entry.get("anios") or {}).values()
        for p in (y.get("periodos") or {}).values() for m in (p.get("modulos") or [])][:400]))
    out: list[str] = []
    for word, topic in mapping.items():
        if word.startswith("_"):
            continue
        if norm(word) in blob and topic not in out:
            out.append(topic)
    return out


def survey_documents(catalog: dict, cfg: dict) -> list[dict]:
    """Una ficha por encuesta para el índice (``doc_type="series_ext"``, ``ref_id``
    ``INEI_ENCUESTA:<slug>``): nombre, años, periodos, módulos y temas, citando el portal."""
    portal = catalog.get("portal") or (cfg.get("entradas") or {}).get("portal", "")
    mapping = cfg.get("temas_por_palabra") or {}
    out = []
    for key in sorted((catalog.get("encuestas") or {})):
        e = catalog["encuestas"][key]
        years = survey_years(e)
        if not years:
            continue
        last = str(years[-1])
        periods: list[str] = []
        modules: list[str] = []
        for y in (e.get("anios") or {}).values():
            for p in (y.get("periodos") or {}).values():
                if p.get("nombre") and p["nombre"] not in periods:
                    periods.append(p["nombre"])
        for p in ((e.get("anios") or {}).get(last, {}).get("periodos") or {}).values():
            for m in p.get("modulos") or []:
                if m.get("nombre") and m["nombre"] not in modules:
                    modules.append(m["nombre"])
        topics = topics_for(e, mapping)
        name = e.get("nombre", "")
        group = f" ({e['grupo_nombre']})" if e.get("grupo_nombre") else ""
        content = (
            f"Encuesta del INEI en la plataforma MICRODATOS: {name}{group}. "
            f"Años disponibles: {years[0]}–{years[-1]} ({len(years)} años). "
            f"Periodos: {', '.join(periods[:14])}{'…' if len(periods) > 14 else ''}. "
            + (f"Módulos ({last}): {'; '.join(modules[:30])}{'…' if len(modules) > 30 else ''}. " if modules else "")
            + (f"Temas: {', '.join(topics)}. " if topics else "")
            + f"Fuente: INEI – MICRODATOS ({portal}); el INEI autoriza su uso citando la fuente."
        )
        out.append({"doc_type": "series_ext", "ref_id": f"INEI_ENCUESTA:{slug(e.get('grupo_nombre', '') + ' ' + name)}"[:120],
                    "title": f"Encuesta INEI: {name}"[:200], "category": "INEI microdatos",
                    "content": content[:1800]})
    return out
