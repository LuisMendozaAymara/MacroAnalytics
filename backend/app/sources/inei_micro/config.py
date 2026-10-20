"""Configuración, rutas y topes de la integración con MICRODATOS del INEI."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from app.paths import DATA_DIR

CONFIG_PATH = DATA_DIR / "inei_microdatos.json"
# ZIP descargados, informes de validación y candado (fuera de git: data/fuentes/).
RAW_DIR = DATA_DIR / "fuentes" / "inei_microdatos"
ZIP_DIR = RAW_DIR / "zip"
REPORT_DIR = RAW_DIR / "validacion"
LOCK_PATH = RAW_DIR / ".corrida.lock"
STATE_PATH = RAW_DIR / "estado.json"
# Versionados: qué se descargó (url, sha256, tamaño) y qué se publicó.
MANIFEST_PATH = DATA_DIR / "inei_microdatos_manifest.json"
SEED_DIR = DATA_DIR / "catalogos"
CACHE_DIR = DATA_DIR / "cache" / "catalogos"
CATALOG_FILE = "inei_microdatos.json"  # encuestas, años, periodos, módulos, documentos
SERIES_FILE = "inei_series.json"  # series validadas + informe de validación resumido


@lru_cache(maxsize=1)
def load() -> dict:
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def recipes_dir() -> Path:
    return DATA_DIR / (load().get("recetas_dir") or "inei_recetas")


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def limits(*, initial: bool) -> dict:
    """Topes de la corrida: MB de descarga (carga inicial o corrida normal), MB por archivo
    y peticiones al selector de encuestas."""
    lim = load().get("limites") or {}
    mb = (_env_float("INEI_MICRODATOS_MAX_MB_INICIAL", float(lim.get("mb_carga_inicial", 1500)))
          if initial else _env_float("INEI_MICRODATOS_MAX_MB", float(lim.get("mb_por_corrida", 300))))
    return {
        "mb": mb,
        "mb_archivo": float(lim.get("mb_maximo_por_archivo", 400)),
        "peticiones": int(_env_float("INEI_MICRODATOS_MAX_PETICIONES",
                                     float(lim.get("peticiones_catalogo_por_corrida", 600)))),
        "anios_recientes": int(lim.get("anios_recientes_a_revisar", 2)),
    }


def enabled() -> bool:
    if os.getenv("INEI_MICRODATOS", "1").strip().lower() in ("0", "no", "false", "off"):
        return False
    return bool(load().get("habilitado", True))


def read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_json(path: Path, payload: dict, *, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    text = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) if compact
            else json.dumps(payload, ensure_ascii=False, indent=1))
    tmp.write_text(text + "\n", encoding="utf-8")
    tmp.replace(path)


def newest(name: str, *, seed_only: bool = False) -> dict | None:
    """El JSON más reciente (por «generado») entre la caché y la semilla versionada."""
    best = None
    for base in ((SEED_DIR,) if seed_only else (CACHE_DIR, SEED_DIR)):
        data = read_json(base / name)
        if data is not None and (best is None or str(data.get("generado", "")) > str(best.get("generado", ""))):
            best = data
    return best
