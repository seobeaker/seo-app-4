"""Loads rules.toml (thresholds, weights, labels) once."""
from __future__ import annotations

import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Any

RULES_PATH = Path(__file__).with_name("rules.toml")


@lru_cache
def get_rules() -> dict[str, Any]:
    with RULES_PATH.open("rb") as f:
        return tomllib.load(f)
