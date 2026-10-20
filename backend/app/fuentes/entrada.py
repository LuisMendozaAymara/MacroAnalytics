"""Carpeta de entrada: documentos oficiales que no se pueden descargar solos.

El BCRP bloquea la descarga automática (protección anti-bots), así que sus Reportes de
Inflación y notas del Programa Monetario se descargan A MANO con el navegador y se dejan
en ``backend/data/fuentes/entrada/`` (o ``DOC_INBOX_DIR``). Desde ahí todo es automático:
la misma ingesta (programada, ``POST /admin/fuentes/actualizar`` o el script) revisa la
carpeta en cada ejecución.

Por cada archivo:
1. Tamaño (``max_mb``), cabecera ``%PDF-`` y lectura con pypdf; sha256 del contenido:
   un archivo ya indexado (aunque tenga otro nombre) es un duplicado y no se re-embebe.
2. Tipo (reporte_inflacion, programa_monetario, glosario, inei_tecnico u «otro»), título,
   fecha de publicación y período analizado se detectan en el TEXTO de las primeras
   páginas con las reglas de ``data/fuentes_documentos.json`` → ``entrada``. El nombre
   del archivo no se usa para nada (no es confiable). Un ``<archivo>.json`` opcional con
   ``tipo``, ``titulo``, ``periodo``, ``publicado`` y ``url_oficial`` manda sobre la
   detección; la URL solo se acepta si es https de un dominio permitido.
3. Texto saneado contra instrucciones incrustadas, fragmentado, embebido dentro del tope
   ``DOC_INGEST_MAX_USD`` e indexado en ``rag_fuentes``.
4. Éxito o duplicado → ``procesados/``; error → ``rechazados/`` con ``<archivo>.error.txt``.
   Si no alcanza el presupuesto, el archivo se queda en la carpeta para la próxima vez.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.fuentes import texto as T
from app.paths import DATA_DIR

FUENTE_ID = "entrada"
_SUBDIRS = ("procesados", "rechazados")
# Descargas a medio terminar del navegador: se dejan para la próxima ejecución.
_EN_DESCARGA = (".crdownload", ".part", ".partial", ".download", ".tmp")
_PERIODO_RE = re.compile(r"^(\d{4}-\d{2})(?:\s*(?:/|a|-{2}|–)\s*(\d{4}-\d{2}))?$")
_FECHA_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

README = """\
CARPETA DE ENTRADA DE DOCUMENTOS OFICIALES (MacroAnalytics)
============================================================

Deje aquí los PDF oficiales que el sistema no puede descargar solo, por ejemplo:
  - BCRP: Reporte de Inflación (trimestral) y notas informativas del Programa
    Monetario (mensuales). El sitio del BCRP bloquea la descarga automática, así que
    se descargan a mano con el navegador desde www.bcrp.gob.pe.
  - Cualquier otro informe oficial en PDF (INEI, MEF...) que quiera citar en los informes.

Qué pasa después (automático):
  - En la próxima ingesta (semanal, o con «Actualizar ahora» en el panel de
    administración, o con  python -m scripts.ingestar_fuentes) cada PDF se valida,
    se clasifica por su TEXTO (no por el nombre del archivo), se fragmenta y se indexa.
  - Si todo sale bien, el PDF pasa a  procesados/ .
  - Si hay un problema (no es PDF, está dañado o protegido, es un escaneo sin texto,
    supera el tamaño máximo), pasa a  rechazados/  junto con un archivo .error.txt que
    explica el motivo. Corrija y vuelva a dejarlo aquí.
  - Si se agotó el presupuesto de embeddings de esa ejecución, el PDF se queda aquí y
    se procesa en la siguiente.
  - Un PDF idéntico a otro ya indexado (aunque tenga otro nombre) no se vuelve a procesar.

Metadatos opcionales: junto a «informe.pdf» puede dejar «informe.pdf.json» (o
«informe.json») para fijar lo que la detección no acierte, por ejemplo:

  {
    "tipo": "reporte_inflacion",
    "titulo": "Reporte de Inflación junio 2026",
    "periodo": "2026-03/2026-06",
    "publicado": "2026-06-20",
    "url_oficial": "https://www.bcrp.gob.pe/docs/Publicaciones/Reporte-Inflacion/2026/junio/reporte-de-inflacion-junio-2026.pdf"
  }

  tipo: reporte_inflacion | programa_monetario | glosario | inei_tecnico | otro
  periodo: mes analizado «AAAA-MM» o rango «AAAA-MM/AAAA-MM»
  url_oficial: solo https de bcrp.gob.pe, inei.gob.pe o gob.pe (se muestra como enlace
  en las fuentes del informe; sin ella se muestran título, fecha y página sin enlace).

Este archivo (README.txt) no se procesa. Los PDF de esta carpeta no se suben a git.
"""


class Rechazo(Exception):
    """El archivo no se puede indexar; el mensaje va al .error.txt."""


def directorio_entrada() -> Path:
    raw = os.getenv("DOC_INBOX_DIR", "").strip()
    return Path(raw) if raw else DATA_DIR / "fuentes" / "entrada"


def asegurar_directorio(base: Optional[Path] = None) -> Path:
    base = base or directorio_entrada()
    for sub in ("", *_SUBDIRS):
        (base / sub).mkdir(parents=True, exist_ok=True)
    readme = base / "README.txt"
    if not readme.exists():
        readme.write_text(README, encoding="utf-8")
    return base


def _es_sidecar_o_auxiliar(p: Path) -> bool:
    n = p.name.lower()
    return n == "readme.txt" or n.endswith(".json") or n.endswith(".error.txt") or n.startswith(".")


def pendientes(base: Optional[Path] = None) -> list[Path]:
    """Archivos por procesar (no README, sidecars, ocultos, enlaces ni descargas a medias)."""
    base = base or directorio_entrada()
    if not base.is_dir():
        return []
    out = [
        p for p in base.iterdir()
        if p.is_file() and not p.is_symlink() and not _es_sidecar_o_auxiliar(p)
        and not p.name.lower().endswith(_EN_DESCARGA)
    ]
    return sorted(out, key=lambda p: (p.stat().st_mtime, p.name))


def _sidecar_de(p: Path) -> Optional[Path]:
    for cand in (p.with_name(p.name + ".json"), p.with_suffix(".json")):
        if cand != p and cand.is_file() and not cand.is_symlink():
            return cand
    return None


# ---------------------------------------------------------------------------
# Metadatos: sidecar y detección por el texto
# ---------------------------------------------------------------------------

def leer_sidecar(path: Path, cfg: dict) -> dict:
    """Metadatos explícitos validados. Lanza ``Rechazo`` si el JSON o un campo es inválido."""
    from app.fuentes.descubrimiento import dominio_permitido

    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise Rechazo(f"metadatos {path.name} ilegibles: {type(exc).__name__}: {exc}")
    if not isinstance(data, dict):
        raise Rechazo(f"metadatos {path.name}: se esperaba un objeto JSON")
    tipos = {t["doc_type"] for t in (cfg.get("entrada") or {}).get("tipos", [])} | {"otro"}
    out: dict = {}
    if data.get("tipo") is not None:
        if data["tipo"] not in tipos:
            raise Rechazo(f"metadatos: tipo «{data['tipo']}» no válido (use {', '.join(sorted(tipos))})")
        out["tipo"] = data["tipo"]
    if data.get("titulo") is not None:
        titulo = T.sanear(str(data["titulo"]))[0][:300].strip()
        if not titulo or titulo == T.OMITIDO:
            raise Rechazo("metadatos: título vacío o no válido")
        out["titulo"] = titulo
    if data.get("periodo") is not None:
        m = _PERIODO_RE.match(str(data["periodo"]).strip())
        if not m or not 1 <= int(m.group(1)[5:7]) <= 12 or (m.group(2) and not 1 <= int(m.group(2)[5:7]) <= 12):
            raise Rechazo("metadatos: periodo debe ser «AAAA-MM» o «AAAA-MM/AAAA-MM»")
        ini, fin = m.group(1), m.group(2) or m.group(1)
        out["periodo"] = (min(ini, fin), max(ini, fin))
    if data.get("publicado") is not None:
        if not _FECHA_RE.match(str(data["publicado"])):
            raise Rechazo("metadatos: publicado debe ser «AAAA-MM-DD»")
        out["publicado"] = str(data["publicado"])
    if data.get("url_oficial"):
        url = str(data["url_oficial"]).strip()
        if not dominio_permitido(url, cfg.get("dominios_permitidos", [])):
            raise Rechazo("metadatos: url_oficial debe ser https de un dominio oficial permitido")
        out["url_oficial"] = url
    return out


def _norm(text: str) -> str:
    return T._sin_tildes(text or "").lower()


def clasificar(texto: str, cfg: dict) -> dict:
    """Tipo según los patrones de cada tipo en el texto: cada coincidencia suma el ``peso``
    del patrón (1 si es una cadena). Gana el de más puntos (empate: el primero); por
    debajo de ``min_coincidencias``, «otro»."""
    entrada = cfg.get("entrada") or {}
    blob = _norm(texto)
    best, best_n = None, 0
    for tipo in entrada.get("tipos", []):
        n = 0.0
        for pat in tipo.get("patrones", []):
            regex, peso = (pat, 1.0) if isinstance(pat, str) else (pat["re"], float(pat.get("peso", 1)))
            n += peso * len(re.findall(_norm(regex), blob))
        if n > best_n:
            best, best_n = tipo, n
    if best is None or best_n < int(entrada.get("min_coincidencias", 1)):
        return dict(entrada.get("otro") or {"doc_type": "otro", "fuente": "Documento (descarga manual)",
                                            "nombre": "Documento oficial (descarga manual)"})
    return dict(best)


def _primera_linea_util(texto: str) -> str:
    for line in (texto or "").splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if len(line) >= 12 and len(re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}", line)) >= 2:
            return line[:160]
    return ""


def detectar_titulo(texto: str, tipo: dict) -> str:
    """Título: lo que coincide con la regla ``titulo`` del tipo (tal como aparece en el
    texto), o la primera línea con palabras de la portada."""
    if tipo.get("titulo"):
        plano = re.sub(r"\s+", " ", texto or "")
        # Normalización carácter a carácter (mismo largo) para recortar el original.
        mismo_largo = "".join((lambda n: n if len(n) == 1 else c.lower())(_norm(c)) for c in plano)
        m = re.search(_norm(tipo["titulo"]), mismo_largo)
        if m:
            frag = plano[m.start():m.end()].strip(" :.-")
            return frag[:1].upper() + frag[1:160]
    return _primera_linea_util(texto)


# ---------------------------------------------------------------------------
# Procesamiento
# ---------------------------------------------------------------------------

def _leer_pdf(path: Path) -> list[str]:
    """Texto por página; ``Rechazo`` si el PDF está dañado o protegido."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            try:
                ok = reader.decrypt("")
            except Exception:
                ok = 0
            if not ok:
                raise Rechazo("PDF protegido con contraseña")
        pages = []
        for page in reader.pages:
            try:
                pages.append(page.extract_text() or "")
            except Exception:
                pages.append("")
        return pages
    except Rechazo:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as exc:
        raise Rechazo(f"PDF ilegible o dañado ({type(exc).__name__}: {str(exc)[:200]})")


def _destino_libre(carpeta: Path, nombre: str, sha: str) -> Path:
    dest = carpeta / nombre
    if dest.exists():
        dest = carpeta / f"{sha[:8]}-{nombre}"
    return dest


def _mover(p: Path, carpeta: Path, sha: str) -> Path:
    dest = _destino_libre(carpeta, p.name, sha or "sinhash")
    shutil.move(str(p), str(dest))
    side = _sidecar_de(p)
    if side is not None:
        shutil.move(str(side), str(_destino_libre(carpeta, side.name, sha or "sinhash")))
    return dest


def _rechazar(p: Path, base: Path, motivo: str, sha: str) -> None:
    dest = _mover(p, base / "rechazados", sha)
    dest.with_name(dest.name + ".error.txt").write_text(
        f"Motivo: {motivo}\n"
        f"Archivo: {p.name}\n"
        f"sha256: {sha or '-'}\n"
        f"Fecha: {datetime.now(timezone.utc).replace(microsecond=0).isoformat()}\n"
        "Qué hacer: corrija el problema y vuelva a dejar el archivo en la carpeta de entrada.\n",
        encoding="utf-8",
    )


async def procesar_entrada(run, cfg: dict, indexados: dict[str, str], previos: dict[str, dict]) -> bool:
    """Procesa la carpeta de entrada dentro de una ejecución de la ingesta.

    ``indexados``: ``{doc_id: sha256}`` ya en ``rag_fuentes`` (se actualiza);
    ``previos``: entradas del manifiesto por página (se actualiza). Devuelve True si se
    indexó algo nuevo.
    """
    from app.fuentes.ingesta import DocumentoFuente, _ahora, embeber_e_indexar, procesar_paginas

    entrada_cfg = cfg.get("entrada") or {}
    base = asegurar_directorio()
    max_bytes = int(float(os.getenv("DOC_INBOX_MAX_MB", entrada_cfg.get("max_mb", 50))) * 1024 * 1024)
    n_det = int(entrada_cfg.get("paginas_deteccion", 3))
    informe = {"directorio": str(base), "procesados": [], "duplicados": [], "rechazados": [], "pendientes": []}
    run.entrada = informe
    shas_indexados = set(indexados.values())
    cambios = False

    for p in pendientes(base):
        sha = ""
        try:
            size = p.stat().st_size
            if size > max_bytes:
                raise Rechazo(f"archivo de {size / 2**20:.1f} MB: supera el máximo de {max_bytes // 2**20} MB")
            if size == 0:
                raise Rechazo("archivo vacío")
            data = p.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            doc_id = f"{FUENTE_ID}:{sha[:16]}"
            if sha in shas_indexados or doc_id in indexados:
                _mover(p, base / "procesados", sha)
                informe["duplicados"].append({"archivo": p.name, "sha256": sha[:16]})
                continue
            if not data.startswith(b"%PDF-"):
                raise Rechazo("no es un PDF (el contenido no empieza con %PDF-)")
            sidecar_path = _sidecar_de(p)
            meta = leer_sidecar(sidecar_path, cfg) if sidecar_path else {}

            raw = await asyncio.to_thread(_leer_pdf, p)
            deteccion = "\n".join(raw[:n_det])
            if not re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}", "".join(raw)):
                raise Rechazo("PDF sin texto extraíble (¿escaneado como imagen?); se necesita un PDF con texto")
            proc = await asyncio.to_thread(procesar_paginas, raw, cfg.get("lineas_descartar", []))
            if not proc.fragmentos:
                raise Rechazo("PDF sin texto útil tras la limpieza (¿solo cuadros o imágenes?)")

            tipos = {t["doc_type"]: t for t in entrada_cfg.get("tipos", [])}
            tipo = dict(tipos.get(meta["tipo"]) or entrada_cfg.get("otro") or {}) if meta.get("tipo") \
                else clasificar(deteccion, cfg)
            tipo.setdefault("doc_type", meta.get("tipo", "otro"))
            titulo = meta.get("titulo") or T.sanear(detectar_titulo(deteccion, tipo))[0] or tipo.get("nombre", "")
            publicado = meta.get("publicado") or T.fecha_es(deteccion[:6000])
            if meta.get("periodo"):
                ps, pe = meta["periodo"]
            else:
                cuerpo = " ".join(f.texto for f in proc.fragmentos[:3])
                ventana = int(tipo.get("ventana_meses", 0))
                ps = pe = None
                if tipo.get("periodo_desde") == "cuerpo":
                    ps, pe = T.periodo_cubierto([], cuerpo=cuerpo, ventana_meses=ventana)
                if pe is None:
                    ps, pe = T.periodo_cubierto([titulo], cuerpo=cuerpo, publicado=publicado, ventana_meses=ventana)
            if tipo.get("doc_type") == "glosario" and not meta.get("periodo"):
                ps = pe = None

            doc = DocumentoFuente(
                doc_id=doc_id, fuente_id=FUENTE_ID, doc_type=tipo["doc_type"],
                fuente=tipo.get("fuente", "Documento (descarga manual)"),
                serie=tipo.get("nombre", "Documento oficial (descarga manual)"),
                titulo=titulo, url=meta.get("url_oficial", ""), pagina=f"{FUENTE_ID}:{sha}",
                publicado=publicado, periodo_inicio=ps, periodo_fin=pe, sha256=sha, bytes=size,
                paginas=proc.paginas, omitidos=proc.omitidos,
            )
            await embeber_e_indexar(doc, proc.fragmentos, run)
            if doc.estado != "indexado":  # sin presupuesto: se queda para la próxima
                informe["pendientes"].append({"archivo": p.name, "motivo": "tope de costo de la ejecución"})
                continue
            dest = _mover(p, base / "procesados", sha)
            doc.archivo = str(dest)
            previos[doc.pagina] = asdict(doc)
            indexados[doc_id] = sha
            shas_indexados.add(sha)
            cambios = True
            informe["procesados"].append({
                "archivo": p.name, "doc_type": doc.doc_type, "titulo": doc.titulo,
                "periodo": doc.periodo_fin, "fragmentos": doc.fragmentos, "metadatos": bool(meta),
            })
        except Rechazo as exc:
            try:
                _rechazar(p, base, str(exc), sha)
            except OSError as move_exc:
                run.errores.append(f"entrada: {p.name}: no se pudo mover a rechazados ({move_exc})")
            informe["rechazados"].append({"archivo": p.name, "motivo": str(exc)})
        except Exception as exc:  # fallo transitorio (BD, red): se reintenta la próxima vez
            run.errores.append(f"entrada: {p.name}: {type(exc).__name__}: {exc}")
            informe["pendientes"].append({"archivo": p.name, "motivo": f"error transitorio: {type(exc).__name__}"})
    informe["revisado"] = _ahora()
    return cambios


def estado_entrada(ultima: dict) -> dict:
    """Estado de la carpeta para el panel: pendientes ahora, rechazados (con motivo) y lo
    procesado en la última ejecución."""
    base = directorio_entrada()
    rechazados = []
    rdir = base / "rechazados"
    if rdir.is_dir():
        for err in sorted(rdir.glob("*.error.txt"), key=lambda q: q.stat().st_mtime, reverse=True)[:50]:
            try:
                first = err.read_text(encoding="utf-8").splitlines()[0]
            except (OSError, IndexError):
                first = ""
            rechazados.append({"archivo": err.name[: -len(".error.txt")], "motivo": first.removeprefix("Motivo: ")})
    return {
        "directorio": str(base),
        "pendientes": [p.name for p in pendientes(base)][:100],
        "rechazados": rechazados,
        "procesados_ultima": (ultima or {}).get("procesados", []),
        "duplicados_ultima": (ultima or {}).get("duplicados", []),
        "rechazados_ultima": (ultima or {}).get("rechazados", []),
        "pendientes_ultima": (ultima or {}).get("pendientes", []),
        "max_mb": float(os.getenv("DOC_INBOX_MAX_MB", "50")),
    }
