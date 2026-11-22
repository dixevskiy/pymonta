"""
JSON serialization utilities for `pymonta`.
"""

import json
import logging
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)


def serialize(data: Any, json_path: str) -> None:
    """Serialize a Python object to JSON and write it to a file."""
    file = Path(json_path)
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        with open(file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError as e:
        LOGGER.error(f"Failed to write to {file}: {e}")
        raise


def deserialize(json_path: str) -> Any:
    """Load and parse a JSON object from a file."""
    file = Path(json_path)
    try:
        with open(file, "r", encoding="utf-8") as f:
            return json.load(f)
    except OSError as e:
        LOGGER.error(f"Failed to read or parse {file}: {e}")
        raise
