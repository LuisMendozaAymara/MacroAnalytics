"""Configuración común de las pruebas del backend."""
import pytest


@pytest.fixture(autouse=True)
def _sin_cache_de_planes(monkeypatch):
    """La caché semántica de planes se apaga en las pruebas (las suyas la encienden con un
    almacén en memoria): ninguna prueba escribe en la BD ni en ``data/cache``."""
    from app.nlq import plan_cache

    monkeypatch.setenv("PLAN_CACHE", "0")
    plan_cache.reset()
    yield
    plan_cache.reset()


@pytest.fixture(autouse=True, scope="session")
def _catalogo_de_fuentes_semilla():
    """Catálogo de fuentes externas fijo: la semilla versionada (``data/catalogos``), no una
    actualización local más reciente en ``data/cache``. Sin programador ni red."""
    import os

    os.environ["SOURCES_CATALOG_INTERVAL_HOURS"] = "0"
    from app.sources.catalog import load_external_catalog, set_external_catalog

    set_external_catalog(load_external_catalog(seed_only=True))
    yield


@pytest.fixture(autouse=True)
def _cachés_vacías():
    """Cada prueba empieza sin respuestas en caché (BCRPData y marcos del LLM): varias
    pruebas usan la misma serie o la misma pregunta con respuestas simuladas distintas."""
    from app.bcrp import bcrp_client
    from app.nlq import frame

    from app.sources import base as sources_base

    bcrp_client.clear_cache()
    frame.clear_frame_cache()
    sources_base.clear_cache()
    yield
    bcrp_client.clear_cache()
    frame.clear_frame_cache()
    sources_base.clear_cache()


@pytest.fixture(autouse=True)
def _sin_fuentes_ni_ingesta(monkeypatch):
    """Las pruebas no consultan los documentos oficiales en la BD ni programan ingestas
    (las de ``app.fuentes`` los activan con sus propios dobles)."""
    monkeypatch.setenv("DOC_SOURCES", "0")
    monkeypatch.setenv("DOC_INGEST_INTERVAL_HOURS", "0")
    # MICRODATOS del INEI: sin red en las pruebas (las suyas lo activan con transporte simulado).
    monkeypatch.setenv("INEI_MICRODATOS", "0")
    yield
