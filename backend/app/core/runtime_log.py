"""Logging ligero para producción/demo: sin ruido en consola salvo modo debug."""
from __future__ import annotations

import logging
import os

logger = logging.getLogger("bcrp_viz")


def configure_logging() -> None:
    level = logging.DEBUG if os.getenv("BCRP_DEBUG", "").lower() in ("1", "true", "yes") else logging.WARNING
    if not logging.getLogger().handlers:
        logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")
    logger.setLevel(level)


def debug(msg: str) -> None:
    logger.debug(msg)


def warn(msg: str) -> None:
    logger.warning(msg)
