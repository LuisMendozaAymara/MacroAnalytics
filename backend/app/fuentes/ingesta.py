"""Ingesta automática de documentos oficiales: descubrir → descargar → fragmentar → embeber.

Incremental e idempotente: un documento se identifica por su URL (página de detalle o
archivo, sin parámetros) y su contenido por el sha256 del archivo. Si la URL ya está
indexada con el mismo sha256 no se vuelve a descargar ni a embeber; si el archivo
cambió, sus fragmentos se reemplazan. Cada ejecución tiene un tope de costo de embeddings
(``DOC_INGEST_MAX_USD``); lo que no alcance queda pendiente para la siguiente.

La misma tarea la usan el programador en segundo plano (``DOC_INGEST_INTERVAL_HOURS``),
el endpoint de administración y ``scripts/ingestar_fuentes.py``. Un candado de proceso
y otro de archivo impiden dos ejecuciones simultáneas (también entre la API y el CLI).
Nada de esto bloquea las consultas: la red y la BD son asíncronas y el PDF se procesa en
un hilo.

Archivos (``backend/data``):
- ``fuentes/``: PDF/HTML descargados y ``estado.json`` (fuera de git).
- ``fuentes_manifest.json``: url, título, fechas, sha256, tamaño y páginas de cada
  documento (se versiona: deja constancia de qué se indexó).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from app.core.runtime_log import debug, warn
from app.fuentes import DOC_TYPES_EXTERNOS
from app.fuentes import texto as T
from app.fuentes.descubrimiento import (
    Candidato,
    ClienteFuentes,
    DominioNoPermitido,
    SitioBloqueado,
    analizar_detalle,
    cargar_config,
    descubrir_en_listado,
    fecha_desde_url,
    sin_query,
)
from app.paths import DATA_DIR

RAW_DIR = DATA_DIR / "fuentes"
MANIFEST_PATH = DATA_DIR / "fuentes_manifest.json"
ESTADO_PATH = RAW_DIR / "estado.json"
LOCK_PATH = RAW_DIR / ".ingesta.lock"


_LOCK_STALE_S = 6 * 3600
_EMBED_BATCH = 128


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def max_usd_por_ejecucion() -> float:
    """Tope de costo de embeddings por ejecución (``DOC_INGEST_MAX_USD``, 0,10 USD)."""
    return _env_float("DOC_INGEST_MAX_USD", 0.10)


def intervalo_horas() -> float:
    """Cada cuántas horas corre la ingesta programada (``DOC_INGEST_INTERVAL_HOURS``,
    168 = semanal; 0 la desactiva)."""
    return _env_float("DOC_INGEST_INTERVAL_HOURS", 168.0)


def usd_por_millon_tokens() -> float:
    """Precio de text-embedding-3-small (USD por millón de tokens)."""
    return _env_float("EMBED_USD_PER_MTOK", 0.02)


# ---------------------------------------------------------------------------
# Manifiesto y estado
# ---------------------------------------------------------------------------

@dataclass
class DocumentoFuente:
    """Entrada del manifiesto: un documento oficial y cómo quedó indexado."""

    doc_id: str
    fuente_id: str
    doc_type: str
    fuente: str
    serie: str
    titulo: str
    url: str  # archivo (PDF/HTML) tal como se descargó
    pagina: str  # página de detalle o la misma URL si el enlace era directo
    publicado: Optional[str] = None
    periodo_inicio: Optional[str] = None
    periodo_fin: Optional[str] = None
    sha256: Optional[str] = None
    bytes: int = 0
    paginas: int = 0
    fragmentos: int = 0
    tokens: int = 0
    omitidos: int = 0  # oraciones neutralizadas por el saneamiento
    estado: str = "descubierto"  # indexado | sin_texto | pendiente_presupuesto | antiguo | error
    error: Optional[str] = None
    archivo: Optional[str] = None
    indexado_en: Optional[str] = None


def _ahora() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def cargar_manifest(path: Path | None = None) -> dict:
    p = path or MANIFEST_PATH
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("documentos"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"version": 1, "actualizado": None, "documentos": [], "fuentes": {}}


def _contenido_estable(manifest: dict) -> str:
    """Manifiesto sin marcas de tiempo de revisión: lo que justifica reescribir el archivo."""
    fuentes = {
        k: {kk: vv for kk, vv in (v or {}).items() if kk != "revisado"}
        for k, v in (manifest.get("fuentes") or {}).items()
    }
    return json.dumps([manifest.get("documentos") or [], fuentes], ensure_ascii=False, sort_keys=True)


def guardar_manifest(manifest: dict, path: Path | None = None) -> None:
    p = path or MANIFEST_PATH
    manifest["documentos"].sort(key=lambda d: (d.get("fuente_id", ""), d.get("publicado") or "", d.get("pagina", "")))
    # El manifiesto está versionado: una revisión sin documentos ni estados nuevos no lo
    # reescribe (solo cambiaría marcas de tiempo y ensuciaría el repositorio en cada ciclo).
    if p.exists() and _contenido_estable(cargar_manifest(p)) == _contenido_estable(manifest):
        return
    manifest["actualizado"] = _ahora()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(p)


_ESTADO: dict[str, Any] = {"en_curso": False, "ultima": None, "proxima": None, "inicio_actual": None}


def _guardar_estado() -> None:
    try:
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        ESTADO_PATH.write_text(
            json.dumps({"ultima": _ESTADO.get("ultima")}, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    except OSError as exc:
        warn(f"Fuentes: no se pudo guardar el estado ({exc}).")


def _cargar_estado() -> None:
    if _ESTADO.get("ultima") is not None:
        return
    try:
        _ESTADO["ultima"] = json.loads(ESTADO_PATH.read_text(encoding="utf-8")).get("ultima")
    except (OSError, ValueError):
        pass


def estado_publico() -> dict:
    """Cuerpo de ``GET /admin/fuentes/estado``: última ejecución, en curso y próxima."""
    _cargar_estado()
    manifest = cargar_manifest()
    docs = manifest.get("documentos", [])
    por_estado: dict[str, int] = {}
    for d in docs:
        por_estado[d.get("estado", "?")] = por_estado.get(d.get("estado", "?"), 0) + 1
    return {
        "en_curso": bool(_ESTADO.get("en_curso")),
        "inicio_actual": _ESTADO.get("inicio_actual"),
        "ultima": _ESTADO.get("ultima"),
        "proxima": _ESTADO.get("proxima"),
        "intervalo_horas": intervalo_horas(),
        "max_usd_por_ejecucion": max_usd_por_ejecucion(),
        "manifiesto": {
            "documentos": len(docs),
            "por_estado": por_estado,
            "fuentes": manifest.get("fuentes", {}),
            "actualizado": manifest.get("actualizado"),
        },
        "entrada": _estado_entrada(),
    }


def _estado_entrada() -> dict:
    try:
        from app.fuentes.entrada import estado_entrada

        return estado_entrada((_ESTADO.get("ultima") or {}).get("entrada") or {})
    except Exception as exc:  # el estado nunca debe fallar por la carpeta
        return {"error": f"{type(exc).__name__}: {exc}"}


# ---------------------------------------------------------------------------
# Candados
# ---------------------------------------------------------------------------

class IngestaEnCurso(Exception):
    """Ya hay una ejecución en curso (en este proceso o en otro, p. ej. el CLI)."""


_lock = asyncio.Lock()


def _proceso_vivo(pid: int) -> bool:
    try:
        import psutil

        return psutil.pid_exists(pid)
    except Exception:
        return True  # sin forma de saberlo: se respeta el candado hasta que caduque


def _tomar_candado_archivo() -> bool:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    try:
        if LOCK_PATH.exists():
            head = LOCK_PATH.read_text(encoding="utf-8").split()
            pid = int(head[0]) if head and head[0].isdigit() else None
            caducado = time.time() - LOCK_PATH.stat().st_mtime > _LOCK_STALE_S
            if caducado or (pid is not None and pid != os.getpid() and not _proceso_vivo(pid)):
                LOCK_PATH.unlink()  # candado abandonado (proceso caído o interrumpido)
    except (OSError, ValueError):
        pass
    try:
        fd = os.open(str(LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as fh:
        fh.write(f"{os.getpid()} {_ahora()}\n")
    return True


def _soltar_candado_archivo() -> None:
    try:
        LOCK_PATH.unlink()
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Procesamiento de un documento
# ---------------------------------------------------------------------------

def doc_id_para(fuente_id: str, url: str) -> str:
    return f"{fuente_id}:{hashlib.sha1(sin_query(url).encode('utf-8')).hexdigest()[:12]}"


@dataclass
class _Procesado:
    paginas: int
    fragmentos: list[T.Fragmento]
    omitidos: int


def procesar_pdf(path: Path, descartar: list[str]) -> _Procesado:
    """PDF → páginas limpias y saneadas → fragmentos (CPU: se llama en un hilo)."""
    return procesar_paginas(T.extraer_paginas_pdf(path), descartar)


def procesar_paginas(raw: list[str], descartar: list[str]) -> _Procesado:
    """Texto crudo por página → páginas limpias y saneadas → fragmentos."""
    pages = T.limpiar_paginas(raw, descartar=descartar)
    saneadas = [T.sanear(p) for p in pages]
    frags = T.fragmentar([s for s, _ in saneadas])
    return _Procesado(len(raw), frags, sum(n for _, n in saneadas))


def procesar_glosario_html(html: str) -> _Procesado:
    """Página de glosario → un fragmento por término (página = 1)."""
    frags: list[T.Fragmento] = []
    omitidos = 0
    for term, definition in T.parsear_glosario_html(html):
        clean, n = T.sanear(f"{term}. {definition}")
        omitidos += n
        if clean and clean != T.OMITIDO:
            frags.append(T.Fragmento(clean, 1, 1, T.estimar_tokens(clean), n))
    return _Procesado(1, frags, omitidos)


def texto_para_embedding(doc: DocumentoFuente, frag: T.Fragmento) -> str:
    """Cabecera con fuente, tipo y período + el fragmento: ayuda al denso y al BM25 a
    distinguir informes de meses distintos."""
    periodo = doc.periodo_fin or ""
    return f"{doc.fuente} · {doc.serie} · período {periodo} · {doc.titulo}\n{frag.texto}"


def _etiqueta_titulo(doc: DocumentoFuente, frag: T.Fragmento, i: int) -> str:
    if doc.doc_type == "glosario":
        return frag.texto.split(". ", 1)[0][:200]
    return doc.titulo or doc.serie


# ---------------------------------------------------------------------------
# BD: qué está indexado y escritura de fragmentos
# ---------------------------------------------------------------------------

async def documentos_indexados() -> dict[str, str]:
    """``{doc_id: sha256}`` de los documentos oficiales ya indexados en ``rag_fuentes``."""
    from sqlalchemy import distinct, select

    from app.core.db import run_with_retry
    from app.core.models import RagFuente

    async def _read(session) -> dict[str, str]:
        rows = await session.execute(select(distinct(RagFuente.doc_id), RagFuente.doc_sha256))
        return {doc_id: sha for doc_id, sha in rows.all()}

    return await run_with_retry(_read)


async def _embeber(textos: list[str]) -> tuple[list[list[float]], int]:
    """Embeddings por lotes → (vectores, tokens facturados según la API)."""
    from app.analysis.rag import _EMBED_MODEL
    from app.core.models import EMBED_DIM
    from app.nlq.llm_orchestrator import get_openai_client

    client = get_openai_client()
    out: list[list[float]] = []
    tokens = 0
    for i in range(0, len(textos), _EMBED_BATCH):
        resp = await client.embeddings.create(
            model=_EMBED_MODEL, input=textos[i:i + _EMBED_BATCH], dimensions=EMBED_DIM
        )
        out.extend(d.embedding for d in resp.data)
        usage = getattr(resp, "usage", None)
        tokens += int(getattr(usage, "total_tokens", 0) or 0) or sum(
            T.estimar_tokens(t) for t in textos[i:i + _EMBED_BATCH]
        )
    return out, tokens


async def _guardar_fragmentos(doc: DocumentoFuente, frags: list[T.Fragmento], vectores: list[list[float]]) -> None:
    """Reemplaza los fragmentos del documento (borra los de una versión anterior)."""
    from sqlalchemy import delete
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from app.core.db import get_session
    from app.core.models import RagFuente

    rows = []
    for i, (frag, vec) in enumerate(zip(frags, vectores)):
        emb_text = texto_para_embedding(doc, frag)
        rows.append({
            "doc_type": doc.doc_type,
            "ref_id": f"{doc.doc_id}#{i:03d}",
            "title": _etiqueta_titulo(doc, frag, i),
            "content": frag.texto,
            "category": doc.serie[:120],
            "content_hash": hashlib.sha256(emb_text.encode("utf-8")).hexdigest(),
            "embedding": vec,
            "source": doc.fuente[:40],
            "url": doc.url,
            "published": (doc.publicado or "")[:10] or None,
            "period_start": doc.periodo_inicio,
            "period_end": doc.periodo_fin,
            "pages": None if doc.doc_type == "glosario" else frag.paginas[:24],
            "doc_id": doc.doc_id,
            "doc_sha256": doc.sha256,
        })
    async with get_session() as session:
        await session.execute(delete(RagFuente).where(RagFuente.doc_id == doc.doc_id))
        for i in range(0, len(rows), 200):
            ins = pg_insert(RagFuente).values(rows[i:i + 200])
            await session.execute(ins.on_conflict_do_update(
                constraint="uq_rag_fuentes_ref",
                set_={k: getattr(ins.excluded, k) for k in rows[0] if k != "ref_id"},
            ))


# ---------------------------------------------------------------------------
# Ejecución
# ---------------------------------------------------------------------------

@dataclass
class Ejecucion:
    motivo: str
    inicio: str = field(default_factory=_ahora)
    fin: Optional[str] = None
    ok: bool = True
    fuentes: dict[str, dict] = field(default_factory=dict)
    nuevos: list[dict] = field(default_factory=list)
    errores: list[str] = field(default_factory=list)
    tokens: int = 0
    costo_usd: float = 0.0
    tope_usd: float = 0.0
    presupuesto_agotado: bool = False
    forzar: bool = False  # reprocesar aunque la URL y el sha256 ya estén indexados
    peticiones: int = 0
    mb_descargados: float = 0.0
    # Carpeta de entrada: {"procesados": [...], "duplicados": [...], "rechazados": [...],
    # "pendientes": [...]} (ver app.fuentes.entrada).
    entrada: dict = field(default_factory=dict)
    duracion_s: float = 0.0

    def resumen(self) -> str:
        bloq = [k for k, v in self.fuentes.items() if v.get("estado") == "bloqueado"]
        txt = (
            f"Ingesta de fuentes ({self.motivo}): {len(self.nuevos)} documentos nuevos o actualizados, "
            f"{self.tokens} tokens, {self.costo_usd:.4f} USD, {self.mb_descargados:.1f} MB"
        )
        if bloq:
            txt += f"; bloqueadas: {', '.join(bloq)}"
        if self.errores:
            txt += f"; {len(self.errores)} errores"
        return txt + "."


async def _descubrir(cli: ClienteFuentes, fuente: dict, run: Ejecucion) -> list[Candidato]:
    if fuente.get("formato") == "inei_microdatos_fichas":
        # Fichas técnicas de MICRODATOS: las URL estáticas las resuelve el catálogo de
        # app.sources.inei_micro (última edición de cada encuesta con receta y de cada
        # producto agregado); aquí solo se descargan, fragmentan e indexan como el resto.
        from app.sources.inei_micro.proceso import ficha_candidates

        fichas = [Candidato(fuente["id"], c["url"], c["titulo"], True) for c in ficha_candidates()]
        return fichas[: int(fuente.get("max_documentos", 30))]
    candidatos: list[Candidato] = []
    for listado in fuente.get("listados", []):
        resp = await cli.get(listado)
        if resp.status >= 400:
            run.errores.append(f"{fuente['id']}: índice {listado} respondió HTTP {resp.status}")
            continue
        html = resp.body.decode("utf-8", "ignore")
        encontrados = descubrir_en_listado(html, resp.url, fuente)
        if not encontrados:
            msg = f"{fuente['id']}: el índice {listado} no devolvió enlaces (¿cambió la maquetación?)"
            warn(f"Fuentes: {msg}")
            run.errores.append(msg)
        if fuente.get("formato") == "html_glosario":
            # La propia página índice del glosario también contiene términos.
            candidatos.append(Candidato(fuente["id"], sin_query(resp.url), "", True))
        candidatos.extend(encontrados)
    vistos: set[str] = set()
    unicos = []
    for c in candidatos:
        if c.url not in vistos:
            vistos.add(c.url)
            unicos.append(c)
    return unicos[: int(fuente.get("max_documentos", 30))]


def _demasiado_antiguo(publicado: Optional[str], fuente: dict) -> bool:
    meses = fuente.get("antiguedad_max_meses")
    if not meses or not publicado:
        return False
    limite = (datetime.now(timezone.utc) - timedelta(days=30.44 * float(meses))).strftime("%Y-%m-%d")
    return publicado < limite


async def _procesar_candidato(
    cli: ClienteFuentes,
    cfg: dict,
    fuente: dict,
    cand: Candidato,
    previo: Optional[dict],
    indexados: dict[str, str],
    run: Ejecucion,
) -> DocumentoFuente:
    doc = DocumentoFuente(
        doc_id=doc_id_para(fuente["id"], cand.url),
        fuente_id=fuente["id"],
        doc_type=fuente["doc_type"],
        fuente=fuente.get("fuente", ""),
        serie=fuente.get("nombre", ""),
        titulo=cand.texto,
        url=cand.url,
        pagina=cand.url,
    )
    pdf_texto = cand.texto
    if not cand.directo:
        det_resp = await cli.get(cand.url)
        det = analizar_detalle(det_resp.body.decode("utf-8", "ignore"), det_resp.url, fuente)
        if not det.pdf_url:
            raise ValueError("la página de detalle no enlaza un documento")
        doc.url, doc.titulo, doc.publicado, pdf_texto = det.pdf_url, det.titulo or cand.texto, det.publicado, det.pdf_texto
    else:
        doc.publicado = fecha_desde_url(cand.url)
    if _demasiado_antiguo(doc.publicado, fuente):
        doc.estado = "antiguo"
        return doc
    if run.presupuesto_agotado:
        doc.estado = "pendiente_presupuesto"
        return doc

    resp = await cli.get(doc.url)
    body = resp.body
    doc.sha256 = hashlib.sha256(body).hexdigest()
    doc.bytes = len(body)
    es_pdf = body[:5] == b"%PDF-"
    ext = "pdf" if es_pdf else "html"
    destino = RAW_DIR / fuente["id"] / f"{doc.sha256[:16]}.{ext}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    if not destino.exists():
        destino.write_bytes(body)
    doc.archivo = str(destino.relative_to(DATA_DIR)).replace("\\", "/")

    if indexados.get(doc.doc_id) == doc.sha256 and not run.forzar:
        # Mismo contenido ya indexado (p. ej. manifiesto perdido): solo se registra.
        prev = previo or {}
        doc.paginas, doc.fragmentos, doc.tokens = prev.get("paginas", 0), prev.get("fragmentos", 0), prev.get("tokens", 0)
        doc.periodo_inicio, doc.periodo_fin = prev.get("periodo_inicio"), prev.get("periodo_fin")
        doc.estado, doc.indexado_en = "indexado", prev.get("indexado_en")
        return doc

    if fuente.get("formato") == "html_glosario" or not es_pdf:
        if fuente.get("formato") != "html_glosario":
            raise ValueError("se esperaba un PDF")
        proc = procesar_glosario_html(body.decode("utf-8", "ignore"))
    else:
        proc = await asyncio.to_thread(procesar_pdf, destino, cfg.get("lineas_descartar", []))
    doc.paginas, doc.omitidos = proc.paginas, proc.omitidos
    cuerpo = " ".join(f.texto for f in proc.fragmentos[:3])
    titulos = [pdf_texto, doc.url.rsplit("/", 1)[-1], doc.titulo]
    ventana = int(fuente.get("ventana_meses", 0))
    doc.periodo_inicio, doc.periodo_fin = None, None
    if fuente.get("periodo_desde") == "cuerpo":
        # Informes mensuales del INEI: el título dice el mes de PUBLICACIÓN; el mes
        # analizado es el más mencionado al inicio del texto («en el mes de julio 2026»).
        doc.periodo_inicio, doc.periodo_fin = T.periodo_cubierto([], cuerpo=cuerpo, ventana_meses=ventana)
    if doc.periodo_fin is None:
        doc.periodo_inicio, doc.periodo_fin = T.periodo_cubierto(
            titulos, cuerpo=cuerpo, publicado=doc.publicado, ventana_meses=ventana
        )
    if fuente.get("formato") == "html_glosario" or fuente.get("sin_periodo"):
        doc.periodo_inicio = doc.periodo_fin = None  # definiciones y fichas metodológicas: sin período
    if not proc.fragmentos:
        doc.estado = "sin_texto"
        return doc

    await embeber_e_indexar(doc, proc.fragmentos, run)
    return doc


async def embeber_e_indexar(doc: DocumentoFuente, fragmentos: list[T.Fragmento], run: "Ejecucion") -> None:
    """Embebe e indexa los fragmentos si caben en el tope de costo de la ejecución.

    Deja ``doc.estado`` en «indexado» o en «pendiente_presupuesto» (sin gastar nada).
    """
    textos = [texto_para_embedding(doc, f) for f in fragmentos]
    estimado = sum(T.estimar_tokens(t) for t in textos)
    precio = usd_por_millon_tokens() / 1e6
    if run.costo_usd + estimado * precio > run.tope_usd:
        run.presupuesto_agotado = True
        doc.estado = "pendiente_presupuesto"
        return
    vectores, tokens = await _embeber(textos)
    run.tokens += tokens
    run.costo_usd += tokens * precio
    await _guardar_fragmentos(doc, fragmentos, vectores)
    doc.fragmentos, doc.tokens = len(fragmentos), tokens
    doc.estado, doc.indexado_en = "indexado", _ahora()
    run.nuevos.append({"doc_id": doc.doc_id, "titulo": doc.titulo, "fuente_id": doc.fuente_id,
                       "periodo": doc.periodo_fin, "fragmentos": doc.fragmentos})


async def ejecutar_ingesta(
    *,
    motivo: str = "manual",
    max_usd: Optional[float] = None,
    solo: Optional[list[str]] = None,
    config: Optional[dict] = None,
    forzar: bool = False,
) -> dict:
    """Una ejecución completa. Lanza ``IngestaEnCurso`` si ya hay otra en marcha.

    ``forzar``: vuelve a descargar y procesar también lo ya indexado (p. ej. tras cambiar
    las reglas de limpieza o de período); el tope de costo sigue aplicando.
    """
    if _lock.locked():
        raise IngestaEnCurso()
    async with _lock:
        if not _tomar_candado_archivo():
            raise IngestaEnCurso()
        t0 = time.monotonic()
        run = Ejecucion(motivo=motivo, tope_usd=max_usd_por_ejecucion() if max_usd is None else max_usd,
                        forzar=forzar)
        _ESTADO.update(en_curso=True, inicio_actual=run.inicio)
        try:
            await _ejecutar(run, solo=solo, config=config)
        except Exception as exc:
            run.ok = False
            run.errores.append(f"{type(exc).__name__}: {exc}")
            warn(f"Fuentes: la ingesta falló ({type(exc).__name__}): {exc}")
        finally:
            run.fin = _ahora()
            run.duracion_s = round(time.monotonic() - t0, 1)
            run.costo_usd = round(run.costo_usd, 6)
            _ESTADO.update(en_curso=False, inicio_actual=None, ultima=asdict(run))
            _guardar_estado()
            _soltar_candado_archivo()
        await _registrar_evento(run)
        return asdict(run)


async def _ejecutar(run: Ejecucion, *, solo: Optional[list[str]], config: Optional[dict]) -> None:
    from app.analysis.rag import is_rag_available

    if not is_rag_available():
        raise RuntimeError("RAG no disponible (BD u OpenAI no configurados)")
    cfg = config or cargar_config()
    manifest = cargar_manifest()
    previos = {d.get("pagina"): d for d in manifest["documentos"]}
    indexados = await documentos_indexados()
    cambios = False

    async with ClienteFuentes(cfg) as cli:
        for fuente in cfg.get("fuentes", []):
            if not fuente.get("activa", True) or (solo and fuente["id"] not in solo):
                continue
            info = {"estado": "ok", "candidatos": 0, "nuevos": 0, "ya_indexados": 0, "errores": 0, "revisado": _ahora()}
            run.fuentes[fuente["id"]] = info
            try:
                candidatos = await _descubrir(cli, fuente, run)
            except SitioBloqueado as exc:
                info.update(estado="bloqueado", detalle=f"{exc}; no se intenta evadir (se omite la fuente)")
                continue
            except (DominioNoPermitido, IOError, ValueError) as exc:
                info.update(estado="error", detalle=f"{type(exc).__name__}: {exc}")
                run.errores.append(f"{fuente['id']}: {exc}")
                continue
            info["candidatos"] = len(candidatos)
            if not candidatos:
                info["estado"] = "sin_resultados"
            for cand in candidatos:
                previo = previos.get(sin_query(cand.url))
                if (not run.forzar and previo and previo.get("estado") == "indexado"
                        and indexados.get(previo.get("doc_id")) == previo.get("sha256")):
                    info["ya_indexados"] += 1  # sin red: misma URL ya indexada
                    continue
                try:
                    doc = await _procesar_candidato(cli, cfg, fuente, cand, previo, indexados, run)
                except SitioBloqueado as exc:
                    info.update(estado="bloqueado", detalle=f"{exc}; no se intenta evadir")
                    break
                except Exception as exc:
                    info["errores"] += 1
                    run.errores.append(f"{fuente['id']}: {cand.url}: {type(exc).__name__}: {exc}")
                    doc = DocumentoFuente(
                        doc_id=doc_id_para(fuente["id"], cand.url), fuente_id=fuente["id"],
                        doc_type=fuente["doc_type"], fuente=fuente.get("fuente", ""),
                        serie=fuente.get("nombre", ""), titulo=cand.texto, url=cand.url,
                        pagina=cand.url, estado="error", error=f"{type(exc).__name__}: {exc}"[:300],
                    )
                if doc.estado == "indexado" and any(n["doc_id"] == doc.doc_id for n in run.nuevos):
                    info["nuevos"] += 1
                    cambios = True
                elif doc.estado == "indexado":
                    info["ya_indexados"] += 1
                previos[doc.pagina] = asdict(doc)
                manifest["documentos"] = list(previos.values())
                guardar_manifest(manifest)  # tras cada documento: una caída no pierde lo hecho
        for fid, info in run.fuentes.items():
            manifest.setdefault("fuentes", {})[fid] = {
                k: info.get(k) for k in ("estado", "detalle", "candidatos", "revisado") if info.get(k) is not None
            }
        run.peticiones = cli.peticiones
        run.mb_descargados = round(cli.bytes_descargados / (1024 * 1024), 2)
    if not solo or "entrada" in solo:
        # Carpeta de entrada: PDF descargados a mano (p. ej. del BCRP, que bloquea la
        # descarga automática). Ver app.fuentes.entrada.
        from app.fuentes.entrada import procesar_entrada

        try:
            cambios = await procesar_entrada(run, cfg, indexados, previos) or cambios
        except Exception as exc:
            run.errores.append(f"entrada: {type(exc).__name__}: {exc}")
    manifest["documentos"] = list(previos.values())
    guardar_manifest(manifest)
    if cambios:
        from app.fuentes.recuperacion import invalidar_indice

        invalidar_indice()


async def _registrar_evento(run: Ejecucion) -> None:
    try:
        from app.admin.event_log import log_event

        await log_event(
            level="info" if run.ok and not run.errores else "warning",
            category="fuentes",
            message=run.resumen(),
            detail={k: v for k, v in asdict(run).items() if k != "nuevos"} | {"nuevos": run.nuevos[:50]},
        )
    except Exception as exc:
        debug(f"Fuentes: evento no registrado ({type(exc).__name__}).")


# ---------------------------------------------------------------------------
# Programador en segundo plano
# ---------------------------------------------------------------------------

def _segundos_hasta_proxima(horas: float, retraso_inicial: float) -> float:
    """Desde la última ejecución terminada + intervalo; nunca antes de ``retraso_inicial``
    (no se compite con el arranque de la API)."""
    _cargar_estado()
    ultima = (_ESTADO.get("ultima") or {}).get("fin")
    espera = retraso_inicial
    if ultima:
        try:
            fin = datetime.fromisoformat(ultima)
            prox = fin + timedelta(hours=horas)
            espera = max(retraso_inicial, (prox - datetime.now(timezone.utc)).total_seconds())
        except ValueError:
            pass
    return espera


async def bucle_programado() -> None:
    """Ejecuta la ingesta cada ``DOC_INGEST_INTERVAL_HOURS`` horas (0 = desactivada)."""
    horas = intervalo_horas()
    if horas <= 0:
        return
    retraso = _env_float("DOC_INGEST_START_DELAY_S", 300.0)
    while True:
        espera = _segundos_hasta_proxima(horas, retraso)
        _ESTADO["proxima"] = (datetime.now(timezone.utc) + timedelta(seconds=espera)).replace(microsecond=0).isoformat()
        await asyncio.sleep(espera)
        try:
            await ejecutar_ingesta(motivo="programada")
        except IngestaEnCurso:
            debug("Fuentes: ingesta programada omitida (otra en curso).")
        except Exception as exc:  # el programador nunca debe morir
            warn(f"Fuentes: ingesta programada falló ({type(exc).__name__}): {exc}")
        retraso = 60.0


def iniciar_programador() -> Optional[asyncio.Task]:
    """Lanza el bucle en segundo plano (o nada si está desactivado)."""
    if intervalo_horas() <= 0:
        _ESTADO["proxima"] = None
        return None
    from app.core.background import spawn

    return spawn(bucle_programado())


def lanzar_en_segundo_plano(motivo: str = "manual") -> bool:
    """Para el endpoint de administración: lanza una ejecución sin esperarla.
    Devuelve False si ya había una en curso."""
    if _lock.locked() or _ESTADO.get("en_curso"):
        return False
    from app.core.background import spawn

    async def _run() -> None:
        try:
            await ejecutar_ingesta(motivo=motivo)
        except IngestaEnCurso:
            pass

    _ESTADO.update(en_curso=True, inicio_actual=_ahora())
    spawn(_run())
    return True

