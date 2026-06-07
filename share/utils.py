"""Shared utilities for investment training tools.

Zero external dependencies — uses only stdlib.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import math
import sys
from pathlib import Path
from typing import Any


def setup_logging(name: str, level: int = logging.INFO) -> logging.Logger:
    """Create a logger with consistent formatting."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)-5s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        ))
        logger.addHandler(handler)
        logger.setLevel(level)
    return logger


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON from file. Handles UTF-8 BOM (utf-8-sig) for backward compatibility."""
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_json(path: Path, data: dict[str, Any]) -> None:
    """Save JSON to file ensuring parent directory exists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8-sig")


def to_float(value: Any, default: float | None = None) -> float | None:
    """Safely convert a value to float.

    Returns *default* if the value is None, NaN, Inf, or not convertible.
    Only catches ValueError and TypeError — lets other exceptions propagate.
    """
    if value is None:
        return default
    try:
        result = float(value)
    except (ValueError, TypeError):
        return default
    if math.isnan(result) or math.isinf(result):
        return default
    return result


def epoch(date_str: str) -> int:
    """Convert YYYY-MM-DD string to Unix timestamp."""
    d = dt.datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc)
    return int(d.timestamp())


class StateManager:
    """Persistent state for tracking last run and incremental collection."""

    def __init__(self, path: Path):
        self._path = path

    def read(self) -> dict[str, Any]:
        if self._path.exists():
            return load_json(self._path)
        return {}

    def write(self, data: dict[str, Any]) -> None:
        save_json(self._path, data)
