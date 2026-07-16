"""Estimación de costos OpenAI (USD) para métricas admin."""
from __future__ import annotations

import os

# Precios aproximados por 1M tokens (ajustables vía env)
_GPT_IN = float(os.getenv("COST_GPT_INPUT_PER_1M", "0.15"))
_GPT_OUT = float(os.getenv("COST_GPT_OUTPUT_PER_1M", "0.60"))
_EMBED = float(os.getenv("COST_EMBED_PER_1M", "0.02"))


def estimate_llm_cost(prompt_tokens: int, completion_tokens: int) -> float:
    return (prompt_tokens * _GPT_IN + completion_tokens * _GPT_OUT) / 1_000_000


def estimate_embed_cost(tokens: int) -> float:
    return tokens * _EMBED / 1_000_000


def estimate_total_cost(
    *,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    embed_tokens: int = 0,
) -> float:
    return estimate_llm_cost(prompt_tokens, completion_tokens) + estimate_embed_cost(embed_tokens)
