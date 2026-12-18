"""LinkML glass box: show each compiled rule next to the LinkML slot it came from."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from cockpit.config import APP_DIR


def _expectations_path() -> Path | None:
    env = os.environ.get("KOWHAI_EXPECTATIONS_PATH", "").strip()
    for candidate in (
        Path(env) if env else None,
        APP_DIR.parents[1] / "generated" / "ldp_expectations.json",  # repo checkout
        APP_DIR / "generated" / "ldp_expectations.json",  # copy deployed with the app
    ):
        if candidate is not None and candidate.is_file():
            return candidate
    return None


_DELTA_TO_LINKML = {
    "STRING": "string",
    "BIGINT": "integer",
    "DOUBLE": "float",
    "TIMESTAMP": "datetime",
    "DATE": "date",
    "BOOLEAN": "boolean",
}


def _slot_yaml(column: str, delta_type: str, comment: str, rules: list[dict]) -> str:
    """Render the LinkML slot definition that the compiled rules came from."""
    lines = [f"{column}:"]
    enum_rule = next((r for r in rules if r["source_rule"].startswith("enum:")), None)
    rng = (
        enum_rule["source_rule"].split(":", 1)[1]
        if enum_rule
        else _DELTA_TO_LINKML.get(delta_type, "string")
    )
    lines.append(f"  range: {rng}")
    lines.append(
        f"  required: {'true' if any(r['source_rule'] == 'required' for r in rules) else 'false'}"
    )
    for r in rules:
        kind, _, value = r["source_rule"].partition(":")
        if kind == "pattern":
            lines.append(f"  pattern: '{value}'")
        elif kind in ("minimum_value", "maximum_value"):
            lines.append(f"  {kind}: {value}")
    slot_kinds = ("required", "pattern", "enum", "minimum_value", "maximum_value")
    slot_rules = [r for r in rules if r["source_rule"].partition(":")[0] in slot_kinds]
    if any(r.get("action") == "warn" for r in slot_rules):
        lines.append("  annotations:")
        lines.append("    on_violation: warn")
    lines.append(f"  description: {comment}")
    for r in rules:
        kind, _, value = r["source_rule"].partition(":")
        if kind == "equals_expression":
            # Cross-field rules live on the class, not the slot: show where they come from.
            lines.append(f"# class rule {r['name']}:")
            lines.append(f"#   {column}: {{equals_expression: '{value}'}}")
    return "\n".join(lines)


def load_glass_box_rules() -> dict[str, Any]:
    path = _expectations_path()
    if path is None:
        return {"source": None, "tables": []}
    registry = json.loads(path.read_text(encoding="utf-8"))
    tables = []
    for fqn, spec in registry.items():
        slots = []
        for col, delta_type in spec["columns"].items():
            col_rules = [r for r in spec["rules"] if r["column"] == col]
            slots.append(
                {
                    "column": col,
                    "physical_type": delta_type,
                    "description": spec.get("column_comments", {}).get(col, ""),
                    "linkml_yaml": _slot_yaml(
                        col, delta_type, spec.get("column_comments", {}).get(col, ""), col_rules
                    ),
                    "spark_rules": [
                        {
                            "name": r["name"],
                            "sql": r["sql"],
                            "source_rule": r["source_rule"],
                            "action": r.get("action", "drop"),
                        }
                        for r in col_rules
                    ],
                }
            )
        tables.append(
            {
                "table": fqn,
                "class_name": spec["class_name"],
                "description": spec.get("table_comment", ""),
                "primary_key": spec.get("primary_key", []),
                "rule_count": len(spec["rules"]),
                "slots": slots,
            }
        )
    return {"source": "generated/ldp_expectations.json", "tables": tables}
