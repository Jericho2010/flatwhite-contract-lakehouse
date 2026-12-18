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
    check_store_code_patterns,
    compile_all,
    compile_equals_expression,
    load_model,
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
        "generated/governance_tables.json",
        "apps/barista-cockpit/generated/ldp_expectations.json",
        "apps/barista-cockpit/generated/governance_tables.json",
        *[f"contracts/odcs/{p.name}" for p in (ROOT / "contracts" / "odcs").glob("*.yaml")],
    ]:
        assert (compiled / rel).read_text() == (ROOT / rel).read_text(), rel


def test_six_contracts_emitted(compiled: Path) -> None:
    names = sorted(p.name for p in (compiled / "contracts" / "odcs").glob("*.odcs.yaml"))
    assert names == [
        "gold_daily_store_weather_sales.odcs.yaml",
        "gold_fridge_cold_chain_alerts.odcs.yaml",
        "silver_fridge_telemetry.odcs.yaml",
        "silver_loyalty_members.odcs.yaml",
        "silver_orders.odcs.yaml",
        "silver_weather_hourly.odcs.yaml",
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
        "gold_coffee.gold_fridge_cold_chain_alerts",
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


def test_table_and_contract_specs_come_from_linkml_annotations() -> None:
    model = load_model(ROOT)
    assert [t.fqn for t in model.tables] == [
        "silver_coffee.silver_weather_hourly",
        "silver_coffee.silver_orders",
        "silver_coffee.silver_fridge_telemetry",
        "silver_coffee.silver_loyalty_members",
        "gold_coffee.gold_daily_store_weather_sales",
        "gold_coffee.gold_fridge_cold_chain_alerts",
    ]
    by_id = {c.contract_id: c for c in model.contracts}
    orders = by_id["kowhai-silver-orders"]
    assert (orders.filename, orders.freshness_minutes, orders.version) == (
        "silver_orders.odcs.yaml",
        15,
        "1.1.0",
    )
    gold = next(t for t in model.tables if t.schema_name == "gold_coffee")
    assert gold.object_type == "materialized_view"
    assert gold.primary_key == ("sales_date", "store_id")
    loyalty = next(t for t in model.tables if t.class_name == "LoyaltyMember")
    assert loyalty.masked_siblings == ("silver_loyalty_members_history",)
    assert [mv["name"] for mv in model.metric_views] == [
        "mv_daily_cafe_kpis",
        "mv_fridge_health_kpis",
    ]


def test_cold_chain_threshold_is_a_single_model_constant(compiled: Path) -> None:
    model = load_model(ROOT)
    assert model.constants["cold_chain_threshold_c"] == "5.0"
    models_text = "\n".join(p.read_text() for p in (ROOT / "models").rglob("*.yaml"))
    assert "5.0C" not in models_text  # descriptions use the {cold_chain_threshold_c} placeholder
    reg = json.loads((compiled / "generated" / "ldp_expectations.json").read_text())
    assert all(t["constants"] == model.constants for t in reg.values())
    sql = (compiled / "generated" / "uc_governance.sql").read_text()
    assert "milk_temp_c > 5.0C" in sql and "{cold_chain_threshold_c}" not in sql
    gold_src = (ROOT / "src" / "pipelines" / "coffee_medallion" / "gold_marts.py").read_text()
    assert "COLD_CHAIN_THRESHOLD_C = 5.0" not in gold_src


def test_store_code_pattern_drift_fails_compile(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "models", tmp_path / "models")
    pos = tmp_path / "models" / "linkml" / "kowhai_pos_iot.yaml"
    text = pos.read_text()
    pos.write_text(text.replace("^KC-(AKL|WLG|CHC|ZQN)-[0-9]{2}$", "^KC-[A-Z]{3}-[0-9]{2}$", 1))
    with pytest.raises(ValueError, match="differs from StoreId"):
        compile_all(tmp_path)
    check_store_code_patterns(load_model(ROOT).sv)  # the real model is consistent


def test_governance_tables_compiled_from_linkml(compiled: Path) -> None:
    sql = (compiled / "generated" / "uc_governance.sql").read_text()
    # Same columns, types and nullability the bootstrap notebook used to hand-write.
    assert (
        "CREATE TABLE IF NOT EXISTS ${catalog}.governance_coffee.contract_audit_results (\n"
        "    run_id STRING NOT NULL,\n    executed_at TIMESTAMP NOT NULL,\n"
        "    catalog_name STRING NOT NULL,\n    contract_id STRING NOT NULL,\n"
        "    contract_file STRING NOT NULL,\n    passed BOOLEAN NOT NULL,\n"
        "    checks_total INT NOT NULL,\n    checks_failed INT NOT NULL,\n"
        "    summary STRING\n) USING DELTA"
    ) in sql
    assert (
        "CREATE TABLE IF NOT EXISTS ${catalog}.governance_coffee.operator_triage_log (\n"
        "    triage_id STRING NOT NULL,\n    triaged_at TIMESTAMP NOT NULL,\n"
        "    exception_id STRING NOT NULL,\n    entity_type STRING NOT NULL,\n"
        "    entity_id STRING NOT NULL,\n    store_id STRING,\n"
        "    severity STRING NOT NULL,\n    disposition STRING NOT NULL,\n"
        "    operator_note STRING,\n    triaged_by STRING NOT NULL\n) USING DELTA"
    ) in sql
    # Governance DDL runs before anything else touches those tables.
    assert sql.index("operator_triage_log (") < sql.index("SET MASK")
    gov = json.loads((compiled / "generated" / "governance_tables.json").read_text())
    assert set(gov) == {
        "governance_coffee.contract_audit_results",
        "governance_coffee.operator_triage_log",
    }
    # Governance tables get no contract and no pipeline expectations.
    reg = json.loads((compiled / "generated" / "ldp_expectations.json").read_text())
    assert not any(k.startswith("governance_coffee.") for k in reg)
    contracts = {p.name for p in (compiled / "contracts" / "odcs").glob("*.yaml")}
    assert not any("audit" in n or "triage" in n for n in contracts)


def test_contracts_carry_a_checkable_freshness_sla(compiled: Path) -> None:
    for path in (compiled / "contracts" / "odcs").glob("*.odcs.yaml"):
        doc = yaml.safe_load(path.read_text())
        (sla,) = doc["slaProperties"]
        assert sla["property"] == "latency" and sla["unit"] == "minutes", path.name
        assert sla["element"] == doc["schema"][0]["physicalName"], path.name
    alerts = yaml.safe_load(
        (compiled / "contracts" / "odcs" / "gold_fridge_cold_chain_alerts.odcs.yaml").read_text()
    )
    obj = alerts["schema"][0]
    assert obj["physicalType"] == "materialized-view"
    assert "5.0C" in obj["description"]
    props = {p["name"]: p for p in obj["properties"]}
    assert props["cold_chain_alert_flag"]["physicalType"] == "INT"
    assert props["reading_id"]["primaryKey"] is True


def test_cross_field_and_referential_rules(compiled: Path) -> None:
    reg = json.loads((compiled / "generated" / "ldp_expectations.json").read_text())
    rules = {r["name"]: r for r in reg["silver_coffee.silver_orders"]["rules"]}
    total = rules["order_total_matches_lines"]
    assert total["sql"] == "ABS(order_total_nzd - (quantity * unit_price_nzd)) <= 0.01"
    assert (total["action"], total["column"], total["dimension"]) == (
        "warn",
        "order_total_nzd",
        "accuracy",
    )
    assert total["source_rule"] == "equals_expression:{quantity} * {unit_price_nzd}"
    assert rules["store_id_pattern"]["action"] == "drop"

    doc = yaml.safe_load((compiled / "contracts" / "odcs" / "silver_orders.odcs.yaml").read_text())
    obj = doc["schema"][0]
    quality = {q["name"]: q for q in obj["quality"]}
    assert quality["silver_orders_order_total_matches_lines"]["severity"] == "warning"
    assert quality["silver_orders_store_id_pattern"]["severity"] == "error"
    ref = quality["silver_orders_member_id_references_silver_loyalty_members"]
    assert ref["severity"] == "warning" and ref["dimension"] == "consistency"
    assert "NOT EXISTS (SELECT 1 FROM silver_loyalty_members r" in ref["query"]
    member = next(p for p in obj["properties"] if p["name"] == "member_id")
    assert member["relationships"] == [
        {"type": "foreignKey", "to": "silver_loyalty_members.member_id"}
    ]


@pytest.mark.parametrize(
    ("expression", "message"),
    [
        ("{quantity} * {nope}", "unknown slots"),
        ("{quantity}; DROP TABLE x", "may only use"),
        ("1 + 2", "may only use"),
    ],
)
def test_equals_expression_is_validated(expression: str, message: str) -> None:
    slots = {"quantity": object(), "unit_price_nzd": object()}
    with pytest.raises(ValueError, match=message):
        compile_equals_expression(expression, slots)  # type: ignore[arg-type]
    assert compile_equals_expression("({quantity} * {unit_price_nzd})", slots) == (
        "(quantity * unit_price_nzd)"
    )
