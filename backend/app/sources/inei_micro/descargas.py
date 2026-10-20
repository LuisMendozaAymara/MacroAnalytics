"""Caché de ZIP de microdatos con manifiesto (url, sha256, tamaño, año) e incremento.

Antes de bajar un archivo se pide su cabecera (HEAD): si el manifiesto tiene el mismo ETag,
tamaño y fecha de modificación y el archivo local conserva su sha256, no se descarga. Un
archivo nuevo o cambiado (el INEI reemplaza ediciones, p. ej. la Sumaria 2024 en 2026) se
vuelve a bajar y su sha256 decide si los cálculos se rehacen.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Optional

from app.sources.inei_micro import config as C
from app.sources.inei_micro.catalogo import utcnow
from app.sources.inei_micro.cliente import PresupuestoAgotado


def load_manifest(path: Optional[Path] = None) -> dict:
    data = C.read_json(path or C.MANIFEST_PATH)
    if not isinstance(data, dict) or not isinstance(data.get("archivos"), dict):
        return {"version": 1, "actualizado": None, "archivos": {}}
    return data


def save_manifest(manifest: dict, path: Optional[Path] = None) -> None:
    manifest["actualizado"] = utcnow()
    manifest["archivos"] = dict(sorted(manifest["archivos"].items()))
    C.write_json(path or C.MANIFEST_PATH, manifest)


def file_sha256(path: Path) -> Optional[str]:
    if not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def needs_download(prev: Optional[dict], head: dict, local_sha: Optional[str]) -> tuple[bool, str]:
    """¿Hay que bajar el archivo? (decisión pura, probada sin red)."""
    if not prev or not prev.get("sha256"):
        return True, "nuevo"
    if local_sha != prev.get("sha256"):
        return True, "copia local ausente o alterada"
    if head.get("etag") and prev.get("etag") and head["etag"] != prev["etag"]:
        return True, "cambiado (ETag)"
    if head.get("bytes") and prev.get("bytes") and int(head["bytes"]) != int(prev["bytes"]):
        return True, "cambiado (tamaño)"
    if head.get("last_modified") and prev.get("last_modified") and head["last_modified"] != prev["last_modified"]:
        return True, "cambiado (fecha de modificación)"
    return False, "sin cambios"


def local_path(url: str) -> Path:
    """``…/descarga/CSV/966-Modulo34.zip`` → ``zip/CSV/966-Modulo34.zip``."""
    parts = url.rstrip("/").split("/")
    return C.ZIP_DIR / parts[-2] / parts[-1]


def manifest_key(url: str) -> str:
    parts = url.rstrip("/").split("/")
    return f"{parts[-2]}/{parts[-1]}"


async def ensure(cli, manifest: dict, url: str, meta: dict, *, max_file_mb: float) -> dict:
    """Garantiza la copia local de ``url``. Devuelve la entrada del manifiesto con
    ``accion`` ∈ {descargado, sin_cambios, pendiente_presupuesto} y ``motivo``."""
    key = manifest_key(url)
    prev = manifest["archivos"].get(key)
    dest = local_path(url)
    head = await cli.head(url)
    if head["status"] >= 400:
        raise IOError(f"HTTP {head['status']} al consultar {key}")
    local_sha = file_sha256(dest) if prev else None
    needed, reason = needs_download(prev, head, local_sha)
    if not needed:
        entry = {**prev, **meta, "verificado": utcnow()}
        manifest["archivos"][key] = entry
        return {**entry, "accion": "sin_cambios", "motivo": reason}
    if head.get("bytes") and cli.bytes_descargados + head["bytes"] > cli.max_bytes:
        return {**(prev or {}), **meta, "url": url, "accion": "pendiente_presupuesto",
                "motivo": f"{head['bytes'] / 1e6:.1f} MB no caben en el tope de la corrida"}
    try:
        sha, size = await cli.download(url, dest, max_file_bytes=max_file_mb * 1e6)
    except PresupuestoAgotado as exc:
        return {**(prev or {}), **meta, "url": url, "accion": "pendiente_presupuesto", "motivo": str(exc)}
    entry = {**meta, "url": url, "bytes": size, "sha256": sha, "etag": head.get("etag", ""),
             "last_modified": head.get("last_modified", ""),
             "archivo": str(dest.relative_to(C.RAW_DIR.parent.parent)).replace("\\", "/"),
             "descargado": utcnow(), "verificado": utcnow()}
    changed = bool(prev) and prev.get("sha256") != sha
    manifest["archivos"][key] = entry
    return {**entry, "accion": "descargado", "motivo": reason + (" — contenido distinto" if changed else "")}
