"""LinkML compiler: deterministic outputs, double-escaped RLIKE, governance SQL."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from kowhai_lakehouse.compiler import (
    CONTRACT_SPECS,
    compile_all,
    spark_sql_string_literal,
    split_sql_statements,
)

ROOT = Path(__file__).resolve().parents[1]
STORE_SQL = "store_id RLIKE '^KC-(AKL|WLG|CHC|ZQN)-[0-9]{2}$'"


@pytest.fixture(scope="module")
def compiled(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("proj")
    shutil.copytree(ROOT / "models", root / "models")
    compile_all(root)
    return root


def test_compile_is_deterministic_and_matches_committed(compiled: Path) -> None:
    for rel in [
        "generated/ldp_expectations.json",
        "generated/uc_governance.sql",
        "generated/pydantic_models.py",
        "generated/json_schema.json",
        "apps/barista-cockpit/generated/ldp_expectations.json",
        *[f"contracts/odcs/{s.filename}" for s in CONTRACT_SPECS],
    ]:
        assert (compiled / rel).read_text() == (ROOT / rel).read_text(), rel


def test_four_contracts_emitted(compiled: Path) -> None:
    names = sorted(p.name for p in (compiled / "contracts" / "odcs").glob("*.odcs.yaml"))
    assert names == [
        "gold_daily_store_weather_sales.odcs.yaml",
        "silver_fridge_telemetry.odcs.yaml",
        "silver_loyalty_members.odcs.yaml",
        "silver_orders.odcs.yaml",
    ]


def test_spark_literal_double_escapes_backslashes() -> None:
    assert spark_sql_string_literal(r"^[^@\s]+\.x$") == r"'^[^@\\s]+\\.x$'"
    assert spark_sql_string_literal("store's") == r"'store\'s'"


def test_expectations_registry(compiled: Path) -> None:
    reg = json.loads((compiled / "generated" / "ldp_expectations.json").read_text())
    assert set(reg) == {
        "silver_coffee.silver_weather_hourly",
        "silver_coffee.silver_orders",
        "silver_coffee.silver_fridge_telemetry",
        "silver_coffee.silver_loyalty_members",
        "gold_coffee.gold_daily_store_weather_sales",
    }
    loyalty = {r["name"]: r["sql"] for r in reg["silver_coffee.silver_loyalty_members"]["rules"]}
    assert loyalty["customer_email_pattern"] == (
        r"customer_email RLIKE '^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$'"
    )
    raw = (compiled / "generated" / "ldp_expectations.json").read_text()
    assert r"[^@\\\\s]" in raw  # JSON text carries the double-escaped backslash
    orders = {r["name"]: r["sql"] for r in reg["silver_coffee.silver_orders"]["rules"]}
    assert orders["store_id_pattern"] == STORE_SQL
    assert "member_id_not_null" not in orders  # optional
    assert orders["order_status_enum_values"] == "order_status IN ('PAID', 'REFUNDED', 'VOIDED')"
    fridge = {r["name"]: r["sql"] for r in reg["silver_coffee.silver_fridge_telemetry"]["rules"]}
    assert fridge["milk_temp_c_max_bound"] == "milk_temp_c <= 40.0"
    assert fridge["milk_temp_c_min_bound"] == "milk_temp_c >= -15.0"
    gold = reg["gold_coffee.gold_daily_store_weather_sales"]
    assert gold["primary_key"] == ["sales_date", "store_id"]
    gold_rules = {r["name"]: r["sql"] for r in gold["rules"]}
    assert gold_rules["iced_drink_share_pct_max_bound"] == (
        "(iced_drink_share_pct IS NULL OR iced_drink_share_pct <= 100.0)"
    )
    assert reg["silver_coffee.silver_orders"]["columns"]["quantity"] == "BIGINT"


def test_odcs_contract_shape(compiled: Path) -> None:
    doc = yaml.safe_load(
        (compiled / "contracts" / "odcs" / "silver_loyalty_members.odcs.yaml").read_text()
    )
    assert doc["apiVersion"] == "v3.1.0" and doc["kind"] == "DataContract"
    assert doc["servers"][0] == {
        "server": "databricks_workspace",
        "type": "databricks",
        "description": "Databricks Unity Catalog (Serverless).",
        "catalog": "workspace",
        "schema": "silver_coffee",
    }
    obj = doc["schema"][0]
    assert obj["physicalName"] == "silver_loyalty_members"
    email = next(p for p in obj["properties"] if p["name"] == "customer_email")
    assert email["classification"] == "confidential"
    assert "pii" in email["tags"]
    queries = [q["query"] for q in obj["quality"]]
    assert all(q.startswith("SELECT COUNT(*)") for q in queries)
    assert any(r"RLIKE '^[^@\\s]+@" in q for q in queries)


def test_uc_governance_sql(compiled: Path) -> None:
    sql = (compiled / "generated" / "uc_governance.sql").read_text()
    assert "${catalog}.governance_coffee.mask_pii_email" in sql
    for tbl in ("silver_loyalty_members", "silver_loyalty_members_history"):
        assert (
            f"ALTER TABLE ${{catalog}}.silver_coffee.{tbl} ALTER COLUMN customer_email "
            "SET MASK ${catalog}.governance_coffee.mask_pii_email;"
        ) in sql
    assert "bronze_coffee" not in sql.split("-- 2.")[0].split("ALTER TABLE", 1)[1]
    assert sql.count("\nWITH METRICS\nLANGUAGE YAML\nAS $$\n") == 2
    assert "CREATE OR REPLACE VIEW ${catalog}.gold_coffee.mv_daily_cafe_kpis" in sql
    assert "CREATE OR REPLACE VIEW ${catalog}.gold_coffee.mv_fridge_health_kpis" in sql
    assert "COMMENT ON TABLE ${catalog}.silver_coffee.silver_orders IS" in sql
    statements = split_sql_statements(sql)
    assert len(statements) == len([s for s in sql.split(";") if s.strip()])
    for stmt in statements:
        if "WITH METRICS" in stmt:
            body = stmt.split("$$")[1]
            spec = yaml.safe_load(body)
            assert spec["version"] == "1.1"
            assert re.match(r"\$\{catalog\}\.gold_coffee\.gold_", spec["source"])
            dims = {d["name"] for d in spec["dimensions"]}
            assert not dims & {m["name"] for m in spec["measures"]}


def test_split_sql_respects_quotes_and_dollars() -> None:
    sql = "SELECT 'a;b';\n-- c;d\nCREATE VIEW v AS $$\nx: 'y;z'\n$$;\n"
    assert split_sql_statements(sql) == ["SELECT 'a;b'", "CREATE VIEW v AS $$\nx: 'y;z'\n$$"]


def test_generated_pydantic_models_enforce_constraints() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "kowhai_generated_models", ROOT / "generated" / "pydantic_models.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    ok = dict(
        reading_id="R-1",
        store_id="KC-AKL-01",
        fridge_id="FRIDGE-01",
        recorded_at="2026-12-07T08:00:00Z",
        milk_temp_c=7.5,  # warm milk: valid data, business alert
        door_open_seconds=30,
        battery_pct=88.0,
    )
    mod.FridgeTelemetry(**ok)
    with pytest.raises(ValidationError):
        mod.FridgeTelemetry(**{**ok, "milk_temp_c": -99.0})
    with pytest.raises(ValidationError):
        mod.FridgeTelemetry(**{**ok, "store_id": "KC-SYD-01"})
