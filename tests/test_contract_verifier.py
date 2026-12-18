"""Pure-Spark contract verifier helpers (Spark itself is faked)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from kowhai_lakehouse.contract_verifier import (
    CheckResult,
    _audit_rows,
    _threshold_ok,
    audit_table_columns,
    find_contracts_dir,
    qualify_query,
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
    assert len(list(find_contracts_dir().glob("*.odcs.yaml"))) == 4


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
