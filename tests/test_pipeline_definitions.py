from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPELINE_DIR = ROOT / "src" / "pipelines" / "coffee_medallion"


def _parse_pipeline(filename: str) -> ast.Module:
    return ast.parse((PIPELINE_DIR / filename).read_text(encoding="utf-8"))


def _call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Attribute):
        prefix = _call_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    if isinstance(node, ast.Name):
        return node.id
    return None


def _decorator_calls(tree: ast.Module, name: str) -> list[ast.Call]:
    return [
        decorator
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        for decorator in node.decorator_list
        if isinstance(decorator, ast.Call) and _call_name(decorator) == name
    ]


def test_pipeline_modules_use_pyspark_pipelines() -> None:
    for filename in (
        "bronze_ingestion.py",
        "silver_governed.py",
        "gold_marts.py",
        "expectations_loader.py",
    ):
        tree = _parse_pipeline(filename)
        has_pipeline_import = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "pyspark"
            and any(alias.name == "pipelines" for alias in node.names)
            for node in ast.walk(tree)
        )
        if filename == "expectations_loader.py":
            assert not has_pipeline_import
            continue
        assert has_pipeline_import, filename


def test_silver_has_generated_expectations_and_quarantine_tables() -> None:
    tree = _parse_pipeline("silver_governed.py")

    assert _decorator_calls(tree, "dp.expect_all_or_drop")
    table_names = {
        keyword.value.value
        for call in _decorator_calls(tree, "dp.table")
        for keyword in call.keywords
        if keyword.arg == "name" and isinstance(keyword.value, ast.Constant)
    }
    assert "silver_coffee.quarantine_orders" in table_names
    assert "silver_coffee.quarantine_fridge_telemetry" in table_names
    assert "silver_coffee.quarantine_weather_hourly" in table_names
    assert "silver_coffee.silver_orders" in table_names
    assert "silver_coffee.silver_fridge_telemetry" in table_names


def test_loyalty_pipeline_defines_auto_cdc_scd1_and_scd2() -> None:
    tree = _parse_pipeline("silver_governed.py")
    cdc_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _call_name(node) == "dp.create_auto_cdc_flow"
    ]
    scd_types = {
        keyword.value.value
        for call in cdc_calls
        for keyword in call.keywords
        if keyword.arg == "stored_as_scd_type"
        and isinstance(keyword.value, ast.Constant)
    }

    assert scd_types == {1, 2}


def test_gold_defines_materialized_views() -> None:
    tree = _parse_pipeline("gold_marts.py")
    view_names = {
        keyword.value.value
        for call in _decorator_calls(tree, "dp.materialized_view")
        for keyword in call.keywords
        if keyword.arg == "name" and isinstance(keyword.value, ast.Constant)
    }

    assert "gold_coffee.gold_daily_store_weather_sales" in view_names
    assert "gold_coffee.gold_fridge_cold_chain_alerts" in view_names


def test_silver_applies_warn_rules_without_dropping() -> None:
    src = (ROOT / "src" / "pipelines" / "coffee_medallion" / "silver_governed.py").read_text()
    assert 'rules_by_action(spec, "drop")' in src and 'rules_by_action(spec, "warn")' in src
    assert "dp.expect_all(rules) if rules else" in src
    for table in ("_WEATHER", "_ORDER", "_FRIDGE", "_LOYALTY"):
        assert f"@_expect_warn({table}_WARN)" in src
