"""Cliente OpenAI simulado para probar la ruta con LLM sin red.

Responde según el nombre del JSON Schema pedido (salidas estructuradas):

- ``marco_consulta`` → etapa de comprensión (``QueryFrame``);
- ``seleccion_series`` → etapa de selección (recibe el esquema con el ``enum`` de
  candidatas y puede elegir con una función);
- ``periodo_entidad`` (Responses API con ``web_search``) → resolución de periodos. El
  resolvedor hace dos consultas independientes: ``period`` puede ser un dict (misma
  respuesta para ambas), una lista (una respuesta por llamada, en orden) o una función
  que recibe los argumentos de la llamada. ``period_pages`` son las páginas que la
  búsqueda «consultó» (``web_search_call.action.sources``).

Cada llamada queda registrada en ``calls`` (tipo, mensajes y esquema) para verificar,
por ejemplo, que el prompt no lleva códigos de series o que hubo como máximo dos
llamadas de planificación.
"""
from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, Callable, Optional, Union


def _usage(n: int = 10) -> SimpleNamespace:
    return SimpleNamespace(prompt_tokens=n, completion_tokens=n, total_tokens=2 * n,
                           input_tokens=n, output_tokens=n)


def frame_data(conceptos: list[dict], *, en_dominio: bool = True, relacion: str = "",
               tipo: str = "", desde: str = "", hasta: str = "", expresion: str = "",
               panorama: bool = False, interpretacion: str = "") -> dict:
    """Respuesta válida del esquema ``marco_consulta`` (campos omitidos = vacíos)."""
    base = {"mencion": "", "indicador": "", "es_tema": False, "moneda": "", "departamentos": [],
            "desglose_regional": False, "frecuencia": "", "tipo_valor": "", "componente": "",
            "lectura": ""}
    return {
        "en_dominio": en_dominio,
        "panorama_general": panorama,
        "conceptos": [{**base, **c} for c in conceptos],
        "relacion": relacion,
        "tipo_analisis": tipo,
        "periodo": {"desde": desde, "hasta": hasta, "expresion_entidad": expresion},
        "audiencia": "",
        "interpretacion": interpretacion,
    }


Selector = Callable[[list[str], str], dict]


class FakeOpenAI:
    """Sustituto de ``AsyncOpenAI`` con ``chat.completions`` y ``responses``."""

    def __init__(self, *, frame: Optional[dict] = None,
                 selection: Union[dict, Selector, None] = None,
                 period: Union[dict, list, Callable, None] = None,
                 period_error: Optional[Exception] = None,
                 period_pages: Optional[list[str]] = None):
        self.frame = frame
        self.selection = selection
        self.period = period
        self.period_error = period_error
        self.period_pages = period_pages if period_pages is not None else [
            "https://fuente-uno.org/periodo", "https://www.fuente-dos.gob.pe/nota",
        ]
        self._period_i = 0
        self.calls: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._chat))
        self.responses = SimpleNamespace(create=self._responses)
        self.embeddings = SimpleNamespace(create=self._embeddings)

    async def _chat(self, **kw):
        fmt = kw.get("response_format") or {}
        schema = (fmt.get("json_schema") or {})
        name = schema.get("name", "")
        self.calls.append({"kind": name, "messages": kw.get("messages"), "schema": schema})
        if name == "marco_consulta":
            data = self.frame
        elif name == "seleccion_series":
            if callable(self.selection):
                enum = (schema["schema"]["properties"]["selecciones"]["items"]["properties"]
                        ["codigos"]["items"]["enum"])
                user = kw["messages"][-1]["content"]
                data = self.selection(enum, user)
            else:
                data = self.selection
        elif name == "periodo_entidad":
            data = self.period
        else:
            raise AssertionError(f"llamada inesperada: {name}")
        if data is None:
            raise AssertionError(f"sin respuesta simulada para {name}")
        content = json.dumps(data, ensure_ascii=False)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
                               usage=_usage())

    async def _responses(self, **kw):
        self.calls.append({"kind": "periodo_entidad_web", "tools": kw.get("tools"),
                           "input": kw.get("input"), "include": kw.get("include")})
        if self.period_error is not None:
            raise self.period_error
        data = self.period
        if callable(data):
            data = data(kw)
        elif isinstance(data, list):
            data = data[min(self._period_i, len(data) - 1)]
            self._period_i += 1
        if data is None:
            raise AssertionError("sin respuesta simulada para el periodo")
        search = SimpleNamespace(type="web_search_call", action=SimpleNamespace(
            type="search", sources=[SimpleNamespace(url=u, title="") for u in self.period_pages]))
        return SimpleNamespace(output_text=json.dumps(data, ensure_ascii=False),
                               output=[search], usage=_usage(50))

    async def _embeddings(self, **kw):
        raise AssertionError("las pruebas no usan embeddings")

    def kinds(self) -> list[str]:
        return [c["kind"] for c in self.calls]


def first_candidates(enum: list[str], user: str) -> dict:
    """Selección que toma, por concepto, la primera candidata de su lista (la mejor
    según los metadatos), como haría un modelo obediente."""
    import re

    selecciones = []
    concept, maximo, rows = -1, 1, 0
    for line in user.splitlines():
        if line.startswith("Concepto "):
            concept = int(line.split()[1].rstrip(":"))
            m = re.search(r"máximo (\d+) serie", line)
            maximo, rows = (int(m.group(1)) if m else 1), -1
        elif line.startswith("codigo|"):
            rows = 0
        elif rows >= 0 and "|" in line and rows < maximo:
            code = line.split("|", 1)[0]
            if rows == 0:
                selecciones.append({"concepto": concept, "codigos": [code],
                                    "justificacion": "primeras candidatas"})
            else:
                selecciones[-1]["codigos"].append(code)
            rows += 1
    return {"selecciones": selecciones, "tipo_analisis": "", "explicacion": "Selección simulada.",
            "aclarar": False, "concepto_a_aclarar": -1}


def sin_fechas_en_cache(path) -> bool:
    """La caché de periodos (archivo) no guarda ninguna fecha: a lo sumo, entradas de
    «no verificado» de corta duración."""
    if not path.exists():
        return True
    return all(v.get("unresolved") for v in json.loads(path.read_text(encoding="utf-8")).values())


def install(monkeypatch, client: FakeOpenAI) -> FakeOpenAI:
    """Activa la ruta con LLM con el cliente simulado (sin RAG denso ni red)."""
    import app.analysis.rag as rag
    from app.nlq import llm_orchestrator as orch

    monkeypatch.setattr(orch, "is_openai_available", lambda: True)
    monkeypatch.setattr(orch, "get_openai_client", lambda: client)
    monkeypatch.setattr(rag, "is_rag_available", lambda: False)
    return client
