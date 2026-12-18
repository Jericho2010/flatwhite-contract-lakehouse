"""Contract semver gate: classification and version checks (pure functions)."""

from __future__ import annotations

import copy
import subprocess
from pathlib import Path

import pytest
import yaml

from kowhai_lakehouse.contract_diff import (
    bump_level,
    check_contract,
    classify,
    load_base_contracts,
)

ROOT = Path(__file__).resolve().parents[1]
ORDERS = yaml.safe_load((ROOT / "contracts" / "odcs" / "silver_orders.odcs.yaml").read_text())


def _props(doc: dict) -> dict:
    return {p["name"]: p for p in doc["schema"][0]["properties"]}


def _edit(fn) -> dict:
    doc = copy.deepcopy(ORDERS)
    fn(doc)
    return doc


def test_identical_contract_needs_nothing() -> None:
    assert classify(ORDERS, copy.deepcopy(ORDERS)).level == "none"


@pytest.mark.parametrize(
    ("edit", "level"),
    [
        (lambda d: d["schema"][0]["properties"].pop(), "major"),  # column removed
        (lambda d: _props(d)["quantity"].update(physicalType="INT"), "major"),
        (lambda d: _props(d)["member_id"].update(required=True), "major"),
        (lambda d: _props(d)["quantity"]["logicalTypeOptions"].update(maximum=99), "major"),
        (lambda d: d["servers"][0].update(schema="silver_x"), "major"),
        (
            lambda d: d["schema"][0]["properties"].append(
                {"name": "loyalty_points", "logicalType": "integer", "required": False}
            ),
            "minor",
        ),
        (lambda d: d["schema"][0]["quality"].pop(), "minor"),
        (lambda d: d["schema"][0]["quality"][0].update(severity="warning"), "minor"),
        (lambda d: d["slaProperties"][0].update(value=5), "minor"),
        (lambda d: _props(d)["member_id"].pop("relationships"), "minor"),
        (lambda d: _props(d)["quantity"].update(description="How many."), "patch"),
        (lambda d: d["description"].update(purpose="New words."), "patch"),
        (lambda d: d["schema"][0]["quality"][0].update(description="Reworded."), "patch"),
    ],
)
def test_classify_levels(edit, level: str) -> None:
    assert classify(ORDERS, _edit(edit)).level == level


def test_bump_level() -> None:
    assert bump_level("1.0.0", "1.0.0") == "none"
    assert bump_level("1.0.0", "1.0.1") == "patch"
    assert bump_level("1.0.3", "1.1.0") == "minor"
    assert bump_level("1.4.2", "2.0.0") == "major"
    with pytest.raises(ValueError, match="backwards"):
        bump_level("1.1.0", "1.0.9")
    with pytest.raises(ValueError, match="MAJOR.MINOR.PATCH"):
        bump_level("1.0", "1.1")


def test_check_contract_requires_a_big_enough_bump() -> None:
    removed = _edit(lambda d: d["schema"][0]["properties"].pop())
    ok, message = check_contract(ORDERS, {**removed, "version": "1.2.0"})
    assert not ok and "needs major" in message and "bump is minor" in message
    assert check_contract(ORDERS, {**removed, "version": "2.0.0"})[0]
    reworded = _edit(lambda d: d["description"].update(purpose="x"))
    assert check_contract(ORDERS, reworded)[0] is False  # text changed, version unchanged
    assert check_contract(None, ORDERS) == (True, f"new contract at {ORDERS['version']}")
    ok, message = check_contract({**ORDERS, "version": "9.0.0"}, ORDERS)
    assert not ok and "backwards" in message


def test_loads_base_contracts_from_git(tmp_path: Path) -> None:
    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    (tmp_path / "contracts" / "odcs").mkdir(parents=True)
    (tmp_path / "contracts" / "odcs" / "a.odcs.yaml").write_text("id: a\nversion: 1.0.0\n")
    git("init", "-q")
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "base")
    base = load_base_contracts(tmp_path, "HEAD", "contracts/odcs")
    assert base == {"a.odcs.yaml": {"id": "a", "version": "1.0.0"}}
    with pytest.raises(subprocess.CalledProcessError):
        load_base_contracts(tmp_path, "no-such-ref", "contracts/odcs")
