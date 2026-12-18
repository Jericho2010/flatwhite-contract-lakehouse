"""Governance table shapes compiled from models/linkml/kowhai_governance.yaml.

kowhai-compile writes ``generated/governance_tables.json`` next to this app, so the triage
form's allowed values and patterns come from the same LinkML enums as the Delta DDL.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from cockpit.config import APP_DIR

GOVERNANCE_TABLES_PATH = APP_DIR / "generated" / "governance_tables.json"
TRIAGE_TABLE = "governance_coffee.operator_triage_log"


def load_governance_tables() -> dict[str, Any]:
    return json.loads(GOVERNANCE_TABLES_PATH.read_text(encoding="utf-8"))


TRIAGE_COLUMNS: dict[str, dict[str, Any]] = {
    c["name"]: c for c in load_governance_tables()[TRIAGE_TABLE]["columns"]
}


def enum_literal(column: str) -> Any:
    """A ``Literal[...]`` type of the column's LinkML enum values."""
    values = tuple(TRIAGE_COLUMNS[column]["enum_values"])
    if not values:
        raise ValueError(f"{TRIAGE_TABLE}.{column} has no enum values")
    return Literal[values]  # type: ignore[valid-type]


def pattern(column: str) -> str:
    value = TRIAGE_COLUMNS[column]["pattern"]
    if not value:
        raise ValueError(f"{TRIAGE_TABLE}.{column} has no pattern")
    return value
