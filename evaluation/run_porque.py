"""Preguntas «por qué / explica» (``data/porque_v1.jsonl``): informe del analista con y sin las nuevas fuentes
documentales (Reportes de Inflación, notas de Programa Monetario, glosario oficial del BCRP, informes técnicos del
INEI), juez gpt-4o y chequeos deterministas.

Conjunto de PRUEBA (held-out), congelado con ``validar --congelar`` (sha256 canónico LF en
``data/porque_v1.manifest.json``) ANTES de cualquier ejecución; ``generar`` se niega a correr si el sha256 no coincide.
No se abre el golden set v2 ni resultados ``*v2test*``.

Condiciones (mismo commit, ablación por bandera):
    A = ``DOC_SOURCES=0`` (corpus actual: glosario, metodología y fichas de series);
    B = ``DOC_SOURCES=1`` (con los documentos nuevos).
``ECONOMIST_REPORT_RAG`` queda como esté en el entorno (activo por defecto) y se registra. ``PLAN_CACHE=0`` se fija
siempre (la caché semántica de planes podría hacer que una condición herede planes de la otra).

Generación (maquinaria de ``informe_rag_dev.py``): ``main.nl_query`` en proceso, ``audience_level`` = perfil, contexto
web ``ddg`` (``--web off`` lo apaga). Todo lo que NO es el informe se repite idéntico entre condiciones con cachés en
disco de este arnés (prefijo ``porque_``): llamadas de chat a OpenAI por solicitud exacta (el planificador recibe la
misma solicitud en A y B y obtiene la misma respuesta), DuckDuckGo por (consulta, n) y BCRPData por (códigos, desde,
hasta). Solo cambia la solicitud al economista cuando cambian los documentos recuperados. Escrituras en la BD anuladas.

Juez: el MISMO de ``run_oe3.py`` (condición INF): ``construir_prompt_juez`` (rúbrica ``rubric.md``), ``mensaje_juez``
y ``juzgar`` (gpt-4o, temperatura 0, seed 42, JSON validado, 1 reintento), una respuesta por llamada, orden aleatorio
con la semilla de ``config.yaml``. Material de referencia (a) = mensaje de usuario que recibió el redactor del informe
(en B incluye los fragmentos nuevos: asimetría declarada, igual que en ``informe_rag_dev.py``); (b) =
``respuesta_referencia`` del conjunto (cualitativa, sin cifras).

Chequeos deterministas (``chequeos_deterministas``, funciones puras probadas en ``tests/test_porque.py``):
    - informe con citas válidas: tiene al menos una cita [n] y todas apuntan a un fragmento entregado;
    - citas verificadas contra los fragmentos: la oración que lleva la cita comparte >= ``UMBRAL_SOPORTE`` de sus
      raíces de contenido (6 letras, palabras de >= 5 letras sin palabras vacías) con el/los fragmento(s) citado(s) y
      toda cifra de esa oración aparece en el fragmento citado o en los datos entregados;
    - fuentes con fecha que se solapa con el periodo de la pregunta: fecha tomada de los campos de la fuente
      (``fecha``, ``date``, ``published_at``, ``periodo_desde``/``periodo_hasta``…) o, si no hay, del título/ref_id
      (mes y año, AAAA-MM, trimestre o año); se solapa si su intervalo corta [desde, hasta + ``--margen-meses``];
    - cifras no respaldadas: cifras del informe (``cifras.extraer_cifras``: sin años, días ni duraciones) que no
      coinciden (tolerancia de ``config.yaml``) con ningún número del material entregado ni de la pregunta.

Uso (desde la raíz del repositorio):
    env\\Scripts\\python.exe evaluation/run_porque.py validar [--congelar]
    env\\Scripts\\python.exe evaluation/run_porque.py generar --condicion A --presupuesto 0.60
    env\\Scripts\\python.exe evaluation/run_porque.py generar --condicion B --presupuesto 0.60
    env\\Scripts\\python.exe evaluation/run_porque.py generar --condicion A --solo p01,p02 --solo-generar --presupuesto 0.02
    env\\Scripts\\python.exe evaluation/run_porque.py comparar results/porque_v1_A_<ts>.json results/porque_v1_B_<ts>.json
    env\\Scripts\\python.exe evaluation/run_porque.py chequear results/porque_v1_A_<ts>.json   # sin LLM

``generar`` exige que el backend soporte la bandera ``DOC_SOURCES`` (se busca el nombre en ``backend/``); sin soporte
solo se permite ``--solo-generar`` (validación del script) o ``--forzar-sin-soporte``.
"""

from __future__ import annotations

import argparse
import asyncio
import difflib
import hashlib
import json
import os
import random
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
from common import CostTracker, PresupuestoExcedido, eval_path, file_sha256, load_config  # noqa: E402

CONJUNTO = "porque_v1"
PREFIJO = "porque"
PERFILES = ("ciudadano", "estudiante", "profesional")
TEMAS = ("inflacion", "tasa", "pbi", "pbi_sectorial", "tipo_cambio", "terminos_intercambio", "credito", "fiscal")
CAMPOS = ("id", "tema", "perfil", "pregunta", "periodo", "series_esperadas", "respuesta_referencia", "nota")
CONDICIONES = {"A": "0", "B": "1"}
UMBRAL_SIMILITUD = 0.70
UMBRAL_SOPORTE = 0.30
MARGEN_MESES = 6
RE_AAAAMM = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
RE_PORQUE = re.compile(r"por qu[eé]|qu[eé] explic|qu[eé] llev[oó]|qu[eé] impuls[oó]|c[oó]mo justific", re.I)
PREVIOS = ("detalle_v1", "detalle_v2", "detalle_v3", "detalle_v4", "detalle_v5")


def rutas() -> tuple[Path, Path]:
    return eval_path("data", f"{CONJUNTO}.jsonl"), eval_path("data", f"{CONJUNTO}.manifest.json")


def cargar_items() -> list[dict]:
    path, _ = rutas()
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


# ---------------------------------------------------------------------------
# Validación y congelamiento
# ---------------------------------------------------------------------------

def _texto(t: str) -> str:
    t = unicodedata.normalize("NFKD", (t or "").lower()).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", t).split())


def validar(items: list[dict]) -> dict:
    import validar_detalle as vd

    cat = vd.leer_catalogo()
    errores: list[str] = []
    advertencias: list[str] = []
    ids = [i.get("id") for i in items]
    if len(set(ids)) != len(ids):
        errores.append("ids duplicados")
    for it in items:
        iid = it.get("id")
        faltan = [c for c in CAMPOS if c not in it]
        if faltan:
            errores.append(f"{iid}: faltan campos {faltan}")
            continue
        if it["perfil"] not in PERFILES:
            errores.append(f"{iid}: perfil inválido {it['perfil']}")
        if it["tema"] not in TEMAS:
            errores.append(f"{iid}: tema inválido {it['tema']}")
        if not RE_PORQUE.search(it["pregunta"]):
            errores.append(f"{iid}: la pregunta no es de tipo «por qué / qué explicó»")
        per = it["periodo"] or {}
        if not all(RE_AAAAMM.match(str(per.get(k, ""))) for k in ("desde", "hasta")):
            errores.append(f"{iid}: periodo no es AAAA-MM")
            continue
        if per["desde"] > per["hasta"]:
            errores.append(f"{iid}: desde > hasta")
        if not ("2020-01" <= per["desde"] and per["hasta"] <= "2025-12"):
            errores.append(f"{iid}: periodo fuera de 2020–2025")
        # Referencia sin cifras: solo se admiten años (19xx/20xx).
        nums = [n for n in re.findall(r"\d+(?:[.,]\d+)?", it["respuesta_referencia"])
                if not re.fullmatch(r"(19|20)\d\d", n)]
        if nums:
            errores.append(f"{iid}: respuesta_referencia contiene cifras {nums}")
        if not it["series_esperadas"]:
            errores.append(f"{iid}: sin series_esperadas")
        for c in it["series_esperadas"]:
            if c not in cat:
                errores.append(f"{iid}: código {c} no existe en el catálogo")
        cubre = [c for c in it["series_esperadas"] if c in cat and cat[c]["ini"] and cat[c]["fin"]
                 and cat[c]["ini"] <= per["desde"] and cat[c]["fin"] >= per["hasta"]]
        if not cubre:
            errores.append(f"{iid}: ninguna serie esperada cubre {per['desde']}–{per['hasta']} según el catálogo")
        elif len(cubre) < len(it["series_esperadas"]):
            advertencias.append(f"{iid}: series que no cubren el periodo según el catálogo: "
                                f"{sorted(set(it['series_esperadas']) - set(cubre))}")
    conteo = {p: sum(1 for i in items if i.get("perfil") == p) for p in PERFILES}
    if conteo and max(conteo.values()) - min(conteo.values()) > 1:
        errores.append(f"perfiles desequilibrados {conteo}")

    # Casi duplicados (umbral único 0,70 en difflib y Jaccard) frente al golden set v1 y detalle_v1–v5.
    refs: list[tuple[str, str]] = [(f"golden_v1:{g['id']}", g["texto"]) for g in
                                   common.load_golden_set(path=eval_path("data", "golden_set.jsonl"))]
    for nombre in PREVIOS:
        refs += [(f"{nombre}:{x['id']}", x["pregunta"]) for x in vd.cargar_conjunto(vd.rutas_conjunto(nombre)[0])]
    max_sim = {"ratio": 0.0, "jaccard": 0.0}
    for it in items:
        a, pa = _texto(it["pregunta"]), set(_texto(it["pregunta"]).split())
        for rid, txt in refs:
            b, pb = _texto(txt), set(_texto(txt).split())
            r = difflib.SequenceMatcher(None, a, b).ratio()
            j = len(pa & pb) / len(pa | pb) if pa | pb else 0.0
            max_sim["ratio"], max_sim["jaccard"] = max(max_sim["ratio"], r), max(max_sim["jaccard"], j)
            if r >= UMBRAL_SIMILITUD or j >= UMBRAL_SIMILITUD:
                errores.append(f"{it['id']}: casi duplicado de {rid} (ratio={r:.2f}, jaccard={j:.2f})")
    return {"n_items": len(items), "por_perfil": conteo,
            "por_tema": {t: sum(1 for i in items if i.get("tema") == t) for t in TEMAS},
            "por_anio_inicio": {str(y): sum(1 for i in items if (i.get("periodo") or {}).get("desde", "")[:4] == str(y))
                                for y in range(2020, 2026)},
            "n_codigos_distintos": len({c for i in items for c in i.get("series_esperadas", [])}),
            "errores": errores, "advertencias": advertencias,
            "similitud_maxima": {k: round(v, 3) for k, v in max_sim.items()},
            "umbral_similitud": UMBRAL_SIMILITUD}


def congelar(informe: dict) -> dict:
    import validar_detalle as vd

    path, manifest = rutas()
    git = common.git_info()
    m = {
        "conjunto": CONJUNTO, "archivo": f"evaluation/data/{CONJUNTO}.jsonl",
        "sha256": vd.sha256_canonico(path),
        "estado": "conjunto de prueba (held-out), borrador para revisión del asesor",
        "fecha_congelado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit_al_congelar": git.get("commit"), "rama": git.get("rama"),
        "catalogo_csv_sha256": common.file_sha256(common.catalog_csv_path()),
        "n_items": informe["n_items"], "por_perfil": informe["por_perfil"], "por_tema": informe["por_tema"],
        "por_anio_inicio": informe["por_anio_inicio"], "n_codigos_distintos": informe["n_codigos_distintos"],
        "validacion": {"errores": len(informe["errores"]), "advertencias": informe["advertencias"],
                       "similitud_maxima": informe["similitud_maxima"], "umbral_similitud": UMBRAL_SIMILITUD},
        "protocolo": [
            "Preguntas «por qué / qué explicó» sobre dinámicas macroeconómicas del Perú con periodo claro (2020–2025): "
            "inflación, tasa de referencia, PBI y sectores, tipo de cambio, términos de intercambio, crédito y fiscal.",
            "Redactadas por el autor del arnés; similitud (difflib y Jaccard) < 0,70 frente al golden set v1 y a "
            "detalle_v1–v5. El golden set v2 y los resultados *v2test* no se abrieron.",
            "series_esperadas tomadas SOLO del catálogo backend/data/BCRPData-metadata.csv (búsquedas propias); se "
            "verificó la cobertura temporal de al menos una serie por pregunta.",
            "respuesta_referencia: factores explicativos de conocimiento público, redactados SIN cifras (solo años); "
            "en 2025 la referencia es prudente y pide apoyarse en los datos. No se usó la salida del sistema.",
            "Perfiles equilibrados (ciudadano/estudiante/profesional). Conjunto reservado: no se comparte con quien "
            "modifica la plataforma y se congela y confirma en git ANTES de cualquier ejecución sobre él.",
        ],
    }
    manifest.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return m


def verificar_congelado() -> dict:
    import validar_detalle as vd

    path, manifest = rutas()
    return vd.verificar_congelado(path, manifest)


# ---------------------------------------------------------------------------
# Chequeos deterministas (funciones puras)
# ---------------------------------------------------------------------------

_CITA_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_FRAG_RE = re.compile(r"^\[(\d+)\]\s*(.*)$")
_MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
          "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
          "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "set": 9,
          "oct": 10, "nov": 11, "dic": 12}
_STOP = {"sobre", "entre", "desde", "hasta", "durante", "porque", "tambien", "aunque", "mientras", "cuando",
         "donde", "estos", "estas", "otros", "otras", "puede", "pueden", "parte", "mayor", "menor", "segun",
         "tiene", "tienen", "ademas", "periodo", "nivel", "forma", "cual", "cuales", "mismo", "misma", "siendo",
         "habia", "fueron", "estaba", "estuvo", "hacia", "respecto", "debido", "como", "dicho", "dicha", "luego"}
CLAVES_FECHA_RANGO = (("periodo_desde", "periodo_hasta"), ("period_from", "period_to"), ("date_from", "date_to"),
                      ("desde", "hasta"))
CLAVES_FECHA_PUNTO = ("fecha_publicacion", "fecha", "published_at", "publication_date", "published", "date",
                      "periodo", "period", "anio", "year")


def _norm(t: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", t or "") if unicodedata.category(ch) != "Mn").lower()


def fragmentos_documentales(contexto: str) -> dict[int, str]:
    """Fragmentos [n] del bloque «CONTEXTO DOCUMENTAL» del mensaje al redactor (n → texto)."""
    out: dict[int, str] = {}
    dentro, ultimo = False, None
    for linea in (contexto or "").splitlines():
        if not dentro:
            if linea.strip().upper().startswith("CONTEXTO DOCUMENTAL"):
                dentro = True
            continue
        if not linea.strip():
            if out:
                break
            continue
        m = _FRAG_RE.match(linea.strip())
        if m:
            ultimo = int(m.group(1))
            out[ultimo] = m.group(2)
        elif ultimo is not None:
            out[ultimo] += " " + linea.strip()
        else:
            break
    return out


def _mes_txt(v: Any) -> Optional[tuple[str, str]]:
    """Intervalo (AAAA-MM, AAAA-MM) de un valor de fecha o de un texto (título, ref_id)."""
    if v is None:
        return None
    if isinstance(v, (int, float)) and 1900 <= int(v) <= 2100:
        return f"{int(v)}-01", f"{int(v)}-12"
    s = _norm(str(v))
    m = re.search(r"(?<!\d)((?:19|20)\d\d)[-_/.](0[1-9]|1[0-2])(?!\d)", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}", f"{m.group(1)}-{m.group(2)}"
    m = re.search(r"(?<![a-z])(" + "|".join(sorted(_MESES, key=len, reverse=True))
                  + r")\.?(?![a-z])[\s_\-]+(?:de(?:l)?[\s_\-]+)?((?:19|20)\d\d)(?!\d)", s)
    if m:
        mm = f"{m.group(2)}-{_MESES[m.group(1)]:02d}"
        return mm, mm
    m = (re.search(r"(?<![a-z0-9])[tq]([1-4])[\s_\-]*((?:19|20)\d\d)(?!\d)", s)
         or re.search(r"(?<!\d)((?:19|20)\d\d)[\s_\-]*[tq]([1-4])(?![a-z0-9])", s))
    if m:
        q, y = (m.group(1), m.group(2)) if len(m.group(1)) == 1 else (m.group(2), m.group(1))
        q = int(q)
        return f"{y}-{3 * q - 2:02d}", f"{y}-{3 * q:02d}"
    anios = sorted({int(a) for a in re.findall(r"(?<!\d)((?:19|20)\d\d)(?!\d)", s)})
    if anios:
        return f"{anios[0]}-01", f"{anios[-1]}-12"
    return None


def fecha_de_fuente(src: dict) -> Optional[dict]:
    """Fecha (intervalo AAAA-MM) de una fuente del informe, con el origen del dato; None si no tiene."""
    for a, b in CLAVES_FECHA_RANGO:
        ra, rb = _mes_txt(src.get(a)), _mes_txt(src.get(b))
        if ra and rb:
            return {"desde": ra[0], "hasta": rb[1], "origen": f"{a}/{b}"}
    for k in CLAVES_FECHA_PUNTO:
        r = _mes_txt(src.get(k))
        if r:
            return {"desde": r[0], "hasta": r[1], "origen": k}
    for k in ("title", "titulo", "ref_id"):
        r = _mes_txt(src.get(k))
        if r:
            return {"desde": r[0], "hasta": r[1], "origen": k}
    return None


def _mas_meses(aaaamm: str, n: int) -> str:
    y, m = int(aaaamm[:4]), int(aaaamm[5:7]) - 1 + n
    return f"{y + m // 12}-{m % 12 + 1:02d}"


def solapa(fecha: Optional[dict], periodo: dict, margen_meses: int = MARGEN_MESES) -> Optional[bool]:
    """¿El intervalo de la fuente corta [desde, hasta + margen]? None si la fuente no tiene fecha."""
    if not fecha:
        return None
    fin = _mas_meses(periodo["hasta"], margen_meses)
    return fecha["desde"] <= fin and fecha["hasta"] >= periodo["desde"]


def _oraciones(texto: str) -> list[str]:
    partes = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", texto or "") if p.strip()]
    out: list[str] = []
    for p in partes:  # una «oración» que es solo una cita se une a la anterior
        if out and re.fullmatch(r"(\[\d+(?:\s*,\s*\d+)*\]\s*[.;,]?\s*)+", p):
            out[-1] += " " + p
        else:
            out.append(p)
    return out


def citas_por_oracion(texto: str) -> list[dict]:
    """[{oracion, numeros}] por cada grupo de cita [n] / [n, m] del texto (en orden)."""
    out = []
    for o in _oraciones(texto):
        for g in _CITA_RE.findall(o):
            out.append({"oracion": o, "numeros": [int(x) for x in re.split(r"\s*,\s*", g)]})
    return out


def raices(texto: str) -> set[str]:
    sin_citas = _CITA_RE.sub(" ", _norm(texto))
    return {w[:6] for w in re.findall(r"[a-zñ]+", sin_citas) if len(w) >= 5 and w not in _STOP}


def soporte_lexico(oracion: str, fragmento: str) -> Optional[float]:
    r = raices(oracion)
    if not r:
        return None
    return len(r & raices(fragmento)) / len(r)


def _numeros_de(texto: str) -> list[tuple[str, float]]:
    import cifras

    return [("material", l.valor) for c in cifras.extraer_cifras(texto or "", incluir_excluidas=True)
            for l in c.lecturas]


def cifras_sin_respaldo(texto: str, material: str, relativa: float) -> list[str]:
    """Cifras de ``texto`` (sin años/días/duraciones) que no coinciden con ningún número de ``material``."""
    import cifras

    refs = _numeros_de(material)
    out = []
    for c in cifras.extraer_cifras(texto or ""):
        match, _ = cifras.mejor_coincidencia(c, refs, relativa)
        if match is None:
            out.append(c.texto)
    return out


def chequeos_deterministas(g: dict, item: dict, relativa: float, margen_meses: int = MARGEN_MESES) -> dict:
    """Chequeos de un informe generado ``g`` (registro de ``generar``) para la pregunta ``item``."""
    texto = g.get("respuesta") or ""
    contexto = g.get("contexto") or ""
    frags = fragmentos_documentales(contexto)
    fuentes = list(g.get("report_sources") or [])
    n_fuentes = max(len(frags), len(fuentes))
    material = f"{item['pregunta']}\n{contexto}"
    datos_sin_frag = contexto
    for t in frags.values():
        datos_sin_frag = datos_sin_frag.replace(t, " ")
    citas = citas_por_oracion(texto)
    detalle_citas = []
    for c in citas:
        validos = [n for n in c["numeros"] if n in frags or (not frags and 1 <= n <= n_fuentes)]
        invalidos = [n for n in c["numeros"] if n not in validos]
        frag_txt = " ".join(frags.get(n, "") for n in validos)
        sop = soporte_lexico(c["oracion"], frag_txt) if validos and frag_txt else None
        cif = cifras_sin_respaldo(_CITA_RE.sub(" ", c["oracion"]), frag_txt + "\n" + datos_sin_frag, relativa)
        verificada = bool(validos) and not invalidos and sop is not None and sop >= UMBRAL_SOPORTE and not cif
        detalle_citas.append({"numeros": c["numeros"], "invalidos": invalidos,
                              "soporte_lexico": None if sop is None else round(sop, 3),
                              "cifras_sin_respaldo": cif, "verificada": verificada,
                              "oracion": c["oracion"][:300]})
    citados = sorted({n for c in citas for n in c["numeros"]})
    por_fuente = []
    for i, s in enumerate(fuentes, start=1):
        n = int(s.get("n") or i)
        f = fecha_de_fuente(s)
        por_fuente.append({"n": n, "doc_type": s.get("doc_type"), "ref_id": s.get("ref_id"),
                           "fecha": f, "solapa_periodo": solapa(f, item["periodo"], margen_meses),
                           "citada": n in citados})
    fechadas = [f for f in por_fuente if f["fecha"]]
    fechadas_cit = [f for f in fechadas if f["citada"]]
    import cifras

    texto_sin_citas = _CITA_RE.sub(" ", texto)   # los [n] no son cifras
    no_resp = cifras_sin_respaldo(texto_sin_citas, material, relativa) if texto.strip() else []
    n_cifras = len(cifras.extraer_cifras(texto_sin_citas)) if texto.strip() else 0
    return {
        "n_fragmentos": len(frags), "n_fuentes": len(fuentes),
        "n_citas": len(citas), "n_citas_invalidas": sum(1 for d in detalle_citas if d["invalidos"]),
        "con_citas_validas": bool(citas) and all(not d["invalidos"] for d in detalle_citas),
        "n_citas_verificadas": sum(1 for d in detalle_citas if d["verificada"]),
        "tasa_citas_verificadas": (sum(1 for d in detalle_citas if d["verificada"]) / len(citas)) if citas else None,
        "n_fuentes_con_fecha": len(fechadas),
        "n_fuentes_fechadas_que_solapan": sum(1 for f in fechadas if f["solapa_periodo"]),
        "prop_fuentes_fechadas_que_solapan": (sum(1 for f in fechadas if f["solapa_periodo"]) / len(fechadas))
        if fechadas else None,
        "n_citadas_con_fecha": len(fechadas_cit),
        "n_citadas_fechadas_que_solapan": sum(1 for f in fechadas_cit if f["solapa_periodo"]),
        "n_cifras": n_cifras, "n_cifras_no_respaldadas": len(no_resp), "cifras_no_respaldadas": no_resp,
        "fuentes": por_fuente, "citas": detalle_citas,
    }


def agregar_chequeos(filas: list[dict]) -> dict:
    """Agregados descriptivos de los chequeos (sobre los informes no vacíos)."""
    from metrics import mean_ignoring_none

    n = len(filas)
    tot_citas = sum(f["n_citas"] for f in filas)
    tot_fech = sum(f["n_fuentes_con_fecha"] for f in filas)
    return {
        "n_informes": n,
        "prop_informes_con_citas_validas": (sum(f["con_citas_validas"] for f in filas) / n) if n else None,
        "citas_total": tot_citas,
        "citas_verificadas_total": sum(f["n_citas_verificadas"] for f in filas),
        "tasa_citas_verificadas_global": (sum(f["n_citas_verificadas"] for f in filas) / tot_citas) if tot_citas else None,
        "citas_invalidas_total": sum(f["n_citas_invalidas"] for f in filas),
        "fuentes_total": sum(f["n_fuentes"] for f in filas),
        "fuentes_con_fecha_total": tot_fech,
        "fuentes_fechadas_que_solapan_total": sum(f["n_fuentes_fechadas_que_solapan"] for f in filas),
        "prop_fuentes_fechadas_que_solapan_global": (sum(f["n_fuentes_fechadas_que_solapan"] for f in filas) / tot_fech)
        if tot_fech else None,
        "informes_con_fuente_fechada_que_solapa": sum(1 for f in filas if f["n_fuentes_fechadas_que_solapan"] > 0),
        "cifras_total": sum(f["n_cifras"] for f in filas),
        "cifras_no_respaldadas_total": sum(f["n_cifras_no_respaldadas"] for f in filas),
        "informes_con_cifras_no_respaldadas": sum(1 for f in filas if f["n_cifras_no_respaldadas"] > 0),
        "cifras_no_respaldadas_media": mean_ignoring_none(f["n_cifras_no_respaldadas"] for f in filas),
    }


# ---------------------------------------------------------------------------
# Generación + juez (maquinaria de informe_rag_dev.py)
# ---------------------------------------------------------------------------

def soporte_doc_sources() -> dict:
    """¿El backend medido referencia la bandera DOC_SOURCES? (búsqueda del nombre en backend/**/*.py)."""
    archivos = [str(p.relative_to(common.BACKEND_DIR)) for p in common.BACKEND_DIR.rglob("*.py")
                if "DOC_SOURCES" in p.read_text(encoding="utf-8", errors="ignore")]
    return {"soportado": bool(archivos), "archivos": sorted(archivos)}


def item_para_generar(it: dict) -> dict:
    return {"id": it["id"], "texto": it["pregunta"], "perfil": it["perfil"], "tipo": it["tema"]}


def item_para_juez(it: dict) -> dict:
    return {"id": it["id"], "texto": it["pregunta"], "perfil": it["perfil"],
            "respuesta_referencia": it["respuesta_referencia"]}


async def correr(items: list[dict], condicion: str, tracker: CostTracker, solo_generar: bool,
                 presupuesto: float) -> dict:
    import informe_rag_dev as ird
    import run_oe3
    import app.core.db as dbmod

    try:  # el ping de init_backend usó otro bucle de eventos
        await dbmod.engine.dispose()
    except Exception:  # noqa: BLE001
        pass
    import main  # noqa: F401
    ird.desactivar_escrituras()
    ird.instalar_caches_externas()
    cfg = load_config()
    seed = int(cfg["semilla"])
    gens: dict[str, dict] = {}
    for it in items:
        g = await ird.generar(item_para_generar(it), condicion)
        g["pregunta"] = g.pop("texto")
        g["tema"] = g.pop("tipo")
        g["periodo_esperado"] = it["periodo"]
        gens[it["id"]] = g
        print(f"  {condicion} {it['id']} kind={g['kind']} llm={g['used_llm']} fuentes={len(g.get('report_sources') or [])} "
              f"econ_cache={g['economista_desde_cache']} gasto={tracker.total_usd:.4f}", flush=True)

    system = run_oe3.construir_prompt_juez()
    by_id = {i["id"]: i for i in items}
    rec_juez = {i: {**g, "condicion": run_oe3.COND_INF} for i, g in gens.items()}
    tareas = sorted(i for i, g in gens.items() if (g["respuesta"] or "").strip())
    proy_in = sum(len(system) // 4 + 1 + len(run_oe3.mensaje_juez(item_para_juez(by_id[i]), rec_juez[i])) // 4 + 1
                  for i in tareas)
    proyeccion = tracker.cost(cfg["modelos"]["juez"], proy_in, 260 * len(tareas))
    print(f"  proyección juez: {len(tareas)} llamadas, ~{proy_in} tokens de entrada, ~{proyeccion:.4f} USD", flush=True)
    juicios: dict[str, dict] = {}
    juez_omitido = None
    if solo_generar:
        juez_omitido = "--solo-generar"
    elif tracker.total_usd + proyeccion > presupuesto:
        juez_omitido = (f"presupuesto: gasto {tracker.total_usd:.4f} + proyección {proyeccion:.4f} > "
                        f"{presupuesto:.4f} USD")
        print(f"  juez omitido ({juez_omitido})", flush=True)
    else:
        orden = list(tareas)
        random.Random(seed).shuffle(orden)
        cache_juez = ird._cache("juez")  # noqa: SLF001 — porque_juez
        for pos, iid in enumerate(orden, start=1):
            j = await run_oe3.juzgar(item_para_juez(by_id[iid]), rec_juez[iid], system, cache_juez)
            j["orden_evaluacion"] = pos
            juicios[iid] = j
            print(f"  juez {pos}/{len(orden)} {iid} cache={j.get('desde_cache')} gasto={tracker.total_usd:.4f}",
                  flush=True)
    scores = {i: {c: j["juicio"][c]["puntaje"] for c in run_oe3.CRITERIOS} for i, j in juicios.items() if j["evaluado"]}
    rel = float(cfg["tolerancias"]["cifras_relativa"])
    chequeos = {i: chequeos_deterministas(g, by_id[i], rel) for i, g in gens.items() if (g["respuesta"] or "").strip()}
    return {
        "condicion": condicion, "instancias": [i["id"] for i in items],
        "generaciones": list(gens.values()),
        "juicios": [{"id": i, **j} for i, j in juicios.items()],
        "puntajes": [{"id": i, **s} for i, s in sorted(scores.items())],
        "sin_respuesta": [i for i, g in gens.items() if not (g["respuesta"] or "").strip()],
        "chequeos": chequeos, "chequeos_agregados": agregar_chequeos(list(chequeos.values())),
        "proyeccion_juez_usd_lista": proyeccion, "juez_omitido": juez_omitido,
        "prompt_juez_sha256": hashlib.sha256(system.encode()).hexdigest(),
        "parametros_chequeos": {"umbral_soporte_lexico": UMBRAL_SOPORTE, "margen_meses": MARGEN_MESES,
                                "tolerancia_cifras_relativa": rel},
    }


def generar_cli(a: argparse.Namespace) -> int:
    manifiesto = verificar_congelado()
    items = cargar_items()
    if a.solo:
        pedidos = set(a.solo.split(","))
        items = [i for i in items if i["id"] in pedidos]
    if a.limite:
        items = items[: a.limite]
    soporte = soporte_doc_sources()
    if not soporte["soportado"] and not (a.solo_generar or a.forzar_sin_soporte):
        print("[PORQUE] El backend no referencia DOC_SOURCES: las condiciones A/B no se distinguen. Solo se permite "
              "--solo-generar (validación del script) o --forzar-sin-soporte.")
        return 3
    # Entorno del proceso ANTES de cargar el .env (dotenv no sobrescribe).
    os.environ["DOC_SOURCES"] = CONDICIONES[a.condicion]
    os.environ["PLAN_CACHE"] = "0"
    if a.web == "ddg":
        os.environ["WEB_CONTEXT_PROVIDER"] = "ddg"
        os.environ["WEB_CONTEXT_ENABLED"] = "true"
    else:
        os.environ["WEB_CONTEXT_ENABLED"] = "false"
    import informe_rag_dev as ird

    ird.PREFIJO = PREFIJO  # cachés porque_chat / porque_ddg / porque_bcrp / porque_juez y session_id
    estado = common.init_backend(db=True)
    if not estado.get("bd") or not estado.get("openai"):
        print(f"[PORQUE] Falta BD u OpenAI (bd={estado.get('bd')}, openai={estado.get('openai')}); no se ejecuta.")
        return 2
    cfg = load_config()
    corpus = common.corpus_fingerprint()
    tracker = CostTracker(budget_usd=a.presupuesto, prices=cfg["precios_usd_por_millon"])
    ird.instalar_interceptores(tracker, ird._cache("chat"))  # noqa: SLF001
    t0 = time.time()
    error = None
    try:
        res = asyncio.run(correr(items, a.condicion, tracker, a.solo_generar, a.presupuesto))
    except PresupuestoExcedido as exc:
        res, error = {}, f"PresupuestoExcedido: {exc}"
    prov = common.provenance(corpus=corpus, extra={
        "script": "run_porque.py", "conjunto": CONJUNTO, "conjunto_sha256": manifiesto["sha256"],
        "conjunto_estado": manifiesto["estado"], "subconjunto": [i["id"] for i in items] if (a.solo or a.limite) else None,
        "condicion": a.condicion, "etiqueta": a.etiqueta or a.condicion,
        "DOC_SOURCES": os.environ.get("DOC_SOURCES"), "doc_sources_en_backend": soporte,
        "ECONOMIST_REPORT_RAG": os.getenv("ECONOMIST_REPORT_RAG", "(no definido: activo por defecto)"),
        "PLAN_CACHE": os.environ.get("PLAN_CACHE"),
        "web_context": "ddg (resultados cacheados por consulta)" if a.web == "ddg" else "apagado",
        "modelo_generador_plataforma_env": os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        "versiones_modelo_devueltas_por_api": {k: sorted(x for x in v if x) for k, v in ird._VERSIONES.items()},  # noqa: SLF001
        "costo": tracker.summary(), "presupuesto_usd": a.presupuesto,
        "tokens_entrada_en_cache_openai": dict(ird._CACHE_TOKENS),  # noqa: SLF001
        "sha256_fuentes": {r: file_sha256(common.BACKEND_DIR / r) for r in (
            "main.py", "app/analysis/economist_analyst.py", "app/analysis/rag.py")},
        "ultimo_commit_backend_frontend": common._git("log", "-1", "--format=%H", "--", "backend", "frontend"),  # noqa: SLF001
        "rubric_sha256": file_sha256(eval_path("rubric.md")),
        "run_oe3_sha256": file_sha256(eval_path("run_oe3.py")),
        "informe_rag_dev_sha256": file_sha256(eval_path("informe_rag_dev.py")),
        "script_sha256": file_sha256(Path(__file__).resolve()),
        "solo_generar": a.solo_generar, "duracion_s": round(time.time() - t0, 1), "error": error,
        "comando": " ".join(sys.argv),
    })
    nombre = f"{CONJUNTO}_{a.etiqueta or a.condicion}" + ("_borrador" if a.solo_generar else "")
    paths = common.save_results(nombre, res, prov=prov, rows=res.get("puntajes") or None)
    if res:
        md = paths["json"].with_suffix(".md")
        md.write_text(markdown_corrida(json.loads(paths["json"].read_text(encoding="utf-8")), paths["json"].name),
                      encoding="utf-8")
        paths["md"] = md
    print(json.dumps({"costo": tracker.summary(), "archivos": {k: str(v) for k, v in paths.items()}, "error": error},
                     ensure_ascii=False, indent=2))
    return 1 if error else 0


# ---------------------------------------------------------------------------
# Comparación pareada A vs B
# ---------------------------------------------------------------------------

METRICAS_CHEQUEO = [  # (clave, nombre, tipo)
    ("con_citas_validas", "Informe con citas válidas", "binaria"),
    ("tasa_citas_verificadas", "Citas verificadas contra los fragmentos (tasa por informe)", "continua"),
    ("prop_fuentes_fechadas_que_solapan", "Fuentes fechadas que se solapan con el periodo (prop. por informe)", "continua"),
    ("n_fuentes_fechadas_que_solapan", "N.º de fuentes fechadas que se solapan con el periodo", "continua"),
    ("n_cifras_no_respaldadas", "Cifras no respaldadas por el material (n.º por informe)", "continua"),
]


def _wilcoxon_ic(diffs: list[float], reps: int, seed: int) -> dict:
    import run_oe3
    from scipy.stats import wilcoxon

    nz = [d for d in diffs if d != 0]
    w = (wilcoxon(diffs, zero_method="wilcox", alternative="two-sided") if nz else None)
    from metrics import mean_ignoring_none

    return {"n_pares": len(diffs), "diferencia_media": mean_ignoring_none(diffs),
            "ic95_bootstrap_diferencia": run_oe3._bootstrap_ci(diffs, reps, seed) if diffs else None,  # noqa: SLF001
            "p_wilcoxon": float(w.pvalue) if w is not None else None,
            "gana_B": sum(d > 0 for d in diffs), "empate": sum(d == 0 for d in diffs), "gana_A": sum(d < 0 for d in diffs)}


def comparar(ruta_a: Path, ruta_b: Path) -> dict:
    import run_detalle
    import run_oe3
    from metrics import mean_ignoring_none

    cfg = load_config()
    seed, reps = int(cfg["semilla"]), int(cfg["oe3"]["bootstrap_reps"])
    A = json.loads(Path(ruta_a).read_text(encoding="utf-8"))
    B = json.loads(Path(ruta_b).read_text(encoding="utf-8"))
    ra, rb = A["resultados"], B["resultados"]
    avisos = []
    if A["procedencia"].get("conjunto_sha256") != B["procedencia"].get("conjunto_sha256"):
        avisos.append("sha256 del conjunto distinto: la comparación no es válida.")
    if ra.get("prompt_juez_sha256") != rb.get("prompt_juez_sha256"):
        avisos.append("prompt del juez distinto entre corridas.")
    if (A["procedencia"]["git"].get("commit") != B["procedencia"]["git"].get("commit")):
        avisos.append("commits distintos: no es una ablación en el mismo commit.")
    # Juez: Wilcoxon + IC bootstrap de la diferencia pareada (B - A) y Holm entre los 4 criterios.
    scores: dict[tuple, dict] = {}
    for cond, R in (("A", ra), ("B", rb)):
        for p in R.get("puntajes") or []:
            s = {c: p[c] for c in run_oe3.CRITERIOS}
            s["promedio_4"] = sum(s.values()) / 4
            scores[(p["id"], cond)] = s
    ids = sorted({i for i, c in scores if c == "A"} & {i for i, c in scores if c == "B"})
    juez = {}
    for c in [*run_oe3.CRITERIOS, "promedio_4"]:
        r = run_oe3._comparar_un_criterio(scores, ids, "B", "A", c, reps, seed)  # noqa: SLF001
        r["media_B"], r["media_A"] = r.pop("media_A"), r.pop("media_B")
        r["gana_B"], r["gana_A"] = r.pop("gana_A"), r.pop("gana_B")
        r["nota_diferencia"] = "diferencia = B - A"
        juez[c] = r
    holm_j = run_detalle.holm({c: juez[c]["wilcoxon"].get("p_valor") for c in run_oe3.CRITERIOS})
    for c in run_oe3.CRITERIOS:
        juez[c]["p_holm"] = holm_j[c]
    # Chequeos deterministas pareados (informes presentes en ambas condiciones).
    ca, cb = ra.get("chequeos") or {}, rb.get("chequeos") or {}
    ids_ch = sorted(set(ca) & set(cb))
    det: dict[str, dict] = {}
    for k, nombre, tipo in METRICAS_CHEQUEO:
        pares = [(ca[i][k], cb[i][k]) for i in ids_ch if ca[i][k] is not None and cb[i][k] is not None]
        if tipo == "binaria":
            b = sum(1 for x, y in pares if x and not y)
            c_ = sum(1 for x, y in pares if not x and y)
            det[k] = {"nombre": nombre, "tipo": tipo, "n_pares": len(pares), "A": sum(1 for x, _ in pares if x),
                      "B": sum(1 for _, y in pares if y), "empeora_en_B": b, "mejora_en_B": c_,
                      "p": run_detalle.mcnemar_exacto(b, c_), "prueba": "McNemar exacto"}
        else:
            r = _wilcoxon_ic([float(y) - float(x) for x, y in pares], reps, seed)
            det[k] = {"nombre": nombre, "tipo": tipo, **r, "media_A": mean_ignoring_none(x for x, _ in pares),
                      "media_B": mean_ignoring_none(y for _, y in pares), "p": r["p_wilcoxon"],
                      "prueba": "Wilcoxon de rangos con signo (bilateral)"}
    holm_d = run_detalle.holm({k: det[k]["p"] for k in det})
    for k in det:
        det[k]["p_holm"] = holm_d[k]
    ga = {g["id"]: g for g in ra.get("generaciones") or []}
    gb = {g["id"]: g for g in rb.get("generaciones") or []}
    comunes = sorted(set(ga) & set(gb))
    return {
        "archivos": {"A": Path(ruta_a).name, "B": Path(ruta_b).name},
        "commits": {"A": A["procedencia"]["git"].get("commit_corto"), "B": B["procedencia"]["git"].get("commit_corto")},
        "DOC_SOURCES": {"A": A["procedencia"].get("DOC_SOURCES"), "B": B["procedencia"].get("DOC_SOURCES")},
        "avisos": avisos, "n_pares_juez": len(ids), "ids_juez": ids,
        "juez": juez, "metodo_juez": "Wilcoxon de rangos con signo (bilateral) e IC 95 % bootstrap (10 000 réplicas, "
                                     "semilla 42) de la diferencia pareada B - A; Holm entre los 4 criterios.",
        "chequeos_pareados": det, "n_pares_chequeos": len(ids_ch),
        "metodo_chequeos": "McNemar exacto (binarias) o Wilcoxon + IC bootstrap (continuas) sobre informes presentes "
                           "en ambas condiciones; Holm entre las métricas de chequeo.",
        "chequeos_agregados": {"A": ra.get("chequeos_agregados"), "B": rb.get("chequeos_agregados")},
        "entradas_identicas": {
            "n": len(comunes),
            "series_iguales": sum(ga[i].get("series_codes") == gb[i].get("series_codes") for i in comunes),
            "periodo_igual": sum((ga[i].get("date_from"), ga[i].get("date_to")) == (gb[i].get("date_from"), gb[i].get("date_to"))
                                 for i in comunes),
            "kind_igual": sum(ga[i].get("kind") == gb[i].get("kind") for i in comunes)},
        "sin_informe": {"A": ra.get("sin_respuesta"), "B": rb.get("sin_respuesta")},
        "longitud_palabras_media": {c: mean_ignoring_none(len((g.get("respuesta") or "").split()) for g in gs.values()
                                                          if (g.get("respuesta") or "").strip())
                                    for c, gs in (("A", ga), ("B", gb))},
        "costo": {"A": A["procedencia"].get("costo"), "B": B["procedencia"].get("costo")},
    }


def _f(v, d=2):
    return "—" if v is None else f"{v:.{d}f}"


def _pct(v):
    return "—" if v is None else f"{100 * v:.0f} %"


def markdown_corrida(doc: dict, nombre: str) -> str:
    r, p = doc["resultados"], doc["procedencia"]
    ag = r.get("chequeos_agregados") or {}
    L = [f"# Preguntas «por qué» — condición {r.get('condicion')} ({CONJUNTO})", "",
         f"Archivo: `results/{nombre}` · generado por `run_porque.py` (no editar a mano).", "",
         f"- Commit: `{p['git'].get('commit_corto')}`; DOC_SOURCES={p.get('DOC_SOURCES')} (soportado por el backend: "
         f"{(p.get('doc_sources_en_backend') or {}).get('soportado')}); ECONOMIST_REPORT_RAG={p.get('ECONOMIST_REPORT_RAG')}; "
         f"PLAN_CACHE={p.get('PLAN_CACHE')}; web: {p.get('web_context')}",
         f"- Conjunto sha256 `{p.get('conjunto_sha256')}`; preguntas: {len(r.get('instancias') or [])}; sin informe: "
         f"{len(r.get('sin_respuesta') or [])}; juez: {r.get('juez_omitido') or 'ejecutado'}",
         f"- Gasto estimado: {(p.get('costo') or {}).get('gasto_estimado_usd')} USD (presupuesto {p.get('presupuesto_usd')})",
         "", "## Chequeos deterministas", "", "| Indicador | Valor |", "|---|---|",
         f"| Informes con citas válidas | {_pct(ag.get('prop_informes_con_citas_validas'))} (n={ag.get('n_informes')}) |",
         f"| Citas verificadas / total | {ag.get('citas_verificadas_total')}/{ag.get('citas_total')} "
         f"({_pct(ag.get('tasa_citas_verificadas_global'))}) |",
         f"| Fuentes con fecha / total | {ag.get('fuentes_con_fecha_total')}/{ag.get('fuentes_total')} |",
         f"| Fuentes fechadas que se solapan con el periodo | {ag.get('fuentes_fechadas_que_solapan_total')} "
         f"({_pct(ag.get('prop_fuentes_fechadas_que_solapan_global'))}) |",
         f"| Cifras no respaldadas / cifras | {ag.get('cifras_no_respaldadas_total')}/{ag.get('cifras_total')} |", ""]
    if r.get("puntajes"):
        from metrics import mean_ignoring_none
        import run_oe3

        L += ["## Juez (medias 1–5)", "", "| Criterio | Media | n |", "|---|---|---|"]
        for c in run_oe3.CRITERIOS:
            vals = [x[c] for x in r["puntajes"]]
            L.append(f"| {c} | {_f(mean_ignoring_none(vals))} | {len(vals)} |")
        L.append("")
    return "\n".join(L)


def markdown_comparacion(res: dict) -> str:
    L = [f"# Preguntas «por qué» — A (DOC_SOURCES={res['DOC_SOURCES']['A']}) vs. B (DOC_SOURCES={res['DOC_SOURCES']['B']})",
         "", f"- Archivos: `{res['archivos']['A']}` (commit {res['commits']['A']}) y `{res['archivos']['B']}` "
         f"(commit {res['commits']['B']}).", f"- {res['metodo_juez']}", f"- {res['metodo_chequeos']}"]
    for a in res["avisos"]:
        L.append(f"- AVISO: {a}")
    e = res["entradas_identicas"]
    L += [f"- Entradas idénticas entre condiciones: series {e['series_iguales']}/{e['n']}, periodo "
          f"{e['periodo_igual']}/{e['n']}, tipo de respuesta {e['kind_igual']}/{e['n']}.", "",
          f"## Juez (n = {res['n_pares_juez']} pares)", "",
          "| Criterio | A | B | B − A | IC 95 % | Wilcoxon p | p Holm | gana B / empate / gana A |",
          "|---|---|---|---|---|---|---|---|"]
    for c, r in res["juez"].items():
        ic = r.get("ic95_bootstrap_diferencia") or [None, None]
        L.append(f"| {c} | {_f(r['media_A'])} | {_f(r['media_B'])} | {_f(r['diferencia_media'])} | "
                 f"[{_f(ic[0])}, {_f(ic[1])}] | {_f(r['wilcoxon'].get('p_valor'), 3)} | {_f(r.get('p_holm'), 3)} | "
                 f"{r['gana_B']} / {r['empate']} / {r['gana_A']} |")
    L += ["", f"## Chequeos deterministas (n = {res['n_pares_chequeos']} pares)", "",
          "| Métrica | A | B | Diferencia / discordantes | p | p Holm |", "|---|---|---|---|---|---|"]
    for k, d in res["chequeos_pareados"].items():
        if d["tipo"] == "binaria":
            L.append(f"| {d['nombre']} | {d['A']}/{d['n_pares']} | {d['B']}/{d['n_pares']} | "
                     f"mejora {d['mejora_en_B']} · empeora {d['empeora_en_B']} | {_f(d['p'], 3)} | {_f(d['p_holm'], 3)} |")
        else:
            ic = d.get("ic95_bootstrap_diferencia") or [None, None]
            L.append(f"| {d['nombre']} | {_f(d['media_A'])} | {_f(d['media_B'])} | {_f(d['diferencia_media'])} "
                     f"[{_f(ic[0])}, {_f(ic[1])}] (n={d['n_pares']}) | {_f(d['p'], 3)} | {_f(d['p_holm'], 3)} |")
    L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validar")
    v.add_argument("--congelar", action="store_true")
    g = sub.add_parser("generar")
    g.add_argument("--condicion", choices=sorted(CONDICIONES), required=True)
    g.add_argument("--etiqueta", default=None, help="nombre de la corrida (por defecto la condición)")
    g.add_argument("--presupuesto", type=float, default=0.60, help="tope de gasto estimado en USD (aborta al superarlo)")
    g.add_argument("--solo", default=None, help="ids separados por comas")
    g.add_argument("--limite", type=int, default=None, help="primeras N preguntas")
    g.add_argument("--solo-generar", action="store_true", help="genera y proyecta el costo del juez sin juzgar")
    g.add_argument("--web", choices=["ddg", "off"], default="ddg")
    g.add_argument("--forzar-sin-soporte", action="store_true",
                   help="corre aunque el backend no referencie DOC_SOURCES (A y B serían idénticas)")
    c = sub.add_parser("comparar")
    c.add_argument("a", type=Path)
    c.add_argument("b", type=Path)
    ch = sub.add_parser("chequear", help="recalcula los chequeos deterministas de una corrida (sin LLM)")
    ch.add_argument("archivo", type=Path)
    a = ap.parse_args()

    if a.cmd == "validar":
        inf = validar(cargar_items())
        print(json.dumps(inf, ensure_ascii=False, indent=1))
        if inf["errores"]:
            print(f"[PORQUE] {len(inf['errores'])} errores: NO se congela.")
            return 1
        if a.congelar:
            _, manifest = rutas()
            if manifest.exists():
                prev = json.loads(manifest.read_text(encoding="utf-8"))
                import validar_detalle as vd

                if prev.get("sha256") != vd.sha256_canonico(rutas()[0]):
                    print("[PORQUE] Ya existe un manifiesto con otro sha256: cree porque_v2 si cambian las etiquetas.")
                    return 2
                print(f"[PORQUE] ya congelado (sha256={prev['sha256']}).")
                return 0
            m = congelar(inf)
            print(f"[PORQUE] congelado sha256={m['sha256']}")
        return 0
    if a.cmd == "generar":
        return generar_cli(a)
    if a.cmd == "comparar":
        res = comparar(a.a.resolve(), a.b.resolve())
        prov = common.provenance(corpus={"nota": "comparación offline; ver la procedencia de cada corrida"},
                                 extra={"script": "run_porque.py", "fase": "comparar", "conjunto": CONJUNTO})
        paths = common.save_results(f"{CONJUNTO}_comparacion", res, prov=prov)
        md = paths["json"].with_suffix(".md")
        md.write_text(markdown_comparacion(res), encoding="utf-8")
        print(json.dumps({"archivos": [str(paths["json"]), str(md)]}, ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "chequear":
        doc = json.loads(a.archivo.read_text(encoding="utf-8"))
        items = {i["id"]: i for i in cargar_items()}
        rel = float(load_config()["tolerancias"]["cifras_relativa"])
        filas = {g["id"]: chequeos_deterministas(g, items[g["id"]], rel)
                 for g in doc["resultados"].get("generaciones") or [] if (g.get("respuesta") or "").strip()}
        print(json.dumps(agregar_chequeos(list(filas.values())), ensure_ascii=False, indent=1))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
