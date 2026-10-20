"""Validador y congelamiento de los conjuntos «nivel de detalle» (``data/detalle_v1.jsonl``,
``data/detalle_v2.jsonl``, ``data/detalle_v3.jsonl``, ``data/detalle_v4.jsonl`` — ya de desarrollo — y
``data/detalle_v5.jsonl``, de prueba held-out).

Uso (desde la raíz del repositorio):
    env\\Scripts\\python.exe evaluation/validar_detalle.py             # solo valida (detalle_v1)
    env\\Scripts\\python.exe evaluation/validar_detalle.py --conjunto detalle_v2
    env\\Scripts\\python.exe evaluation/validar_detalle.py --conjunto detalle_v3
    env\\Scripts\\python.exe evaluation/validar_detalle.py --conjunto detalle_v4
    env\\Scripts\\python.exe evaluation/validar_detalle.py --conjunto detalle_v5 --congelar

Comprobaciones (independientes del backend: se lee el CSV del catálogo directamente):
1. Esquema de cada ítem (campos, nivel N1–N6, tipos de análisis válidos, periodo AAAA-MM).
2. Cada código etiquetado existe en ``backend/data/BCRPData-metadata.csv`` (latin-1, ';').
3. ``principal_aceptable`` ⊆ ``relevantes`` (aplanado en N6, donde relevantes es lista de grupos).
4. Cobertura temporal según el catálogo («Fecha de inicio» / «Fecha de fin»):
   - con periodo esperado: al menos una serie principal (en N6, una por grupo) cubre
     [desde, hasta]. Si el periodo es relativo a la fecha de etiquetado y su final cae después del
     fin registrado en el catálogo (instantánea del CSV), se informa como ADVERTENCIA, no error;
   - sin periodo: al menos una serie principal sigue vigente (fin >= 2025-06), si no, advertencia.
5. Casi duplicados frente a las preguntas del golden set v1 (``data/golden_set.jsonl``) con los
   umbrales de config.yaml (difflib >= 0,80 o Jaccard de palabras >= 0,70) → error. Para un
   conjunto distinto de detalle_v1 (p. ej. el held-out detalle_v2) también frente a detalle_v1.
   detalle_v3 se compara además con detalle_v2 y con un umbral más estricto (``UMBRAL_ESTRICTO``:
   difflib o Jaccard >= 0,70 → error) frente a todas las referencias. El golden set v2 no se abre
   (sus ítems dev son el golden set v1 completo; los de prueba no se tocan). detalle_v4 se compara
   con detalle_v1, detalle_v2 y detalle_v3 con el mismo umbral estricto.
6. Subgrupo ``periodo_depende_de_conocimiento`` (solo si el campo existe): debe ser ``true`` y
   llevar ``fuente_periodo`` (texto con la fuente o, si ``periodo_esperado`` es null, el motivo).
7. Marca ``pregunta_simple`` (opcional, detalle_v4): si existe debe ser ``true`` y el ítem ser N2–N5.
8. Marca ``orden_explicito`` (opcional, detalle_v5): solo en N6, debe ser ``true``; la pregunta nombra los
   indicadores en un orden explícito, ``relevantes`` son los grupos en ese orden, sin códigos compartidos entre
   grupos, y ``principal_aceptable`` ⊆ primer grupo (la primera serie del plan debe ser el primer indicador).

``--congelar`` (solo si no hay errores) escribe ``data/detalle_v1.manifest.json`` con el sha256 del
archivo (canónico: fin de línea LF, ver ``data/.gitattributes``). ``run_detalle.py`` se niega a correr si el sha256 actual no coincide con el manifiesto.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402

CONJUNTO_DEFECTO = "detalle_v1"
ESTADOS = {
    "detalle_v1": "borrador para revisión del asesor",
    "detalle_v2": "conjunto de prueba (held-out), borrador para revisión del asesor",
    "detalle_v3": "conjunto de prueba (held-out) v3, borrador para revisión del asesor",
    "detalle_v4": "conjunto de prueba (held-out) v4, borrador para revisión del asesor",
    "detalle_v5": "conjunto de prueba (held-out) v5, borrador para revisión del asesor",
    "multifuente_v1": "conjunto de prueba (held-out) multifuente v1, borrador para revisión del asesor",
}
# Conjuntos «nivel de detalle» previos contra los que se buscan casi duplicados (además del golden v1).
PREVIOS = {"detalle_v2": ["detalle_v1"], "detalle_v3": ["detalle_v1", "detalle_v2"],
           "detalle_v4": ["detalle_v1", "detalle_v2", "detalle_v3"],
           "detalle_v5": ["detalle_v1", "detalle_v2", "detalle_v3", "detalle_v4"],
           "multifuente_v1": ["detalle_v1", "detalle_v2", "detalle_v3", "detalle_v4", "detalle_v5"]}
# Umbral único (difflib y Jaccard) más estricto que config.yaml para conjuntos nuevos.
UMBRAL_ESTRICTO = {"detalle_v3": 0.70, "detalle_v4": 0.70, "detalle_v5": 0.70, "multifuente_v1": 0.70}
CAMPO_CONOCIMIENTO = "periodo_depende_de_conocimiento"
# Marca opcional (detalle_v4): pregunta simple de un solo indicador claro (subgrupo de sobre-aclaración).
CAMPO_SIMPLE = "pregunta_simple"
# Marca opcional (detalle_v5): N6 con indicadores nombrados en orden explícito (grupos ordenados).
CAMPO_ORDEN = "orden_explicito"
# Conjuntos multifuente (multifuente_v1): un concepto por grupo de ``relevantes`` con su fuente esperada.
CAMPO_CONCEPTOS = "conceptos"
FUENTES = ("BCRP", "WB", "IMF", "MEF", "INEI")
# Prefijos de código con espacio de nombres aceptados por fuente ("WB:NY.GDP.PCAP.KD:PER"); sin prefijo = BCRP.
ALIAS_FUENTE = {"WB": "WB", "WDI": "WB", "BM": "WB", "IMF": "IMF", "FMI": "IMF", "WEO": "IMF",
                "MEF": "MEF", "INEI": "INEI", "BCRP": "BCRP"}
RE_CODIGO_BCRP = re.compile(r"^[A-Z]{2}\d{5}[A-Z]{2}$")


def rutas_conjunto(nombre: str = CONJUNTO_DEFECTO) -> tuple[Path, Path]:
    """(ruta del .jsonl, ruta del manifiesto) del conjunto ``nombre``."""
    return common.eval_path("data", f"{nombre}.jsonl"), common.eval_path("data", f"{nombre}.manifest.json")


SET_PATH, MANIFEST_PATH = rutas_conjunto(CONJUNTO_DEFECTO)
FECHA_REFERENCIA = "2026-10-17"   # fecha con que se resolvieron las frases relativas
# Conjuntos etiquetados en otra fecha (las frases relativas caen en el mismo mes: 2026-10).
FECHA_REFERENCIA_CONJUNTO = {"detalle_v5": "2026-10-18"}
NIVELES = ("N1", "N2", "N3", "N4", "N5", "N6")
TIPOS = ("evolution", "variation", "point", "comparison", "overview")
VIGENTE_DESDE = "2025-06"
CAMPOS = ("id", "nivel", "pregunta", "relevantes", "principal_aceptable", "periodo_esperado",
          "tipo_esperado", "n_series_min", "nota")
_MES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8,
        "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12}
RE_AAAAMM = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


# ---------------------------------------------------------------------------
# Utilidades compartidas con run_detalle.py
# ---------------------------------------------------------------------------

def sha256_canonico(path: Path) -> str:
    """sha256 del contenido con fin de línea LF (forma almacenada en git; ver data/.gitattributes)."""
    import hashlib

    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def verificar_congelado(path: Path = SET_PATH, manifest: Path = MANIFEST_PATH) -> dict:
    """Devuelve el manifiesto si el conjunto coincide con el sha256 congelado; si no, lanza error."""
    if not manifest.is_file():
        raise RuntimeError(f"No existe el manifiesto {manifest.name}: congele el conjunto primero.")
    m = json.loads(manifest.read_text(encoding="utf-8"))
    actual = sha256_canonico(path)
    if actual != m["sha256"]:
        raise RuntimeError(f"El conjunto cambió tras congelarse (sha256 {actual} != {m['sha256']}).")
    return m


def cargar_conjunto(path: Path = SET_PATH) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def grupos_relevantes(item: dict) -> list[list[str]]:
    """Relevantes como lista de grupos (N6: un grupo por concepto; resto: un solo grupo)."""
    rel = item["relevantes"]
    if rel and isinstance(rel[0], list):
        return [list(g) for g in rel]
    return [list(rel)]


def relevantes_planos(item: dict) -> list[str]:
    out: list[str] = []
    for g in grupos_relevantes(item):
        for c in g:
            if c not in out:
                out.append(c)
    return out


def tipos_aceptables(item: dict) -> list[str] | None:
    t = item.get("tipo_esperado")
    if t is None:
        return None
    return [t] if isinstance(t, str) else list(t)


def fuente_de_codigo(codigo: str) -> str:
    """Fuente de un código del plan: prefijo con espacio de nombres (``WB:``, ``IMF:``, ``MEF:``, ``INEI:``,
    ``BCRP:``) o, sin prefijo, BCRP si tiene la forma de código BCRPData; si no, ``OTRA``."""
    c = str(codigo or "").strip()
    if ":" in c:
        return ALIAS_FUENTE.get(c.split(":", 1)[0].strip().upper(), "OTRA")
    return "BCRP" if RE_CODIGO_BCRP.match(c.upper()) else "OTRA"


def _partes(codigo: str) -> tuple[str, set[str]]:
    c = str(codigo or "").strip().upper()
    fuente = fuente_de_codigo(c)
    resto = c.split(":", 1)[1] if ":" in c else c
    return fuente, {x for x in resto.split(":") if x}


def coincide_codigo(codigo: str, patron: str) -> bool:
    """Igualdad de códigos sin distinguir mayúsculas; con espacio de nombres basta la misma fuente y que las
    partes del patrón (indicador, país) estén entre las del código, en cualquier orden
    (``WB:NY.GDP.PCAP.KD:PER`` coincide con ``WB:PER:NY.GDP.PCAP.KD``). ``BCRP:PN01273PM`` = ``PN01273PM``."""
    if str(codigo).strip().upper() == str(patron).strip().upper():
        return True
    fc, pc = _partes(codigo)
    fp, pp = _partes(patron)
    return fc == fp and fc != "OTRA" and bool(pp) and pp <= pc


def _norm_simple(t: str) -> str:
    return unicodedata.normalize("NFKD", (t or "").lower()).encode("ascii", "ignore").decode()


def coincide_concepto(concepto: dict, codigo: str, etiqueta: str = "", laxo: bool = False) -> bool:
    """¿El código del plan responde al concepto? Estricto: fuente esperada y (código aceptable o, con
    ``palabras_clave``, cada grupo con alguna raíz presente en código + etiqueta de la serie). Laxo: además
    acepta ``alternativas_otras_fuentes`` (concepto correcto desde otra fuente)."""
    if fuente_de_codigo(codigo) == concepto["fuente_esperada"]:
        if any(coincide_codigo(codigo, p) for p in concepto.get("codigos_aceptables") or []):
            return True
        grupos = concepto.get("palabras_clave") or []
        if grupos:
            txt = _norm_simple(f"{codigo} {etiqueta}")
            if all(any(_norm_simple(k) in txt for k in g) for g in grupos):
                return True
    if laxo:
        return any(coincide_codigo(codigo, p) for p in concepto.get("alternativas_otras_fuentes") or [])
    return False


def es_multifuente(item: dict) -> bool:
    return bool(item.get(CAMPO_CONCEPTOS))


def leer_indicadores(conjunto: str) -> dict | None:
    p = common.eval_path("data", f"{conjunto}_indicadores.json")
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def _validar_conceptos(it: dict, cat: dict, indicadores: dict | None, errores: list) -> None:
    """Esquema de un ítem multifuente (``conceptos``), códigos BCRP en el catálogo, indicadores WB/FMI en la
    instantánea de metadatos y cobertura temporal (catálogo) de los conceptos BCRP."""
    iid = it["id"]
    conceptos = it[CAMPO_CONCEPTOS]
    if [list(c.get("codigos_aceptables") or []) for c in conceptos] != grupos_relevantes(it):
        errores.append(f"{iid}: relevantes debe ser la lista de codigos_aceptables de cada concepto")
    if int(it["n_series_min"]) != len(conceptos):
        errores.append(f"{iid}: n_series_min != n.º de conceptos")
    if list(it["principal_aceptable"]) != list(conceptos[0].get("codigos_aceptables") or []):
        errores.append(f"{iid}: principal_aceptable debe ser los códigos del primer concepto")
    if len(conceptos) >= 2 and it["nivel"] != "N6":
        errores.append(f"{iid}: con >= 2 conceptos el nivel debe ser N6")
    tipos = tipos_aceptables(it)
    if tipos is not None and any(t not in TIPOS for t in tipos):
        errores.append(f"{iid}: tipo_esperado inválido {it['tipo_esperado']}")
    per = it["periodo_esperado"]
    if per is not None and not all(RE_AAAAMM.match(str(per.get(k, ""))) for k in ("desde", "hasta")):
        errores.append(f"{iid}: periodo_esperado no es AAAA-MM")
        per = None
    for k, c in enumerate(conceptos, start=1):
        f = c.get("fuente_esperada")
        if f not in FUENTES:
            errores.append(f"{iid}: concepto {k}: fuente_esperada inválida {f}")
            continue
        if not str(c.get("concepto_esperado") or "").strip():
            errores.append(f"{iid}: concepto {k}: falta concepto_esperado")
        cods = list(c.get("codigos_aceptables") or [])
        if not cods and not c.get("palabras_clave"):
            errores.append(f"{iid}: concepto {k}: sin codigos_aceptables ni palabras_clave")
        if f in ("MEF", "INEI") and cods:
            errores.append(f"{iid}: concepto {k}: {f} se etiqueta por concepto (palabras_clave), sin códigos")
        for cod in cods + list(c.get("alternativas_otras_fuentes") or []):
            fc = fuente_de_codigo(cod)
            if cod in cods and fc != f:
                errores.append(f"{iid}: concepto {k}: {cod} no es de la fuente {f}")
            if fc == "BCRP" and cod.split(":")[-1] not in cat:
                errores.append(f"{iid}: código {cod} no existe en el catálogo")
            elif fc in ("WB", "IMF"):
                partes = cod.split(":")
                if len(partes) != 3 or not re.fullmatch(r"[A-Z]{3}", partes[2]):
                    errores.append(f"{iid}: código {cod} no tiene la forma FUENTE:INDICADOR:PAIS")
                elif indicadores is None or partes[1] not in (indicadores.get(fc) or {}).get("indicadores", {}):
                    errores.append(f"{iid}: indicador {partes[1]} no está en la instantánea de metadatos {fc}")
            elif fc == "OTRA":
                errores.append(f"{iid}: código {cod} sin fuente reconocida")
        if f == "BCRP" and per is not None:
            cubre = [x for x in cods if x in cat and cat[x]["ini"] and cat[x]["fin"]
                     and cat[x]["ini"] <= per["desde"] and cat[x]["fin"] >= per["hasta"]]
            if not cubre:
                errores.append(f"{iid}: concepto {k}: ninguna serie BCRP cubre {per['desde']}–{per['hasta']}")


def _mes_catalogo(txt: str, fin: bool) -> str | None:
    t = (txt or "").strip()
    m = re.fullmatch(r"([A-Za-z]{3})-(\d{4})", t)
    if m and m.group(1).lower() in _MES:
        return f"{m.group(2)}-{_MES[m.group(1).lower()]:02d}"
    m = re.fullmatch(r"T([1-4])-(\d{4})", t)
    if m:
        q = int(m.group(1))
        return f"{m.group(2)}-{(q * 3 if fin else q * 3 - 2):02d}"
    m = re.fullmatch(r"(\d{4})", t)
    if m:
        return f"{m.group(1)}-{12 if fin else 1:02d}"
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    return None


def leer_catalogo() -> dict[str, dict]:
    """``{codigo: {nombre, grupo, frecuencia, ini, fin}}`` leído del CSV (latin-1, ';')."""
    out: dict[str, dict] = {}
    with common.catalog_csv_path().open(encoding="latin-1", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        next(rd)
        for row in rd:
            if not row or not row[0].strip():
                continue
            out[row[0].strip()] = {
                "nombre": row[3], "grupo": row[2], "frecuencia": row[10],
                "ini": _mes_catalogo(row[15], fin=False), "fin": _mes_catalogo(row[16], fin=True),
                "ini_txt": row[15], "fin_txt": row[16],
            }
    return out


def _texto(t: str) -> str:
    """Minúsculas, sin tildes ni puntuación (normalización declarada en config.yaml)."""
    t = unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", t).split())


def _palabras(t: str) -> set[str]:
    return set(_texto(t).split())


# ---------------------------------------------------------------------------
# Validación
# ---------------------------------------------------------------------------

def validar(items: list[dict], conjunto: str = CONJUNTO_DEFECTO) -> dict:
    cat = leer_catalogo()
    errores: list[str] = []
    advertencias: list[str] = []
    ids = [i.get("id") for i in items]
    if len(set(ids)) != len(ids):
        errores.append("ids duplicados")

    indicadores = leer_indicadores(conjunto) if any(es_multifuente(i) for i in items) else None
    for it in items:
        iid = it.get("id")
        faltan = [c for c in CAMPOS if c not in it]
        if faltan:
            errores.append(f"{iid}: faltan campos {faltan}")
            continue
        if es_multifuente(it):
            if it["nivel"] not in NIVELES:
                errores.append(f"{iid}: nivel inválido {it['nivel']}")
            _validar_conceptos(it, cat, indicadores, errores)
            continue
        if it["nivel"] not in NIVELES:
            errores.append(f"{iid}: nivel inválido {it['nivel']}")
        tipos = tipos_aceptables(it)
        if tipos is not None and any(t not in TIPOS for t in tipos):
            errores.append(f"{iid}: tipo_esperado inválido {it['tipo_esperado']}")
        grupos = grupos_relevantes(it)
        if it["nivel"] == "N6" and len(grupos) < 2:
            errores.append(f"{iid}: N6 requiere relevantes como lista de >=2 grupos")
        if it["nivel"] == "N6" and it["n_series_min"] != len(grupos):
            errores.append(f"{iid}: n_series_min ({it['n_series_min']}) != n.º de grupos ({len(grupos)})")
        planos = relevantes_planos(it)
        for c in planos + list(it["principal_aceptable"]):
            if c not in cat:
                errores.append(f"{iid}: código {c} no existe en el catálogo")
        fuera = [c for c in it["principal_aceptable"] if c not in planos]
        if fuera:
            errores.append(f"{iid}: principal_aceptable fuera de relevantes: {fuera}")

        if CAMPO_CONOCIMIENTO in it:
            if it[CAMPO_CONOCIMIENTO] is not True:
                errores.append(f"{iid}: {CAMPO_CONOCIMIENTO} debe ser true (omitir el campo si no aplica)")
            if not str(it.get("fuente_periodo") or "").strip():
                errores.append(f"{iid}: falta fuente_periodo (fuente del periodo o motivo de dejarlo null)")

        if CAMPO_SIMPLE in it:
            if it[CAMPO_SIMPLE] is not True:
                errores.append(f"{iid}: {CAMPO_SIMPLE} debe ser true (omitir el campo si no aplica)")
            if it["nivel"] not in ("N2", "N3", "N4", "N5"):
                errores.append(f"{iid}: {CAMPO_SIMPLE} solo aplica a N2–N5")

        if CAMPO_ORDEN in it:
            if it[CAMPO_ORDEN] is not True:
                errores.append(f"{iid}: {CAMPO_ORDEN} debe ser true (omitir el campo si no aplica)")
            if it["nivel"] != "N6":
                errores.append(f"{iid}: {CAMPO_ORDEN} solo aplica a N6")
            else:
                vistos: set[str] = set()
                for g in grupos:
                    if vistos & set(g):
                        errores.append(f"{iid}: {CAMPO_ORDEN}: códigos repetidos entre grupos {sorted(vistos & set(g))}")
                    vistos |= set(g)
                fuera_g1 = [c for c in it["principal_aceptable"] if c not in grupos[0]]
                if fuera_g1:
                    errores.append(f"{iid}: {CAMPO_ORDEN}: principal_aceptable fuera del primer grupo: {fuera_g1}")

        per = it["periodo_esperado"]
        principales = set(it["principal_aceptable"])
        # En N6 se exige cobertura por grupo (con los principales de cada grupo).
        grupos_ppal = [[c for c in g if c in principales] or g for g in grupos]
        if per is not None:
            for k in ("desde", "hasta"):
                if not RE_AAAAMM.match(str(per.get(k, ""))):
                    errores.append(f"{iid}: periodo_esperado.{k} no es AAAA-MM")
            if per["desde"] > per["hasta"]:
                errores.append(f"{iid}: desde > hasta")
            for gi, g in enumerate(grupos_ppal):
                cubre = [c for c in g if c in cat and cat[c]["ini"] and cat[c]["fin"]
                         and cat[c]["ini"] <= per["desde"] and cat[c]["fin"] >= per["hasta"]]
                if cubre:
                    continue
                inicio_ok = [c for c in g if c in cat and cat[c]["ini"] and cat[c]["ini"] <= per["desde"]]
                if per.get("relativo") and inicio_ok:
                    fin_max = max(cat[c]["fin"] for c in inicio_ok if cat[c]["fin"])
                    advertencias.append(
                        f"{iid}: grupo {gi + 1}: periodo relativo hasta {per['hasta']} posterior al fin "
                        f"registrado en el catálogo ({fin_max}); la API puede tener datos más recientes")
                else:
                    errores.append(f"{iid}: grupo {gi + 1}: ninguna serie principal cubre "
                                   f"{per['desde']}–{per['hasta']} según el catálogo")
        else:
            for gi, g in enumerate(grupos_ppal):
                if not any(c in cat and (cat[c]["fin"] or "") >= VIGENTE_DESDE for c in g):
                    advertencias.append(f"{iid}: grupo {gi + 1}: ninguna serie principal vigente "
                                        f"(fin >= {VIGENTE_DESDE})")

    # Casi duplicados frente al golden set v1 (solo v1; nunca se abre v2).
    cfg = common.load_config()["golden_set_v2"]
    u_ratio, u_jac = float(cfg["umbral_similitud_ratio"]), float(cfg["umbral_similitud_jaccard"])
    if conjunto in UMBRAL_ESTRICTO:
        u_ratio = min(u_ratio, UMBRAL_ESTRICTO[conjunto])
        u_jac = min(u_jac, UMBRAL_ESTRICTO[conjunto])
    v1 = common.load_golden_set(path=common.eval_path("data", "golden_set.jsonl"))
    max_sim = {"ratio": 0.0, "jaccard": 0.0}
    for it in items:
        a = _texto(it["pregunta"])
        pa = _palabras(it["pregunta"])
        for g in v1:
            b = _texto(g["texto"])
            pb = _palabras(g["texto"])
            r = difflib.SequenceMatcher(None, a, b).ratio()
            j = len(pa & pb) / len(pa | pb) if pa | pb else 0.0
            max_sim["ratio"] = max(max_sim["ratio"], r)
            max_sim["jaccard"] = max(max_sim["jaccard"], j)
            if r >= u_ratio or j >= u_jac:
                errores.append(f"{it['id']}: casi duplicado de {g['id']} del golden set v1 "
                               f"(ratio={r:.2f}, jaccard={j:.2f})")

    # Held-out: además, distinto de los conjuntos «nivel de detalle» previos (v2: detalle_v1;
    # v3: detalle_v1 y detalle_v2). Claves ratio_<conjunto> / jaccard_<conjunto>.
    previos_nombres = PREVIOS.get(conjunto, [CONJUNTO_DEFECTO] if conjunto != CONJUNTO_DEFECTO else [])
    for nombre_previo in previos_nombres:
        kr, kj = f"ratio_{nombre_previo}", f"jaccard_{nombre_previo}"
        max_sim[kr] = 0.0
        max_sim[kj] = 0.0
        previos = cargar_conjunto(rutas_conjunto(nombre_previo)[0])
        for it in items:
            a, pa = _texto(it["pregunta"]), _palabras(it["pregunta"])
            for g in previos:
                b, pb = _texto(g["pregunta"]), _palabras(g["pregunta"])
                r = difflib.SequenceMatcher(None, a, b).ratio()
                j = len(pa & pb) / len(pa | pb) if pa | pb else 0.0
                max_sim[kr] = max(max_sim[kr], r)
                max_sim[kj] = max(max_sim[kj], j)
                if r >= u_ratio or j >= u_jac:
                    errores.append(f"{it['id']}: casi duplicado de {g['id']} de {nombre_previo} "
                                   f"(ratio={r:.2f}, jaccard={j:.2f})")

    por_nivel = {n: sum(1 for i in items if i.get("nivel") == n) for n in NIVELES}
    codigos = sorted({c for i in items for c in relevantes_planos(i)})
    informe = {"n_items": len(items), "por_nivel": por_nivel, "n_codigos_distintos": len(codigos),
               "errores": errores, "advertencias": advertencias,
               "similitud_maxima_con_golden_v1": {k: round(v, 3) for k, v in max_sim.items()},
               "umbrales_similitud": {"ratio": u_ratio, "jaccard": u_jac}}
    conoc = [i for i in items if i.get(CAMPO_CONOCIMIENTO) is True]
    if conoc:
        informe["subgrupo_conocimiento"] = {
            "n": len(conoc), "ids": [i["id"] for i in conoc],
            "por_nivel": {n: sum(1 for i in conoc if i.get("nivel") == n) for n in NIVELES},
            "sin_periodo_etiquetado": [i["id"] for i in conoc if i["periodo_esperado"] is None]}
    simples = [i for i in items if i.get(CAMPO_SIMPLE) is True]
    if simples:
        informe["subgrupo_simple"] = {
            "n": len(simples), "ids": [i["id"] for i in simples],
            "por_nivel": {n: sum(1 for i in simples if i.get("nivel") == n) for n in NIVELES}}
    ordenados = [i for i in items if i.get(CAMPO_ORDEN) is True]
    if ordenados:
        informe["subgrupo_orden"] = {
            "n": len(ordenados), "ids": [i["id"] for i in ordenados],
            "por_n_grupos": {str(k): sum(1 for i in ordenados if len(grupos_relevantes(i)) == k)
                             for k in sorted({len(grupos_relevantes(i)) for i in ordenados})}}
    multi = [i for i in items if es_multifuente(i)]
    if multi:
        conceptos = [c for i in multi for c in i[CAMPO_CONCEPTOS]]
        informe["subgrupo_multifuente"] = {
            "n": len(multi), "n_conceptos": len(conceptos),
            "conceptos_por_fuente": {f: sum(1 for c in conceptos if c["fuente_esperada"] == f) for f in FUENTES},
            "items_que_combinan_fuentes": sum(1 for i in multi
                                              if len({c["fuente_esperada"] for c in i[CAMPO_CONCEPTOS]}) >= 2)}
    return informe


def congelar(informe: dict, conjunto: str = CONJUNTO_DEFECTO) -> dict:
    set_path, manifest_path = rutas_conjunto(conjunto)
    sha = sha256_canonico(set_path)
    git = common.git_info()
    protocolo_extra: list[str] = []
    if conjunto == "multifuente_v1":
        protocolo_extra = [
            "Conjunto de PRUEBA (held-out) multifuente v1: preguntas de datos que requieren los proveedores nuevos "
            "(Banco Mundial WDI, FMI DataMapper, MEF y INEI datos abiertos) o los combinan con BCRPData. Un grupo de "
            "relevantes por concepto (campo conceptos: concepto_esperado, fuente_esperada, codigos_aceptables, "
            "palabras_clave, alternativas_otras_fuentes).",
            "WB/FMI: códigos con espacio de nombres FUENTE:INDICADOR:PAIS; indicadores verificados contra los metadatos "
            "públicos (api.worldbank.org e imf.org/external/datamapper/api/v1/indicators, solo lectura; instantánea "
            "sin valores en data/multifuente_v1_indicadores.json); en WB se comprobó además que haya datos en el "
            "periodo pedido (solo conteos). FMI: solo metadatos (cobertura por país no verificada).",
            "MEF/INEI: sus códigos aún no están definidos; se etiquetan por concepto: fuente esperada + palabras "
            "clave (cada grupo debe aparecer en el código o la etiqueta de la serie). alternativas_otras_fuentes = "
            "series de otra fuente que responden el concepto (acierto laxo, fuente incorrecta).",
            "Similitud (difflib y Jaccard) < 0,70 frente a detalle_v1–v5 y al golden set v1; el golden set v2 y los "
            "resultados *v2test* no se abrieron. Ninguna cifra en el conjunto.",
            "Para no contaminarlo: no se comparte con quien implementa los proveedores, y se congela y confirma en git "
            "ANTES de cualquier ejecución del sistema sobre él.",
        ]
    elif conjunto == "detalle_v5":
        protocolo_extra = [
            "Conjunto de PRUEBA (held-out) v5: 120 preguntas nuevas (20 por nivel, ids m*), redactadas cuando "
            "detalle_v1 a detalle_v4 ya eran conjuntos de desarrollo, con temas y redacción distintos (turismo y "
            "hospedaje, derivados cambiarios, Banco de la Nación, exportaciones por departamento, profundización "
            "financiera, ahorro-inversión, finanzas públicas del siglo XIX y guano, población, inversión pública por "
            "departamento, monedas y bolsas del mundo, pecuario, salarios 1895–1930, Ayacucho, economía de EE. UU., "
            "competitividad cambiaria, calidad del empleo, capacidad instalada, franja de precios, mercado "
            "inmobiliario por distrito, aduanas, cajas rurales y municipales).",
            "Similitud (difflib y Jaccard de palabras) < 0,70 frente a detalle_v1, detalle_v2, detalle_v3, detalle_v4 "
            "y el golden set v1 (= ítems dev del golden set v2); los ítems de prueba del golden set v2 no se abrieron.",
            "Para no contaminarlo: no se abrieron golden_set_v2 ni resultados *v2test*, no se comparte con quien "
            "modifica la plataforma, y se congela y confirma en git ANTES de cualquier ejecución del sistema sobre él.",
            "N1 (tema general): relevantes = series de referencia principales del tema (etiquetado amplio); "
            "principal_aceptable = varias series representativas del tema.",
            "Subgrupo periodo_depende_de_conocimiento: el periodo se infiere de conocimiento del mundo solo con "
            "hechos anteriores a 2025 y de fecha cierta (gobiernos de Odría, Prado II, Belaúnde I y II, Velasco, "
            "Morales Bermúdez, Toledo, Kuczynski y Vizcarra; mandatos de Obama y del primer Trump; «Fujishock» de "
            "agosto de 1990; TLC con EE. UU. y con China; adopción de metas explícitas de inflación en 2002; ciclo de "
            "alzas de la Reserva Federal 2022–2023; segunda vuelta de 2021; Juegos Panamericanos Lima 2019; "
            "referéndum del Brexit). Cada ítem lleva fuente_periodo; no hay ítems «actual presidente».",
            "Subgrupo pregunta_simple (N2–N5): preguntas de un solo indicador claro, sin ambigüedad de serie, para "
            "medir la sobre-aclaración (aclarar cuando no hace falta).",
            "N6 con orden explícito (orden_explicito: true, 20 ítems: 12 con dos y 8 con tres indicadores): la "
            "pregunta nombra los indicadores en un orden; relevantes son los grupos en ese orden y "
            "principal_aceptable contiene SOLO series del primer grupo, de modo que acierto_principal mide si la "
            "primera serie del plan es el primer indicador pedido y orden_correcto si el plan respeta el orden.",
        ]
    elif conjunto == "detalle_v4":
        protocolo_extra = [
            "Conjunto de PRUEBA (held-out) v4: 90 preguntas nuevas (15 por nivel), redactadas cuando "
            "detalle_v1, detalle_v2 y detalle_v3 ya eran conjuntos de desarrollo, con redacción y temas distintos "
            "(deuda externa, operaciones de reporte, sistemas de pagos LBTR/CCE, historia 1950–1959 y colonial, "
            "cuenta financiera, Loreto, salarios, construcción, alimentos importados, empresas estatales, fondos "
            "mutuos, tarifas; otros commodities, departamentos y periodos).",
            "Similitud (difflib y Jaccard de palabras) < 0,70 frente a detalle_v1, detalle_v2, detalle_v3 y el "
            "golden set v1 (= ítems dev del golden set v2); los ítems de prueba del golden set v2 no se abrieron.",
            "Para no contaminarlo: no se abrieron golden_set_v2 ni resultados *v2test*, no se comparte con quien "
            "modifica la plataforma, y se congela y confirma en git ANTES de cualquier ejecución del sistema sobre él.",
            "N1 (tema general): relevantes = series de referencia principales del tema (etiquetado amplio); "
            "principal_aceptable = varias series representativas del tema.",
            "Subgrupo periodo_depende_de_conocimiento: el periodo se infiere de conocimiento del mundo solo con "
            "hechos anteriores a 2025 y de fecha cierta (gobiernos de García I y II, Fujimori, Paniagua, Merino, "
            "Humala y Castillo; estado de emergencia por la COVID-19; Reactiva Perú; quiebra de Lehman Brothers; "
            "Segunda Guerra Mundial) o fechado con los datos de la propia serie (tasa de referencia en su mínimo). "
            "Cada ítem lleva fuente_periodo; no hay ítems «actual presidente».",
            "Subgrupo pregunta_simple (N2–N5): preguntas de un solo indicador claro, sin ambigüedad de serie, para "
            "medir la sobre-aclaración (aclarar cuando no hace falta).",
        ]
    elif conjunto == "detalle_v3":
        protocolo_extra = [
            "Conjunto de PRUEBA (held-out) v3: 90 preguntas nuevas (15 por nivel), redactadas cuando "
            "detalle_v1 y detalle_v2 ya eran conjuntos de desarrollo, con redacción y temas distintos de "
            "ambos (otros indicadores, departamentos, commodities, frecuencias y periodos).",
            "Similitud (difflib y Jaccard de palabras) < 0,70 frente a detalle_v1, detalle_v2 y el golden "
            "set v1 (= ítems dev del golden set v2); los ítems de prueba del golden set v2 no se abrieron.",
            "Para no contaminarlo: no se abrieron golden_set_v2 ni resultados *v2test*, no se comparte con "
            "quien modifica la plataforma, y se congela y confirma en git ANTES de cualquier ejecución del "
            "sistema sobre él.",
            "N1 (tema general): relevantes = series de referencia principales del tema (etiquetado amplio); "
            "principal_aceptable = varias series representativas del tema.",
            "Subgrupo periodo_depende_de_conocimiento: el periodo se infiere de conocimiento del mundo "
            "(gobiernos, cuarentena 2020, El Niño costero 2017, guerra en Ucrania, ciclo de alzas del BCRP). "
            "periodo_esperado lo etiquetó el autor con su conocimiento y la fuente en fuente_periodo; "
            "cuando las fechas son recientes (2025–2026) e inciertas, periodo_esperado = null y "
            "fuente_periodo explica por qué (no se adivina).",
        ]
    elif conjunto != CONJUNTO_DEFECTO:
        protocolo_extra = [
            "Conjunto de PRUEBA (held-out): redactado después de las corridas de detalle_v1, con "
            "redacción y temas distintos (indicadores, regiones, commodities y periodos no usados en "
            "detalle_v1); similitud con detalle_v1 y con el golden set v1 por debajo de los umbrales.",
            "Para no contaminarlo: no se abrieron golden_set_v2 ni resultados *v2test*, no se comparte "
            "con quien modifica la plataforma, y se congela y confirma en git ANTES de cualquier "
            "ejecución del sistema sobre él.",
            "N1 (tema general): relevantes = series de referencia principales del tema (etiquetado "
            "amplio); principal_aceptable = las más representativas del tema.",
        ]
    manifiesto = {
        "conjunto": conjunto,
        "archivo": f"evaluation/data/{conjunto}.jsonl",
        "sha256": sha,
        "estado": ESTADOS.get(conjunto, "borrador para revisión del asesor"),
        "fecha_congelado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit_al_congelar": git.get("commit"),
        "rama": git.get("rama"),
        "fecha_referencia_frases_relativas": FECHA_REFERENCIA_CONJUNTO.get(conjunto, FECHA_REFERENCIA),
        "catalogo_csv_sha256": common.file_sha256(common.catalog_csv_path()),
        "n_items": informe["n_items"],
        "por_nivel": informe["por_nivel"],
        "n_codigos_distintos": informe["n_codigos_distintos"],
        "validacion": {"errores": len(informe["errores"]), "advertencias": informe["advertencias"],
                       "similitud_maxima_con_golden_v1": informe["similitud_maxima_con_golden_v1"],
                       **({"umbrales_similitud": informe["umbrales_similitud"],
                           "subgrupo_conocimiento": informe["subgrupo_conocimiento"]}
                          if "subgrupo_conocimiento" in informe else {}),
                       **({"subgrupo_simple": informe["subgrupo_simple"]} if "subgrupo_simple" in informe else {}),
                       **({"subgrupo_orden": informe["subgrupo_orden"]} if "subgrupo_orden" in informe else {}),
                       **({"subgrupo_multifuente": informe["subgrupo_multifuente"]}
                          if "subgrupo_multifuente" in informe else {})},
        **({"metadatos_indicadores_sha256": sha256_canonico(common.eval_path("data", f"{conjunto}_indicadores.json"))}
           if "subgrupo_multifuente" in informe else {}),
        "protocolo": [
            "Preguntas redactadas por el autor del arnés (no copiadas de los golden sets); se verificó "
            "la similitud con el golden set v1 (umbrales de config.yaml). El golden set v2 no se abrió.",
            "Etiquetas (relevantes, principal_aceptable) tomadas SOLO del catálogo "
            "backend/data/BCRPData-metadata.csv (búsquedas por nombre/grupo con scripts propios) y de "
            "la nomenclatura pública del BCRP; no se usó la salida del sistema.",
            "Ninguna pregunta se ejecutó en el sistema antes de congelar este archivo (sha256 arriba).",
            "relevantes = series que responden la pregunta AL NIVEL DE DETALLE PEDIDO (en N4/N5 la serie "
            "agregada no cuenta); principal_aceptable = series válidas como primera serie del plan "
            "(medida precisa en N3). N6: relevantes es lista de grupos, uno por concepto.",
            "Frases relativas («últimos seis meses», «desde 2020») resueltas contra la fecha de "
            "referencia, con tolerancia_meses declarada por ítem.",
        ] + protocolo_extra,
    }
    manifest_path.write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifiesto


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--congelar", action="store_true", help="escribe el manifiesto si no hay errores")
    ap.add_argument("--conjunto", default=CONJUNTO_DEFECTO, help="detalle_v1 (defecto), detalle_v2, detalle_v3, detalle_v4 o detalle_v5")
    a = ap.parse_args()
    set_path, manifest_path = rutas_conjunto(a.conjunto)
    informe = validar(cargar_conjunto(set_path), a.conjunto)
    print(json.dumps({k: v for k, v in informe.items()}, ensure_ascii=False, indent=1))
    if informe["errores"]:
        print(f"[DETALLE] {len(informe['errores'])} errores: NO se congela.")
        sys.exit(1)
    if a.congelar:
        if manifest_path.exists():
            prev = json.loads(manifest_path.read_text(encoding="utf-8"))
            if prev.get("sha256") != sha256_canonico(set_path):
                print("[DETALLE] Ya existe un manifiesto con otro sha256: el conjunto congelado no se "
                      "reescribe. Cree un conjunto nuevo si las etiquetas cambian.")
                sys.exit(2)
            print(f"[DETALLE] ya congelado (sha256={prev['sha256']}); el manifiesto no se reescribe.")
            return
        m = congelar(informe, a.conjunto)
        print(f"[DETALLE] congelado sha256={m['sha256']} → {manifest_path}")


if __name__ == "__main__":
    main()
