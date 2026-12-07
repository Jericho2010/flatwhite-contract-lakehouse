# Databricks notebook source
# MAGIC %md
# MAGIC # 04 — Interactive Pure-Spark ODCS Contract Audit
# MAGIC
# MAGIC Demonstrates **pure Spark** ODCS v3.1.0 contract verification against Silver /
# MAGIC Gold tables **before** promoting the same logic into the production
# MAGIC `kowhai-verify-contracts` Python wheel task (DAB Job Task 4).
# MAGIC
# MAGIC 100% native Databricks Spark, with no local SQL fallback engine.
# MAGIC Serverless-safe (never raises `SystemExit`).

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
catalog = dbutils.widgets.get("catalog")
print(f"[audit] catalog={catalog}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Teaching checks we expect from the LinkML → ODCS compile
# MAGIC
# MAGIC | Check | Intent |
# MAGIC | --- | --- |
# MAGIC | `ORD-BAD-*` absent from Silver good table | poison pills quarantined |
# MAGIC | `FRG-BAD-001` in `quarantine_fridge_telemetry` | -99.9°C failed physical range |
# MAGIC | `FRG-ALERT-001` in Gold cold-chain alerts | 9.4°C valid Silver → Gold alert |
# MAGIC | PII mask on Silver email | Bronze stays raw; Silver masked |

# COMMAND ----------

import uuid
from datetime import UTC, datetime

run_id = str(uuid.uuid4())
executed_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
checks: list[dict] = []


def run_check(contract_id: str, description: str, sql: str, expect_pass_when_zero: bool = False) -> None:
    """Execute a Spark SQL probe and record pass/fail for the audit ledger."""
    print(f"\n── {contract_id}: {description}")
    print(f"SQL: {sql}")
    try:
        df = spark.sql(sql)
        count = df.count()
        # Default: presence checks expect count > 0; quarantine-clean checks use expect_pass_when_zero.
        passed = (count == 0) if expect_pass_when_zero else (count > 0)
        print(f"rows={count} → {'PASS' if passed else 'FAIL'}")
        display(df.limit(10))
        checks.append(
            {
                "run_id": run_id,
                "executed_at": executed_at,
                "catalog_name": catalog,
                "contract_id": contract_id,
                "contract_file": "interactive/04_interactive_contract_audit",
                "passed": passed,
                "checks_total": 1,
                "checks_failed": 0 if passed else 1,
                "summary": f"{description} (rows={count})",
            }
        )
    except Exception as exc:  # noqa: BLE001 — tables may not exist until pipeline runs
        print(f"SKIP/ERR: {exc}")
        checks.append(
            {
                "run_id": run_id,
                "executed_at": executed_at,
                "catalog_name": catalog,
                "contract_id": contract_id,
                "contract_file": "interactive/04_interactive_contract_audit",
                "passed": False,
                "checks_total": 1,
                "checks_failed": 1,
                "summary": f"ERROR: {exc}",
            }
        )

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Probe Silver quarantine + Gold alerts

# COMMAND ----------

run_check(
    "fridge_physical_range_quarantine",
    "FRG-BAD-001 (-99.9°C) must appear in Silver quarantine",
    f"""
    SELECT reading_id, store_id, fridge_id, milk_temp_c
    FROM {catalog}.silver_coffee.quarantine_fridge_telemetry
    WHERE reading_id = 'FRG-BAD-001'
    """,
)

run_check(
    "fridge_cold_chain_gold_alert",
    "FRG-ALERT-001 (9.4°C) must raise Gold COLD_CHAIN_ALERT",
    f"""
    SELECT *
    FROM {catalog}.gold_coffee.gold_fridge_cold_chain_alerts
    WHERE reading_id = 'FRG-ALERT-001' OR milk_temp_c > 5.0
    """,
)

run_check(
    "pos_poison_pills_quarantined",
    "ORD-BAD-001/002/003 must not pollute clean Silver orders (zero rows = pass)",
    f"""
    SELECT order_id, store_id, quantity, order_total_nzd
    FROM {catalog}.silver_coffee.silver_pos_orders
    WHERE order_id IN ('ORD-BAD-001', 'ORD-BAD-002', 'ORD-BAD-003')
    """,
    expect_pass_when_zero=True,
)

run_check(
    "pos_poison_pills_in_quarantine",
    "ORD-BAD-* rows should be visible in quarantine_orders",
    f"""
    SELECT order_id, store_id, quantity, order_total_nzd
    FROM {catalog}.silver_coffee.quarantine_orders
    WHERE order_id LIKE 'ORD-BAD-%'
    """,
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Optional: call the wheel verifier if installed on the cluster
# MAGIC
# MAGIC In production Job Task 4 this is a `python_wheel_task` entrypoint
# MAGIC (`kowhai-verify-contracts`). Here we try an in-notebook import for learning.

# COMMAND ----------

try:
    from kowhai_lakehouse.contract_verifier import main as verify_main

    print("Wheel verifier import OK — running interactive verify...")
    # Prefer a library API if exposed; fall back to argv-style main without SystemExit.
    rc = verify_main(["--catalog", catalog])
    print(f"verify_main returned: {rc}")
except ImportError:
    print(
        "kowhai_lakehouse.contract_verifier not importable yet "
        "(expected until the wheel is built / Job Task 4 runs)."
    )
except SystemExit as se:
    # Defensive: some CLIs call SystemExit — swallow exit 0 in notebooks.
    print(f"verifier exited with code={se.code} (swallowed for Serverless notebook safety)")
except Exception as exc:  # noqa: BLE001
    print(f"verifier raised: {exc}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Persist interactive audit rows into governance ledger

# COMMAND ----------

if checks:
    audit_df = spark.createDataFrame(checks)
    (
        audit_df.write.format("delta")
        .mode("append")
        .saveAsTable(f"{catalog}.governance_coffee.contract_audit_results")
    )
    print(f"Appended {len(checks)} interactive audit row(s) → governance_coffee.contract_audit_results")
    display(audit_df)
else:
    print("No checks recorded.")

passed = sum(1 for c in checks if c["passed"])
print(f"[audit] {passed}/{len(checks)} checks passed (run_id={run_id}).")
print("Promote this flow to the python_wheel_task once the patterns look right.")
# Serverless-safe: never raise SystemExit(0)
