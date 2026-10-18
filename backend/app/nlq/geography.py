
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import get_close_matches
from functools import lru_cache
from typing import Optional

from app.catalog.metadata_catalog import SeriesMeta, get_catalog


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    return re.sub(r"\s+", " ", text.strip())


def normalize_query_tokens(query: str) -> str:
    """Texto normalizado para detectar departamentos y productos."""
    return _norm(query)


_AFTER_LOCATION = re.compile(
    r"\b(?:en|del|de|para)\s+([a-z][a-z\s-]{2,35})",
    re.IGNORECASE,
)


def _all_department_aliases() -> list[tuple[str, str]]:
    """(alias, canónico): las grafías con que el catálogo escribe cada departamento."""
    out: list[tuple[str, str]] = []
    for canon, info in _departments().items():
        for alias in info["aliases"]:
            out.append((alias, canon))
    return out


_ARTICLES = frozenset({"la", "el", "los", "las", "de", "del", "y", "en"})


def _catalog_words_only(frag: str) -> bool:
    """True si todas las palabras del fragmento (sin artículos) son palabras del
    catálogo que no nombran un departamento: un typo de departamento no suele ser una
    palabra correcta del vocabulario económico («banca», «consumo»)."""
    try:
        from app.catalog.series_ranker import get_index, stem
    except Exception:
        return False
    words = [w for w in frag.split() if w not in _ARTICLES]
    if not words:
        return False
    alias_words = {w for alias, _ in _all_department_aliases() for w in alias.split()}
    postings = get_index().postings
    return all(w not in alias_words and stem(w) in postings for w in words)


def _fuzzy_canonical(fragment: str) -> Optional[str]:
    """Resuelve un fragmento mal escrito al departamento más probable."""
    frag = _norm(fragment)
    if not frag or len(frag) < 3:
        return None
    # Coincidencia por prefijo (p. ej. «moqueg» → Moquegua)
    for alias, canon in _all_department_aliases():
        if len(frag) >= 4 and (alias.startswith(frag) or frag.startswith(alias)):
            return canon
    if _catalog_words_only(frag):
        # «de la banca» no es un typo de «Abancay»: son palabras que el catálogo usa.
        return None
    alias_list = sorted({a for a, _ in _all_department_aliases()})
    matches = get_close_matches(frag, alias_list, n=1, cutoff=0.78)
    if matches:
        for alias, canon in _all_department_aliases():
            if alias == matches[0]:
                return canon
    # Palabras compuestas: «la libertad», «san martin»
    words = frag.split()
    if len(words) >= 2:
        joined = " ".join(words[:3])
        matches = get_close_matches(joined, alias_list, n=1, cutoff=0.82)
        if matches:
            for alias, canon in _all_department_aliases():
                if alias == matches[0]:
                    return canon
    return None


@lru_cache(maxsize=1)
def _departments() -> dict[str, dict]:
    """Departamentos del Perú derivados del catálogo (no de una lista en el código).

    Un departamento es un tramo «… - <Lugar>» del nombre de series con Geografía = RE que
    (a) aparece en al menos ``_MIN_DEPT_GROUPS`` grupos regionales distintos (las
    familias departamentales se publican en decenas de cuadros) y (b) nombra además algún
    grupo regional («Exportaciones por grupo de productos de Arequipa»). Los rubros que
    también se repiten («Productos tradicionales», «Textiles») no cumplen (b). La grafía
    mostrada es la del catálogo (la acentuada si existe).
    """
    from collections import Counter, defaultdict

    from app.catalog.series_ranker import _split_raw_name

    groups_of: dict[str, set[str]] = defaultdict(set)
    spellings: dict[str, Counter] = defaultdict(Counter)
    regional_groups: set[str] = set()
    for meta in get_catalog().iter_series():
        if not meta.is_regional:
            continue
        group = _norm(meta.group or "")
        regional_groups.add(group)
        for piece in _split_raw_name(meta).split(" - "):
            label = re.sub(r"\s+", " ", piece.split("(")[0]).strip()
            key = _norm(label)
            if key and not key.isdigit():
                groups_of[key].add(group)
                spellings[key][label] += 1
    titles = " | ".join(sorted(regional_groups))
    out: dict[str, dict] = {}
    for key, groups in groups_of.items():
        if len(groups) < _MIN_DEPT_GROUPS:
            continue
        if not re.search(r"\b(?:de|del|en)\s+" + re.escape(key) + r"\b", titles):
            continue
        variants = spellings[key]
        accented = [v for v in variants if v != _ascii(v)]
        display = max(accented or variants, key=lambda v: variants[v])
        out[key] = {"display": display, "aliases": [key]}
    return out


_MIN_DEPT_GROUPS = 10


def _ascii(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


def canonical_department(name: str) -> Optional[str]:
    """Departamento canónico para un nombre (exacto o con typo); None si no es uno."""
    key = _norm(name or "")
    if not key:
        return None
    if key in _departments():
        return key
    return _fuzzy_canonical(key)


# Los temas con y sin desagregación departamental ya no son listas escritas a mano:
# salen del catálogo. Una serie es regional si su «Geografía» es RE; las series del
# mismo indicador en distintos departamentos forman una «familia regional»
# (``app.catalog.series_ranker``). Si lo pedido no tiene familia regional pero sí serie
# nacional, el BCRP no lo publica por departamento («inflación en Arequipa»).


@lru_cache(maxsize=1)
def department_alias_patterns() -> list[tuple[str, re.Pattern]]:
    """(departamento canónico, patrón de sus alias) para reconocerlos en los nombres y
    grupos del catálogo (texto ya normalizado sin tildes)."""
    out: list[tuple[str, re.Pattern]] = []
    for canon, info in _departments().items():
        aliases = sorted({_norm(a) for a in [*info["aliases"], canon]}, key=len, reverse=True)
        out.append((canon, re.compile(r"\b(" + "|".join(re.escape(a) for a in aliases) + r")\b")))
    return out


def department_alias_words(depts: list[str] | tuple[str, ...]) -> frozenset[str]:
    """Palabras de los alias de los departamentos dados («la libertad» → la, libertad)."""
    words: set[str] = set()
    for canon in depts:
        for alias in [*_dept_aliases(canon), canon]:
            words.update(_norm(alias).split())
    return frozenset(words)


@dataclass
class GeoOption:
    code: str
    label: str
    description: str
    analysis_type: str = "evolution"


@dataclass
class GeoAnalysis:
    departments: list[str] = field(default_factory=list)  # nombres display
    status: str = "none"  # none | specific | clarify | unsupported
    primary_series: list[str] = field(default_factory=list)
    analysis_type: str = "evolution"
    options: list[GeoOption] = field(default_factory=list)
    theme_label: str = ""
    note: str = ""
    national_codes: list[str] = field(default_factory=list)
    interpretation: str = ""


@lru_cache(maxsize=1)
def _alias_index() -> list[tuple[str, str, re.Pattern]]:
    """Lista de (canonical, alias, patrón word-boundary) ordenada por longitud desc."""
    items: list[tuple[str, str, re.Pattern]] = []
    for canon, info in _departments().items():
        for alias in info["aliases"]:
            pat = re.compile(r"\b" + re.escape(alias) + r"\b")
            items.append((canon, alias, pat))
    items.sort(key=lambda x: len(x[1]), reverse=True)
    return items


def detect_departments(query: str) -> list[str]:
    """Departamentos detectados (canónicos), con coincidencia por palabra completa o fuzzy."""
    q = normalize_query_tokens(query)
    found: list[str] = []
    for canon, _alias, pat in _alias_index():
        if canon in found:
            continue
        if pat.search(q):
            found.append(canon)

    # «cobre en moquegua» / typo «en moqueg» — fragmento tras en/de/del
    for m in _AFTER_LOCATION.finditer(q):
        fragment = m.group(1).strip()
        # Cortar en conectores («y arequipa», «vs cusco»)
        fragment = re.split(r"\b(?:y|vs|versus|contra|con)\b", fragment, maxsplit=1)[0].strip()
        canon = _fuzzy_canonical(fragment)
        if canon and canon not in found:
            found.append(canon)
            continue
        # «produccion de cobre en arekipa»: el fragmento tras el primer «de» arrastra
        # «cobre en arekipa»; se prueba también cada tramo tras otra preposición. Solo
        # tramos de ≥ 6 letras (evita «junio» → Junín).
        for part in re.split(r"\b(?:en|de|del|para)\b", fragment)[1:]:
            part = part.strip()
            if len(part) < 6:
                continue
            canon = _fuzzy_canonical(part)
            if canon and canon not in found:
                found.append(canon)

    return found


def is_lima_macro_reference(depts: list[str], theme: Optional[object]) -> bool:
    """True si «Lima» es solo la geografía de un indicador macro, no un departamento.

    Lima Metropolitana es el ámbito propio del IPC, la inflación y el empleo/desempleo
    que publica el BCRP: «Variación mensual del IPC de Lima» o «desempleo en Lima
    Metropolitana» no piden producción departamental. Antes se enrutaban a la ruta
    geográfica y acababan en «Oro - Lima» (RD12990DM). Solo cuenta como consulta
    departamental si hay un tema con desagregación por departamento (crédito,
    depósitos, minería…).
    """
    return bool(depts) and set(depts) == {"lima"} and theme is None


def _display(canon: str) -> str:
    return _departments().get(canon, {}).get("display", canon.title())


def _dept_aliases(canon: str) -> list[str]:
    return _departments().get(canon, {}).get("aliases", [canon])


@dataclass
class RegionalTheme:
    """Familia regional del catálogo que responde a la consulta (mismo indicador en
    varios departamentos, columna Geografía = RE)."""

    key: tuple[str, str, str]
    label: str
    members: dict[str, str]  # departamento canónico → código ("" = total/agregado)
    product: str  # «cobre» si las series son «Cobre - <Depto>»; "" si no hay sub-ítem
    ref_code: str


def _family_label(code: str) -> str:
    meta = get_catalog().get(code)
    if not meta:
        return code
    label = re.split(r"\s*\(", meta.group or meta.name_short, maxsplit=1)[0].strip()
    return label or meta.name_short


def _family_product(key: tuple[str, str, str]) -> str:
    name = key[1]
    if " - " not in name:
        return ""
    return name.split(" - ", 1)[0].split("(")[0].strip()


def _ranked_regional(query: str, depts: list[str], limit: int = 60):
    from app.catalog import series_ranker as sr

    idx = sr.get_index()
    intent = sr.parse_query(query)
    if not intent.groups:
        return intent, []
    intent.departments = list(depts) or intent.departments
    pool: list[str] = []
    for d in depts:
        pool.extend(sr.department_series(d))
    if not pool:
        pool = list(idx.family_of)
    return intent, sr.rank(query, limit=limit, intent=intent, restrict=pool)


def _detect_theme(query: str, depts: Optional[list[str]] = None) -> Optional[RegionalTheme]:
    """Familia regional que mejor cubre los conceptos de la consulta (o None)."""
    from app.catalog import series_ranker as sr

    q = normalize_query_tokens(query)
    depts = depts if depts is not None else detect_departments(query)
    _intent, ranked = _ranked_regional(q, depts)
    if not ranked or ranked[0].coverage < sr.CONFIDENT_COVERAGE:
        return None
    idx = sr.get_index()
    top = ranked[0]
    key = idx.family_of.get(top.code)
    if key is None:
        return None
    return RegionalTheme(
        key=key,
        label=_family_label(top.code),
        members=dict(idx.families.get(key, {})),
        product=_family_product(key),
        ref_code=top.code,
    )


def _sibling_products(query: str, theme: RegionalTheme, dept: str) -> list[str]:
    """Otras familias del MISMO grupo que empatan con la elegida y solo difieren en el
    producto («Cobre - Cusco», «Oro - Cusco»…): la consulta no dijo cuál. Devuelve los
    códigos (uno por producto) para el departamento, o [] si no hay ambigüedad."""
    from app.catalog import series_ranker as sr

    if not theme.product:
        return []
    q = normalize_query_tokens(query)
    if _norm(theme.product) in q:
        return []
    idx = sr.get_index()
    _intent, ranked = _ranked_regional(q, [dept])
    if not ranked:
        return []
    best = ranked[0].score
    out: list[str] = []
    seen: set[str] = set()
    for r in ranked:
        if best - r.score > 0.05:
            break
        key = idx.family_of.get(r.code)
        if not key or key[0] != theme.key[0]:
            continue
        product = _family_product(key)
        if product and product not in seen and dept in idx.families.get(key, {}):
            seen.add(product)
            out.append(idx.families[key][dept])
    return out if len(out) >= 2 else []


def _series_quality(meta: SeriesMeta) -> tuple:
    """Clave de orden: mensual, nivel (no var%), vigente, agregado («total»), nombre corto."""
    from app.catalog.metadata_catalog import _end_year

    freq_rank = {"mensual": 0, "trimestral": 1, "anual": 2}.get(meta.frequency, 3)
    is_var = 1 if meta.value_kind.endswith("_pct") else 0
    is_total = 0 if "total" in _norm(meta.name_short) else 1
    return (freq_rank, is_var, -_end_year(meta.date_end), is_total, len(meta.name_short))


def _available_series_for_dept(canon: str, cat, limit: int = 8) -> list[GeoOption]:
    """Un indicador representativo por tema regional publicado para el departamento."""
    from app.catalog import series_ranker as sr

    idx = sr.get_index()
    by_group: dict[str, list[SeriesMeta]] = {}
    for code in sr.department_series(canon):
        meta = cat.get(code)
        key = idx.family_of.get(code)
        if meta and key:
            by_group.setdefault(key[0], []).append(meta)
    options: list[GeoOption] = []
    for metas in by_group.values():
        best = sorted(metas, key=_series_quality)[0]
        options.append(
            GeoOption(
                code=best.code,
                label=f"{_family_label(best.code)} — {_display(canon)}",
                description=f"{best.name_short} · {best.unit} · {best.frequency}",
            )
        )
        if len(options) >= limit:
            break
    return options


def _best_member(theme: RegionalTheme, dept: str) -> Optional[str]:
    """Código del departamento en la familia (o en su variante mensual si existe)."""
    from app.catalog import series_ranker as sr

    idx = sr.get_index()
    monthly = idx.families.get((theme.key[0], theme.key[1], "mensual"), {})
    return monthly.get(dept) or theme.members.get(dept)


def detect_regional_family(query: str, depts: Optional[list[str]] = None) -> Optional[RegionalTheme]:
    """Familia regional del catálogo que mejor cubre la consulta (o None)."""
    return _detect_theme(normalize_query_tokens(query), depts)


def analyze_geography(query: str, depts: Optional[list[str]] = None) -> GeoAnalysis:
    """
    Analiza la intención geográfica de la consulta (con datos del catálogo):
    - "unsupported": lo pedido existe solo a nivel nacional (no hay familia regional).
    - "specific": hay una(s) serie(s) departamental(es) concreta(s) para ejecutar.
    - "clarify": se mencionó un departamento pero el tema es genérico → ofrecer opciones.
    - "none": no hay intención geográfica.
    """
    from app.catalog import series_ranker as sr

    depts = list(depts) if depts else detect_departments(query)
    if not depts:
        return GeoAnalysis(status="none")

    dept_displays = [_display(d) for d in depts]
    cat = get_catalog()
    q = normalize_query_tokens(query)
    theme = _detect_theme(q, depts)
    if is_lima_macro_reference(depts, theme):
        return GeoAnalysis(status="none", departments=dept_displays)

    if theme is None:
        # «crédito y depósitos en Arequipa»: cada tramo puede tener su familia regional.
        parts = [p.strip() for p in sr._SPLIT_RE.split(q) if p and p.strip()]
        if len(parts) >= 2:
            picks: list[str] = []
            for part in parts:
                part_theme = _detect_theme(part, depts)
                code = _best_member(part_theme, depts[0]) if part_theme else None
                if not code:
                    picks = []
                    break
                if code not in picks:
                    picks.append(code)
            if len(picks) >= 2:
                return GeoAnalysis(
                    departments=dept_displays[:1],
                    status="specific",
                    primary_series=picks[:6],
                    analysis_type="comparison" if len(picks) == 2 else "overview",
                    theme_label="indicadores regionales",
                    interpretation=(
                        f"Indicadores del BCRP por departamento para {dept_displays[0]}: "
                        + ", ".join(cat.get(c).name_short for c in picks[:4] if cat.get(c))
                        + "."
                    ),
                )
        intent = sr.parse_query(q)
        national = sr.reference_series(q) if intent.groups else None
        if national is not None and not sr.get_index().features[national.code].regional:
            concept = " ".join(g.text for g in intent.groups) or "ese indicador"
            options = _available_series_for_dept(depts[0], cat, limit=6)
            note = (
                f"El BCRP publica «{cat.get(national.code).name_short}» solo a nivel "
                f"nacional (o de Lima Metropolitana); no hay una serie de «{concept}» por "
                f"departamento. Por eso no puedo mostrarla para {dept_displays[0]}."
            )
            return GeoAnalysis(
                departments=dept_displays,
                status="unsupported",
                theme_label=concept,
                note=note,
                national_codes=[national.code],
                options=options,
                interpretation=(
                    f"Preguntaste por «{concept}» en {dept_displays[0]}, pero el BCRP no "
                    "publica ese indicador a nivel departamental."
                ),
            )
        if depts[0] != "lima":
            options = _available_series_for_dept(depts[0], cat, limit=8)
            if options:
                return GeoAnalysis(
                    departments=dept_displays[:1],
                    status="clarify",
                    theme_label="indicadores regionales",
                    options=options,
                    interpretation=(
                        f"Mencionaste {dept_displays[0]}. El BCRP ofrece varios indicadores "
                        "por departamento; elige cuál quieres analizar."
                    ),
                )
        return GeoAnalysis(status="none", departments=dept_displays)

    product_txt = f" ({theme.product})" if theme.product else ""
    # Comparación entre dos departamentos del mismo indicador.
    if len(depts) >= 2:
        picks = [c for c in (_best_member(theme, d) for d in depts[:2]) if c]
        if len(picks) >= 2:
            return GeoAnalysis(
                departments=dept_displays[:2],
                status="specific",
                primary_series=picks[:2],
                analysis_type="comparison",
                theme_label=theme.label,
                interpretation=(
                    f"Comparación de {theme.label.lower()}{product_txt} entre "
                    f"{dept_displays[0]} y {dept_displays[1]} (datos del BCRP por departamento)."
                ),
            )

    siblings = _sibling_products(q, theme, depts[0])
    if siblings:
        options = []
        for code in siblings:
            meta = cat.get(code)
            if meta:
                options.append(GeoOption(
                    code=code, label=meta.name_short,
                    description=f"{meta.unit} · {meta.frequency}",
                ))
        return GeoAnalysis(
            departments=dept_displays[:1],
            status="clarify",
            theme_label=theme.label,
            options=options,
            interpretation=(
                f"{theme.label} en {dept_displays[0]}: ¿qué producto quieres analizar?"
            ),
        )

    code = _best_member(theme, depts[0])
    if code:
        meta = cat.get(code)
        return GeoAnalysis(
            departments=dept_displays[:1],
            status="specific",
            primary_series=[code],
            analysis_type="evolution",
            theme_label=theme.label,
            interpretation=(
                f"{meta.name_short if meta else theme.label} en {dept_displays[0]} "
                "(serie del BCRP por departamento)."
            ),
        )
    return GeoAnalysis(status="none", departments=dept_displays)


def geographic_candidates(query: str, limit: int = 12) -> list[dict]:
    """Series departamentales candidatas (para enriquecer el prompt del LLM)."""
    depts = detect_departments(query)
    if not depts:
        return []
    cat = get_catalog()
    theme = _detect_theme(query, depts)
    if is_lima_macro_reference(depts, theme):
        return []
    codes: list[str] = []
    for d in depts[:2]:
        if theme is not None:
            code = _best_member(theme, d)
            if code:
                codes.append(code)
        codes.extend(o.code for o in _available_series_for_dept(d, cat, limit=limit))
    out: list[dict] = []
    for code in dict.fromkeys(codes):
        meta = cat.get(code)
        if meta:
            out.append(meta.to_api_dict())
        if len(out) >= limit:
            break
    return out
