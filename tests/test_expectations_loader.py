"""Pipeline expectations loader (pure Python, no Spark)."""

from __future__ import annotations

from pipelines.coffee_medallion.expectations_loader import (
    allow_deletes,
    build_quarantine_filter,
    build_typed_select_exprs,
    build_violation_reason_expr,
    find_expectations_path,
    load_table_columns,
    load_table_expectations,
)


def test_finds_generated_registry() -> None:
    assert find_expectations_path().name == "ldp_expectations.json"


def test_loads_rules_and_columns() -> None:
    rules = load_table_expectations("silver_coffee.silver_fridge_telemetry")
    assert rules["fridge_id_pattern"] == "fridge_id RLIKE '^FRIDGE-[0-9]{2}$'"
    milk = sorted(sql for name, sql in rules.items() if name.startswith("milk_temp_c"))
    # physical sensor bounds only: warm milk (> 5.0C) is not a contract violation
    assert milk == ["milk_temp_c <= 40.0", "milk_temp_c >= -15.0", "milk_temp_c IS NOT NULL"]
    cols = load_table_columns("silver_coffee.silver_orders")
    assert list(cols)[:2] == ["order_id", "store_id"]
    assert build_typed_select_exprs({"q": "BIGINT"}) == ["try_cast(q AS BIGINT) AS q"]


def test_quarantine_helpers() -> None:
    rules = {"a_not_null": "a IS NOT NULL", "b_min": "b >= 1"}
    assert build_quarantine_filter(rules) == (
        "NOT (COALESCE((a IS NOT NULL), FALSE) AND COALESCE((b >= 1), FALSE))"
    )
    reason = build_violation_reason_expr(rules)
    assert reason.startswith("concat_ws('; ', CASE WHEN NOT COALESCE((a IS NOT NULL), FALSE)")
    assert build_quarantine_filter({}) == "FALSE"
    assert allow_deletes({"r": "x > 0"}) == {"r": "(cdc_op = 'DELETE' OR (x > 0))"}
