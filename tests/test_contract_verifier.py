"""Pure-Spark contract verifier helpers (Spark itself is faked)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from kowhai_lakehouse.contract_verifier import (
    CheckResult,
    _audit_rows,
    _threshold_ok,
    audit_table_columns,
    contract_table_index,
    find_contracts_dir,
    qualify_query,
    verify_freshness,
)


def test_qualify_query_targets_live_table() -> None:
    q = "SELECT COUNT(*) FROM silver_orders WHERE NOT (store_id RLIKE '^KC-x$')"
    assert qualify_query(q, "silver_orders", "workspace.silver_coffee.silver_orders") == (
        "SELECT COUNT(*) FROM workspace.silver_coffee.silver_orders "
        "WHERE NOT (store_id RLIKE '^KC-x$')"
    )
    # must not rewrite a longer table name sharing the prefix
    q2 = "SELECT 1 FROM silver_orders_history"
    assert qualify_query(q2, "silver_orders", "c.s.silver_orders") == q2


def test_thresholds() -> None:
    assert _threshold_ok({"mustBe": 0}, 0)[0]
    assert not _threshold_ok({"mustBe": 0}, 3)[0]
    assert _threshold_ok({"mustBeLessThan": 5}, 4)[0]
    assert _threshold_ok({"mustBeBetween": [1, 3]}, 2)[0]


def test_finds_repo_contracts() -> None:
    assert find_contracts_dir().name == "odcs"
    assert len(list(find_contracts_dir().glob("*.odcs.yaml"))) == 6


def test_audit_rows_match_governance_table_shape() -> None:
    fail = CheckResult("c.s.t", "row_count_positive", "volume", False, observed=0, expected="> 0")
    rows = _audit_rows(
        [
            {
                "contract_id": "k",
                "contract_file": "k.odcs.yaml",
                "passed": False,
                "checks": [fail],
                "failed": [fail],
            }
        ],
        "run-1",
        datetime(2026, 12, 7),
        "workspace",
    )
    columns = [c["name"] for c in audit_table_columns()]
    assert columns == [
        "run_id",
        "executed_at",
        "catalog_name",
        "contract_id",
        "contract_file",
        "passed",
        "checks_total",
        "checks_failed",
        "summary",
    ]
    assert len(rows) == 1 and len(rows[0]) == len(columns)
    assert rows[0][5] is False and rows[0][6] == 1 and rows[0][7] == 1
    assert '"row_count_positive"' in rows[0][8]


def test_verifier_has_no_duckdb_or_ibis() -> None:
    src = Path(__file__).resolve().parents[1] / "src" / "kowhai_lakehouse" / "contract_verifier.py"
    text = src.read_text().lower()
    assert "duckdb" not in text.replace("zero duckdb", "") and "import ibis" not in text


class _Rows:
    def __init__(self, rows):
        self._rows = rows

    def collect(self):
        return self._rows


class _FreshnessSpark:
    """Fake Spark: DESCRIBE DETAIL reports ``lastModified``; current_timestamp is fixed."""

    def __init__(self, age_minutes: float | None) -> None:
        self.now = datetime(2026, 12, 7, 9, 0, 0)
        self.age = age_minutes

    def sql(self, query: str):
        if query.startswith("DESCRIBE DETAIL"):
            if self.age is None:
                raise RuntimeError("DESCRIBE DETAIL not supported")
            return _Rows([{"lastModified": self.now - timedelta(minutes=self.age)}])
        if query.startswith("SELECT current_timestamp()"):
            return _Rows([(self.now,)])
        raise RuntimeError("information_schema unavailable")


def _sla_doc(minutes: int) -> dict:
    return {
        "schema": [{"name": "silver_orders", "physicalName": "silver_orders"}],
        "slaProperties": [
            {"property": "latency", "value": minutes, "unit": "minutes", "element": "silver_orders"}
        ],
    }


@pytest.mark.parametrize(("age", "passed"), [(3.0, True), (90.0, False), (None, False)])
def test_freshness_is_a_warning_check(age: float | None, passed: bool) -> None:
    (check,) = verify_freshness(_FreshnessSpark(age), "workspace", "silver_coffee", _sla_doc(15))
    assert check.table == "workspace.silver_coffee.silver_orders"
    assert (check.check, check.severity, check.passed) == ("freshness", "warning", passed)
    assert check.expected == "<= 15 min"
    assert check.is_warning is (not passed) and check.is_error is False


def test_warnings_do_not_fail_a_contract_but_are_audited() -> None:
    stale = CheckResult("t", "freshness", "timeliness", False, severity="warning")
    ok = CheckResult("t", "row_count_positive", "volume", True)
    result = {
        "contract_id": "k",
        "contract_file": "k.odcs.yaml",
        "passed": True,
        "checks": [ok, stale],
        "failed": [],
        "warnings": [stale],
    }
    (row,) = _audit_rows([result], "run-1", datetime(2026, 12, 7), "workspace")
    assert row[5] is True and row[7] == 0  # passed, checks_failed counts errors only
    summary = json.loads(row[8])
    assert [w["check"] for w in summary["warning_checks"]] == ["freshness"]
    assert summary["failed_checks"] == []


def test_qualify_query_resolves_other_contract_tables() -> None:
    q = (
        "SELECT COUNT(*) FROM silver_orders t WHERE t.member_id IS NOT NULL AND NOT EXISTS "
        "(SELECT 1 FROM silver_loyalty_members r WHERE r.member_id = t.member_id)"
    )
    out = qualify_query(
        q,
        "silver_orders",
        "cat.silver_coffee.silver_orders",
        {"silver_loyalty_members": "cat.silver_coffee.silver_loyalty_members"},
    )
    assert "FROM cat.silver_coffee.silver_orders t" in out
    assert "FROM cat.silver_coffee.silver_loyalty_members r" in out


def test_contract_table_index_covers_every_contract() -> None:
    paths = sorted(find_contracts_dir().glob("*.odcs.yaml"))
    index = contract_table_index(paths, "cat")
    assert index["silver_loyalty_members"] == "cat.silver_coffee.silver_loyalty_members"
    assert index["gold_fridge_cold_chain_alerts"] == "cat.gold_coffee.gold_fridge_cold_chain_alerts"
    assert len(index) == len(paths)
