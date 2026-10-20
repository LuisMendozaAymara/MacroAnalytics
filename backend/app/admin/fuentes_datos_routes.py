"""Administración de las fuentes de datos externas (Banco Mundial, FMI, MEF, INEI).

- ``POST /admin/fuentes-datos/actualizar``: lanza ya la actualización de catálogos (en
  segundo plano; no espera a que termine). Si hay una corrida en curso, lo indica.
- ``GET /admin/fuentes-datos/estado``: última corrida, conteos por proveedor, errores,
  costo, historial y próxima corrida programada.

Módulo aparte de ``routes.py`` (rutas de documentos y del resto del panel) para no mezclar
cambios.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.security.auth import require_admin

router = APIRouter(prefix="/admin/fuentes-datos", tags=["admin", "fuentes-datos"])


class RefreshBody(BaseModel):
    proveedores: Optional[list[str]] = None
    denso: bool = True


@router.get("/estado")
async def fuentes_datos_estado(_admin: str = Depends(require_admin)):
    from app.sources.refresh import status

    return status()


@router.post("/actualizar")
async def fuentes_datos_actualizar(body: Optional[RefreshBody] = None,
                                   admin: str = Depends(require_admin)):
    from app.core.background import spawn
    from app.sources.base import EXTERNAL_PROVIDERS
    from app.sources.refresh import is_running, run_refresh, status

    if is_running():
        return {"ok": False, "lanzada": False, "motivo": "ya hay una actualización en curso",
                "estado": status()}
    providers = None
    if body and body.proveedores:
        providers = [p.upper() for p in body.proveedores if p.upper() in EXTERNAL_PROVIDERS] or None
    spawn(run_refresh(providers, trigger="manual", dense=body.denso if body else True, username=admin))
    return {"ok": True, "lanzada": True, "proveedores": providers or "todos",
            "mensaje": "Actualización en curso; consulte /admin/fuentes-datos/estado."}
