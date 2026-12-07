from __future__ import annotations

from pathlib import Path

import yaml
from open_data_contract_standard.model import OpenDataContractStandard

from kowhai_lakehouse.odcs_validation import (
    load_odcs_json_schema,
    validate_contract,
)

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = ROOT / "contracts" / "odcs"


def test_all_four_contracts_pass_odcs_schema_and_model_validation() -> None:
    files = sorted(CONTRACTS.glob("*.odcs.yaml"))

    assert len(files) == 4
    schema = load_odcs_json_schema()
    for path in files:
        contract = yaml.safe_load(path.read_text(encoding="utf-8"))
        OpenDataContractStandard.model_validate(contract)
        assert validate_contract(path, schema) == [], path.name


def test_contracts_use_databricks_schemas_and_unqualified_table_names() -> None:
    files = sorted(CONTRACTS.glob("*.odcs.yaml"))

    assert len(files) == 4
    for path in files:
        contract = yaml.safe_load(path.read_text(encoding="utf-8"))

        assert contract["apiVersion"] == "v3.1.0", path.name
        assert contract["kind"] == "DataContract", path.name
        servers = [
            server for server in contract["servers"] if server.get("type") == "databricks"
        ]
        assert servers, path.name
        assert any(
            server.get("catalog") and server.get("schema") in {"silver_coffee", "gold_coffee"}
            for server in servers
        ), path.name

        tables = contract["schema"]
        assert tables, path.name
        for table in tables:
            assert table["physicalName"]
            assert "." not in table["physicalName"]
            sql_rules = [rule for rule in table.get("quality", []) if rule.get("type") == "sql"]
            assert sql_rules, path.name
            for rule in sql_rules:
                assert rule["query"].lstrip().upper().startswith("SELECT ")
                assert rule["mustBe"] == 0
