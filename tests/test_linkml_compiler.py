from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest
from linkml_runtime.utils.schemaview import SchemaView
from pydantic import ValidationError

from kowhai_lakehouse.compiler import compile_all

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "models" / "linkml" / "kowhai_enterprise.yaml"


def test_enterprise_schema_loads_with_expected_domain_classes() -> None:
    schema_view = SchemaView(str(SCHEMA))

    assert schema_view.schema.name == "kowhai_enterprise"
    assert {
        "CafeOrder",
        "FridgeTelemetry",
        "WeatherObservation",
        "LoyaltyMember",
        "DailyStoreWeatherSales",
    }.issubset(schema_view.all_classes())


def test_compile_all_is_deterministic(tmp_path: Path) -> None:
    project = tmp_path / "project"
    shutil.copytree(ROOT / "models" / "linkml", project / "models" / "linkml")

    first_outputs = compile_all(project)
    first_bytes = {name: path.read_bytes() for name, path in first_outputs.items()}
    second_outputs = compile_all(project)

    assert first_outputs.keys() == second_outputs.keys()
    assert {
        name: path.read_bytes() for name, path in second_outputs.items()
    } == first_bytes


def test_compiled_expectations_cover_silver_tables_and_escape_spark_regexes() -> None:
    expectations_path = ROOT / "generated" / "ldp_expectations.json"
    expectations_text = expectations_path.read_text(encoding="utf-8")
    expectations = json.loads(expectations_text)
    expected_tables = {
        "silver_coffee.silver_orders",
        "silver_coffee.silver_fridge_telemetry",
        "silver_coffee.silver_loyalty_members",
        "silver_coffee.silver_weather_hourly",
    }

    assert expected_tables.issubset(expectations)
    email_rules = [
        rule["sql"]
        for rule in expectations["silver_coffee.silver_loyalty_members"]["rules"]
        if "customer_email RLIKE" in rule["sql"]
    ]
    assert len(email_rules) == 1
    assert r"\\s" in email_rules[0]
    assert r"\\." in email_rules[0]
    assert r"\\\\" in expectations_text


def test_compiled_uc_governance_masks_only_silver_and_defines_metric_views() -> None:
    sql = (ROOT / "generated" / "uc_governance.sql").read_text(encoding="utf-8")
    mask_statements = [
        line
        for line in sql.splitlines()
        if "SET MASK" in line.upper() and "mask_pii_email" in line
    ]

    assert "mask_pii_email" in sql
    assert mask_statements
    assert all(".silver_coffee." in line for line in mask_statements)
    assert not any(".bronze_coffee." in line for line in mask_statements)
    assert "mv_daily_cafe_kpis" in sql
    assert "mv_fridge_health_kpis" in sql


def test_generated_pydantic_models_import_and_validate_records() -> None:
    model_path = ROOT / "generated" / "pydantic_models.py"
    spec = importlib.util.spec_from_file_location("kowhai_generated_models", model_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    valid_order = module.CafeOrder(
        order_id="ORD-TEST-001",
        store_id="KC-AKL-01",
        member_id=None,
        ordered_at="2026-03-15T07:00:00+13:00",
        drink_category="HOT_ESPRESSO",
        item_name="Flat White",
        quantity=1,
        unit_price_nzd=5.5,
        order_total_nzd=5.5,
        order_status="PAID",
    )
    assert valid_order.order_id == "ORD-TEST-001"

    with pytest.raises(ValidationError):
        module.CafeOrder(
            order_id="ORD-TEST-002",
            store_id="POPUP_99",
            member_id=None,
            ordered_at="2026-03-15T07:00:00+13:00",
            drink_category="HOT_ESPRESSO",
            item_name="Flat White",
            quantity=999,
            unit_price_nzd=5.5,
            order_total_nzd=-45.0,
            order_status="PAID",
        )
