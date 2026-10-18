"""Configuración común de las pruebas del backend."""
import pytest


@pytest.fixture(autouse=True)
def _cachés_vacías():
    """Cada prueba empieza sin respuestas en caché (BCRPData y marcos del LLM): varias
    pruebas usan la misma serie o la misma pregunta con respuestas simuladas distintas."""
    from app.bcrp import bcrp_client
    from app.nlq import frame

    bcrp_client.clear_cache()
    frame.clear_frame_cache()
    yield
    bcrp_client.clear_cache()
    frame.clear_frame_cache()
