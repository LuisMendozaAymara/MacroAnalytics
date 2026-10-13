"""Tests del informe del economista por perfil de audiencia — python -m unittest tests.test_economist_analyst

No llaman a OpenAI: solo prueban funciones puras y el camino sin LLM.
"""

import asyncio
import unittest
from unittest import mock

from app.analysis import economist_analyst as ea
from app.nlq.llm_orchestrator import OrchestrationResult

LEVELS = ("ciudadano", "estudiante", "profesional")

# Serie mensual de 6 años (2019-01 .. 2024-12) con tendencia y ruido determinista.
SERIES = [
    {"date": f"{2019 + i // 12}-{i % 12 + 1:02d}", "value": round(3.0 + i * 0.01 + (i % 5) * 0.03, 4)}
    for i in range(72)
]
SUMMARY = (
    "Entre 2019-01 y 2024-12, tipo de cambio incrementó de 3.00 a 3.74 S/ por US$ "
    "(variación de +0.74). Máximo 3.83, mínimo 3.00, promedio 3.41. Fuente: BCRP."
)
ORCH = OrchestrationResult(
    series=["PN01234PM"], date_from="2019-01", date_to="2024-12",
    analysis_type="evolution", confidence=0.9, explanation="",
)
COMMON = dict(
    main_label="tipo de cambio", unit="S/ por US$", category_label="Tipo de cambio",
    date_from="2019-01", date_to="2024-12", data_summary=SUMMARY,
    chart_summaries=["Evolución: línea", "Variación: barras", "Distribución: hist", "Tendencia: área"],
)


def _words(text: str) -> int:
    return len(text.split())


class SpecTests(unittest.TestCase):
    def test_specs_distintos_por_nivel(self):
        specs = [ea.get_audience_spec(l) for l in LEVELS]
        self.assertEqual(len({s.economist_system for s in specs}), 3)
        self.assertEqual(len({s.overview_system for s in specs}), 3)
        toks = [s.max_tokens for s in specs]
        self.assertEqual(toks, sorted(toks))
        self.assertLess(toks[0], toks[2])
        for s in specs:
            self.assertGreater(s.max_tokens_web, s.max_tokens)
            # Margen: ≥ 1.5 tokens por palabra máxima objetivo.
            self.assertGreaterEqual(s.max_tokens, int(s.max_words * 1.5))

    def test_nivel_desconocido_cae_en_ciudadano(self):
        self.assertIs(ea.get_audience_spec("xyz"), ea.AUDIENCE_SPECS["ciudadano"])
        self.assertIs(ea.get_audience_spec(None), ea.AUDIENCE_SPECS["ciudadano"])
        self.assertIs(ea.get_audience_spec(" Profesional "), ea.AUDIENCE_SPECS["profesional"])

    def test_reglas_comunes_y_sin_publico_general(self):
        for l in LEVELS:
            s = ea.get_audience_spec(l)
            for prompt in (s.economist_system, s.overview_system):
                self.assertIn("No inventes números", prompt)
                self.assertIn("según la web", prompt)
                self.assertNotIn("público general", prompt)
        self.assertIn("bolsillo", ea.get_audience_spec("ciudadano").economist_system)
        self.assertIn("pregunta de reflexión", ea.get_audience_spec("estudiante").economist_system)
        self.assertIn("analogías", ea.get_audience_spec("profesional").economist_system)


class StatsTests(unittest.TestCase):
    def test_series_stats(self):
        st = ea._series_stats(SERIES)
        self.assertEqual(st["n"], 72)
        self.assertEqual(st["last_date"], "2024-12")
        self.assertEqual(st["yoy_date"], "2023-12")
        self.assertEqual(st["prev_date"], "2024-11")
        self.assertIsNotNone(st["avg_5y"])
        self.assertGreater(st["std"], 0)
        self.assertLessEqual(st["min"], st["mean"])
        self.assertLessEqual(st["mean"], st["max"])

    def test_series_corta_sin_yoy_ni_5y(self):
        st = ea._series_stats(SERIES[-6:])
        self.assertIsNone(st["yoy"])
        self.assertIsNone(st["avg_5y"])
        self.assertIsNone(ea._series_stats([{"date": "2024-01", "value": None}]))

    def test_parse_summary(self):
        st = ea._parse_summary_stats(SUMMARY)
        self.assertEqual((st["first"], st["last"]), (3.0, 3.74))
        self.assertEqual((st["max"], st["min"], st["mean"]), (3.83, 3.0, 3.41))
        self.assertAlmostEqual(st["change"], 0.74)


class ContextTests(unittest.TestCase):
    def _ctx(self, level, series=SERIES):
        return ea._build_context(query_text="¿cómo va el dólar?", orchestration=ORCH,
                                 audience_level=level, series=series, **COMMON)

    def test_profesional_mas_rico_que_ciudadano(self):
        c, e, p = (self._ctx(l) for l in LEVELS)
        self.assertLess(len(c), len(e))
        self.assertLess(len(e), len(p))
        for key in ("Interanual", "Media de 5 años", "Volatilidad", "Percentil", "Mínimo"):
            self.assertIn(key, p)
            self.assertNotIn(key, c)
        self.assertIn("Códigos BCRP", p)
        self.assertNotIn("Códigos BCRP", c)
        self.assertIn("redondeados", c)
        # Ciudadano recibe menos vistas gráficas.
        self.assertNotIn("Tendencia: área", c)
        self.assertIn("Tendencia: área", p)

    def test_profesional_sin_serie_usa_resumen(self):
        p = self._ctx("profesional", series=None)
        self.assertIn("Estadísticos detallados", p)
        self.assertIn("Media del período: 3.41", p)

    def test_web_block_en_todos(self):
        for l in LEVELS:
            ctx = ea._build_context(query_text="q", orchestration=ORCH, audience_level=l,
                                    web_block="- noticia X", **COMMON)
            self.assertIn("NO sustituye las cifras BCRP", ctx)


class FallbackTests(unittest.TestCase):
    def test_textos_distintos_por_nivel(self):
        texts = {l: ea._fallback_analysis(audience_level=l, series=SERIES,
                                          analysis_type="evolution", **COMMON) for l in LEVELS}
        self.assertEqual(len(set(texts.values())), 3)
        self.assertLess(_words(texts["ciudadano"]), _words(texts["profesional"]))
        self.assertIn("unos", texts["ciudadano"])
        self.assertTrue(texts["estudiante"].rstrip().endswith("?"))
        self.assertIn("desviación estándar", texts["profesional"])
        self.assertIn("Interanual", texts["profesional"])
        self.assertNotIn("desviación", texts["ciudadano"])

    def test_fallback_sin_serie_ni_cifras(self):
        kw = dict(COMMON, data_summary="No se encontraron datos válidos.")
        for l in LEVELS:
            self.assertTrue(ea._fallback_analysis(audience_level=l, **kw))

    def test_generate_sin_openai_respeta_nivel(self):
        async def run(level):
            with mock.patch.object(ea, "is_openai_available", return_value=False):
                return await ea.generate_economist_analysis(
                    query_text="q", orchestration=ORCH, audience_level=level, **COMMON)
        outs = {l: asyncio.run(run(l)) for l in LEVELS}
        for text, used_llm, usage in outs.values():
            self.assertFalse(used_llm)
            self.assertEqual(usage["calls"], 0)
        self.assertEqual(len({o[0] for o in outs.values()}), 3)


class OverviewTests(unittest.TestCase):
    IND = [
        {"label": "inflación", "unit": "%", "category": "Precios", "first": 2.1, "last": 2.4, "last_date": "2024-12"},
        {"label": "tipo de cambio", "unit": "S/ por US$", "category": "Cambio", "first": 3.9, "last": 3.74, "last_date": "2024-12"},
    ]

    def test_data_block_por_nivel(self):
        c = ea._overview_data_block(self.IND, "ciudadano")
        p = ea._overview_data_block(self.IND, "profesional")
        self.assertIn("alrededor de", c)
        self.assertNotIn("pp", c)
        self.assertIn("+0.30 pp", p)
        self.assertIn("inicio 3.90", p)

    def test_fallback_overview_distinto(self):
        outs = {l: ea._fallback_overview(self.IND, "2024-01", "2024-12", l) for l in LEVELS}
        self.assertEqual(len(set(outs.values())), 3)
        self.assertIn("bolsillo", ea.get_audience_spec("ciudadano").overview_system)
        self.assertTrue(outs["estudiante"].endswith("?"))


class OpenAIMockTests(unittest.TestCase):
    """Verifica que se usa el spec del nivel (prompt y max_tokens) con un cliente simulado."""

    def test_parametros_por_nivel(self):
        calls = []

        class _Choice:
            finish_reason = "length"
            class message:  # noqa: N801
                content = "Primera oración completa. Segunda oración también completa. Tercera cort"

        class _Resp:
            choices = [_Choice()]
            usage = None

        class _Completions:
            async def create(self, **kw):
                calls.append(kw)
                return _Resp()

        client = mock.Mock()
        client.chat.completions = _Completions()
        with mock.patch.object(ea, "get_openai_client", return_value=client):
            for l in LEVELS:
                text, _ = asyncio.run(ea._analyze_with_openai("ctx", l, has_web_context=False))
                self.assertTrue(text.endswith("completa."))
        self.assertEqual([c["max_tokens"] for c in calls],
                         [ea.get_audience_spec(l).max_tokens for l in LEVELS])
        self.assertEqual(len({c["messages"][0]["content"] for c in calls}), 3)


if __name__ == "__main__":
    unittest.main()
