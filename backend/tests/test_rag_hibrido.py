"""Recuperación híbrida de series (BM25 + denso con fusión RRF) en app.analysis.rag.

Sin red ni BD: el ranking denso (``retrieve``) se sustituye por una lista fija y el índice
BM25 se construye sobre un corpus pequeño.
"""

import asyncio

import pytest

import main  # noqa: F401  (carga .env y el catálogo como en producción)
import app.analysis.rag as rag
from app.catalog.metadata_catalog import get_catalog


def _codigos_reales(n: int) -> list[str]:
    return sorted(get_catalog()._by_code)[:n]  # noqa: SLF001


def test_bm25_tokenize_minusculas_sin_tildes_alfanumerico():
    assert rag.bm25_tokenize("Producción de COBRE (TM.F) - Áncash 2024") == [
        "produccion", "de", "cobre", "tm", "f", "ancash", "2024",
    ]
    assert rag.bm25_tokenize("") == []


def test_rrf_valores_y_desempate_deterministas():
    fused = rag.reciprocal_rank_fusion([["a", "b", "c", "a"], ["b", "d"]], k=60)
    codes = [c for c, _ in fused]
    scores = dict(fused)
    assert codes == ["b", "a", "d", "c"]
    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert scores["a"] == pytest.approx(1 / 61)  # el duplicado no suma dos veces
    # «a» (rango 1 en la lista 0) y «d» (rango 2 en la lista 1): gana el mejor rango
    assert scores["d"] == pytest.approx(1 / 62)


def test_rrf_empate_exacto_lo_decide_la_primera_lista():
    fused = rag.reciprocal_rank_fusion([["x"], ["y"]], k=60)
    assert [c for c, _ in fused] == ["x", "y"]


def test_indice_bm25_ordena_y_descarta_puntaje_cero():
    docs = [
        {"ref_id": "B1", "content": "inflación anual IPC Lima Metropolitana"},
        {"ref_id": "A1", "content": "producción de cobre por departamento"},
        {"ref_id": "C1", "content": "tipo de cambio interbancario"},
        {"ref_id": "D1", "content": "tasa de interés de referencia"},
    ]
    idx = rag._SeriesBM25Index(docs)
    ranking = idx.rank("Producción de cobre", 10)
    assert ranking[0][0] == "A1"
    assert all(score > 0 for _, score in ranking)
    assert "B1" not in [c for c, _ in ranking]  # sin términos en común
    assert idx.rank("zzz", 10) == []


def _dense(codes_dist: list[tuple[str, float]]) -> list[dict]:
    return [{"ref_id": c, "distance": d, "doc_type": "series"} for c, d in codes_dist]


def test_fuse_formato_de_candidato_y_puntajes():
    a, b, c, d = _codigos_reales(4)
    rows = rag.fuse_series_candidates(
        "consulta", _dense([(a, 0.30), (b, 0.40), (c, 0.90)]), [(d, 9.0), (b, 5.0)],
        k=10, max_distance=0.72, regional=False,
    )
    codes = [r["code"] for r in rows]
    assert codes[0] == b  # aparece en ambas listas
    assert set(codes) == {a, b, d}  # «c» supera el umbral de distancia: no entra a la fusión
    api_keys = set(get_catalog().get(a).to_api_dict())
    for r in rows:
        assert api_keys <= set(r)
        assert 0 < r["rag_score"] <= 1
    assert [r["rag_score"] for r in rows] == sorted((r["rag_score"] for r in rows), reverse=True)
    by = {r["code"]: r for r in rows}
    assert by[b]["rag_origen"] == "ambos" and by[a]["rag_origen"] == "denso"
    assert by[d]["rag_origen"] == "bm25" and "rag_distance" not in by[d]
    assert by[a]["rag_distance"] == pytest.approx(0.30)


def test_fuse_sin_series_densas_cercanas_devuelve_vacio():
    """Conserva la semántica «sin series cercanas» (guardia de dominio, caída a reglas)."""
    a, b = _codigos_reales(2)
    rows = rag.fuse_series_candidates(
        "receta de ceviche", _dense([(a, 0.80)]), [(b, 12.0)], k=10, max_distance=0.72
    )
    assert rows == []


def test_fuse_respeta_k():
    codes = _codigos_reales(30)
    dense = _dense([(c, 0.1 + i * 0.01) for i, c in enumerate(codes[:20])])
    bm25 = [(c, 10.0 - i * 0.1) for i, c in enumerate(codes[10:])]
    rows = rag.fuse_series_candidates("x", dense, bm25, k=7, max_distance=0.72)
    assert len(rows) == 7


@pytest.fixture
def rag_simulado(monkeypatch):
    a, b, c = _codigos_reales(3)
    llamadas: dict[str, list] = {"retrieve": []}

    async def fake_retrieve(query, *, k=5, doc_types=None, max_distance=0.75, **_):
        llamadas["retrieve"].append({"query": query, "k": k, "doc_types": doc_types})
        return _dense([(a, 0.2), (b, 0.5)])

    corpus = [
        {"ref_id": a, "content": "serie alfa"},
        {"ref_id": b, "content": "serie beta"},
        {"ref_id": c, "content": "inflacion anual"},
    ]
    monkeypatch.setattr(rag, "is_rag_available", lambda: True)
    monkeypatch.setattr(rag, "retrieve", fake_retrieve)
    monkeypatch.setattr(rag, "_bm25_index", rag._SeriesBM25Index(corpus))
    yield (a, b, c), llamadas
    rag.reset_series_bm25_index()


def test_series_candidates_for_query_hibrido(rag_simulado):
    (a, b, c), llamadas = rag_simulado
    rows = asyncio.run(rag.series_candidates_for_query("inflacion anual", k=12, max_distance=0.72))
    codes = [r["code"] for r in rows]
    assert set(codes) == {a, b, c}  # «c» solo la encuentra BM25
    assert llamadas["retrieve"][0]["doc_types"] == ["series"]
    assert llamadas["retrieve"][0]["k"] == rag._HYBRID_DEPTH
    assert llamadas["retrieve"][0]["query"] == "inflacion anual"  # sin expansión


def test_series_candidates_degrada_a_denso_si_bm25_falla(rag_simulado, monkeypatch):
    (a, b, _), _ = rag_simulado

    async def falla(*_a, **_k):
        raise ImportError("rank_bm25 no instalado")

    monkeypatch.setattr(rag, "bm25_rank_series", falla)
    rows = asyncio.run(rag.series_candidates_for_query("inflacion anual", k=12, max_distance=0.72))
    assert [r["code"] for r in rows] == [a, b]


def test_series_candidates_degrada_a_bm25_si_el_denso_falla(monkeypatch):
    """Antes el error de embeddings se propagaba y BM25 nunca corría solo. Ahora la
    recuperación de series sigue con BM25 (sin red) y marca el origen."""
    a, b = _codigos_reales(2)

    async def falla(*_a, **_k):
        raise ConnectionError("sin red")

    monkeypatch.setattr(rag, "is_rag_available", lambda: True)
    monkeypatch.setattr(rag, "retrieve", falla)
    monkeypatch.setattr(rag, "_bm25_index", rag._SeriesBM25Index([
        {"ref_id": a, "content": "producto bruto interno pbi"},
        {"ref_id": b, "content": "tipo de cambio"},
        {"ref_id": "ZZ0", "content": "credito"},
        {"ref_id": "ZZ9", "content": "deposito"},
    ]))
    try:
        rows = asyncio.run(rag.series_candidates_for_query("pbi", k=12, max_distance=0.72))
    finally:
        rag.reset_series_bm25_index()
    assert [r["code"] for r in rows] == [a]
    assert rows[0]["rag_origen"] == "bm25" and "rag_distance" not in rows[0]
    assert rows[0]["rag_score"] == pytest.approx(1.0)


def test_series_candidates_sin_openai_usa_solo_bm25(monkeypatch):
    """Sin OpenAI (ni BD) la recuperación híbrida funciona con BM25 en memoria."""
    a, b = _codigos_reales(2)

    async def no_debe_llamarse(*_a, **_k):
        raise AssertionError("sin OpenAI no se consulta el ranking denso")

    monkeypatch.setattr(rag, "is_rag_available", lambda: False)
    monkeypatch.setattr(rag, "retrieve", no_debe_llamarse)
    monkeypatch.setattr(rag, "_bm25_index", rag._SeriesBM25Index([
        {"ref_id": a, "content": "inflacion anual ipc"},
        {"ref_id": b, "content": "reservas internacionales"},
        {"ref_id": "ZZ0", "content": "credito"},
        {"ref_id": "ZZ9", "content": "deposito"},
    ]))
    try:
        rows = asyncio.run(rag.series_candidates_for_query("inflacion", k=5, max_distance=0.72))
    finally:
        rag.reset_series_bm25_index()
    assert [r["code"] for r in rows] == [a]
    assert rag.is_series_retrieval_available()


def test_series_candidates_propaga_error_si_fallan_ambas_vias(monkeypatch):
    async def falla(*_a, **_k):
        raise ConnectionError("sin red")

    async def bm25_falla(*_a, **_k):
        raise ImportError("rank_bm25 no instalado")

    monkeypatch.setattr(rag, "is_rag_available", lambda: True)
    monkeypatch.setattr(rag, "retrieve", falla)
    monkeypatch.setattr(rag, "bm25_rank_series", bm25_falla)
    with pytest.raises(ConnectionError):
        asyncio.run(rag.series_candidates_for_query("pbi", k=12, max_distance=0.72))


def test_fuse_sin_ranking_denso_usa_bm25():
    """Lista densa vacía (sin OpenAI o índice vacío): se conservan los aciertos BM25."""
    a, b = _codigos_reales(2)
    rows = rag.fuse_series_candidates("x", [], [(a, 9.0), (b, 3.0)], k=10, regional=False)
    assert [r["code"] for r in rows] == [a, b]
    assert rows[0]["rag_score"] == pytest.approx(1.0)
    assert all(r["rag_origen"] == "bm25" for r in rows)


def test_indice_bm25_de_produccion_usa_el_texto_de_series_documents(monkeypatch):
    docs = [{"ref_id": "zz1", "content": "Serie ZZ1: cobre", "doc_type": "series"}]
    monkeypatch.setattr(rag, "series_documents", lambda limit=None: docs)
    rag.reset_series_bm25_index()
    try:
        idx = rag.get_series_bm25_index()
        assert idx.codes == ["ZZ1"]
        assert rag.get_series_bm25_index() is idx  # se construye una sola vez
    finally:
        rag.reset_series_bm25_index()
