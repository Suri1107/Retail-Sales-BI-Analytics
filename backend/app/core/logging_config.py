"""Structured logging and secret-safe diagnostic utilities."""

import logging
import sys
from backend.app.core.config import settings


def configure_logging() -> logging.Logger:
    """Initializes consistent application logging without duplicate handlers."""
    level_name = (settings.LOG_LEVEL or "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    root = logging.getLogger("retail_bi")
    if not root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
        handler.setFormatter(formatter)
        root.addHandler(handler)
    root.setLevel(level)
    root.propagate = False
    return root


app_logger = configure_logging()
