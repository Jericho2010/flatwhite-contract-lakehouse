"""ODCS v3.1.0 offline validation (official JSON Schema + pydantic + house rules)."""

from __future__ import annotations

from pathlib import Path

import yaml

from kowhai_lakehouse.odcs_validation import validate_all, validate_contract

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = ROOT / "contracts" / "odcs"


def test_all_committed_contracts_are_valid() -> None:
    results = validate_all(CONTRACTS)
    assert len(results) == 6
    assert results == {name: [] for name in results}


def _mutate(tmp_path: Path, fn) -> list[str]:
    doc = yaml.safe_load((CONTRACTS / "silver_orders.odcs.yaml").read_text())
    fn(doc)
    path = tmp_path / "x.odcs.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    return validate_contract(path)


def test_rejects_unknown_top_level_field(tmp_path: Path) -> None:
    assert _mutate(tmp_path, lambda d: d.update(bogus=1))


def test_rejects_qualified_physical_name(tmp_path: Path) -> None:
    def fn(d):
        d["schema"][0]["physicalName"] = "workspace.silver_coffee.silver_orders"

    assert any("unqualified" in e for e in _mutate(tmp_path, fn))


def test_rejects_single_escaped_rlike(tmp_path: Path) -> None:
    def fn(d):
        d["schema"][0]["quality"][0]["query"] = (
            r"SELECT COUNT(*) FROM silver_orders WHERE NOT (x RLIKE '^\s+$')"
        )

    assert any("double-escaped" in e for e in _mutate(tmp_path, fn))


def test_rejects_unknown_severity(tmp_path: Path) -> None:
    def fn(d):
        d["schema"][0]["quality"][0]["severity"] = "fatal"

    assert any("severity must be error or warning" in e for e in _mutate(tmp_path, fn))
