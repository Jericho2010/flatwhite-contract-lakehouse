"""Load LinkML-compiled Spark SQL expectations for Lakeflow Declarative Pipelines.

Pure Python (no Spark import) so it is unit-testable locally.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

EXPECTATIONS_ENV_VAR = "KOWHAI_EXPECTATIONS_PATH"
_RELATIVE = Path("generated") / "ldp_expectations.json"


def find_expectations_path(explicit_path: Path | None = None) -> Path:
    """Locate generated/ldp_expectations.json across local, test and bundle layouts."""
    if explicit_path is not None:
        if Path(explicit_path).is_file():
            return Path(explicit_path)
        raise FileNotFoundError(f"Explicit expectations path not found: {explicit_path}")

    candidates: list[Path] = []
    env_val = os.environ.get(EXPECTATIONS_ENV_VAR, "").strip()
    if env_val:
        candidates.append(Path(env_val))
    here = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd().resolve()
    for root in (here, *here.parents, Path.cwd().resolve(), *Path.cwd().resolve().parents):
        candidates.append(root / _RELATIVE)
    # Packaged copy shipped inside the wheel (see pyproject force-include).
    candidates.append(here / "ldp_expectations.json")

    for candidate in candidates:
        if candidate.is_file():
            return candidate
    searched = ", ".join(str(p) for p in candidates)
    raise FileNotFoundError(
        f"Could not locate generated/ldp_expectations.json; searched: {searched}"
    )


def load_all_expectations(path: Path | None = None) -> dict[str, Any]:
    """Load the full LinkML-compiled expectations registry keyed by ``schema.table``."""
    return json.loads(find_expectations_path(path).read_text(encoding="utf-8"))


def load_table_spec(table_fqn: str, path: Path | None = None) -> dict[str, Any]:
    registry = load_all_expectations(path)
    if table_fqn not in registry:
        raise KeyError(f"No compiled LinkML expectations registered for table: {table_fqn}")
    return registry[table_fqn]


def rules_by_action(spec: dict[str, Any], action: str) -> dict[str, str]:
    """``{rule_name: sql}`` for one action: ``drop`` (reject the row) or ``warn`` (keep it and
    record the violation in the pipeline's expectation metrics)."""
    return {r["name"]: r["sql"] for r in spec["rules"] if r.get("action", "drop") == action}


def load_table_expectations(table_fqn: str, path: Path | None = None) -> dict[str, str]:
    """Return ``{rule_name: spark_sql_expression}`` for a governed table."""
    return {rule["name"]: rule["sql"] for rule in load_table_spec(table_fqn, path)["rules"]}


def load_table_columns(table_fqn: str, path: Path | None = None) -> dict[str, str]:
    """Return ordered ``{column: delta_physical_type}`` for a governed table."""
    return dict(load_table_spec(table_fqn, path)["columns"])


def build_quarantine_filter(rules: dict[str, str]) -> str:
    """Spark SQL predicate selecting rows that fail at least one expectation."""
    if not rules:
        return "FALSE"
    combined = " AND ".join(f"COALESCE(({sql}), FALSE)" for sql in rules.values())
    return f"NOT ({combined})"


def build_violation_reason_expr(rules: dict[str, str]) -> str:
    """Spark SQL expression listing every violated expectation name, '; '-separated."""
    if not rules:
        return "''"
    parts = [
        f"CASE WHEN NOT COALESCE(({sql}), FALSE) THEN '{name}' END" for name, sql in rules.items()
    ]
    return f"concat_ws('; ', {', '.join(parts)})"


def build_typed_select_exprs(columns: dict[str, str]) -> list[str]:
    """``try_cast`` each contract column to its Delta type (ANSI-safe on Serverless).

    A malformed value becomes NULL and is then dropped/quarantined by the not-null rule
    instead of failing the whole pipeline update.
    """
    return [f"try_cast({col} AS {dtype}) AS {col}" for col, dtype in columns.items()]


def allow_deletes(rules: dict[str, str], op_column: str = "cdc_op") -> dict[str, str]:
    """Let CDC DELETE tombstones (which may carry only the key) pass every rule."""
    return {name: f"({op_column} = 'DELETE' OR ({sql}))" for name, sql in rules.items()}
