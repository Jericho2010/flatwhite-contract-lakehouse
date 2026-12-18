"""PySpark ODCS v3.1.0 contract verifier for live Unity Catalog tables.

Every check runs with Databricks Spark.
For each ``contracts/odcs/*.odcs.yaml`` and each schema object:

1. the table exists in ``<catalog>.<server.schema>.<physicalName>``
2. ``row_count > 0``
3. every contract column exists with the contract's physical type
4. the primary key is non-null and unique
5. every ODCS ``type: sql`` quality rule meets its threshold (``mustBe: 0``)
6. Silver PII columns carry the Unity Catalog column mask named in the contract
   (on the table and on its SCD2 ``_history`` sibling, when that exists)
7. the table was updated within the contract's ``slaProperties`` latency (freshness)

Each check has a severity. ``error`` checks decide whether a contract passes. ``warning``
checks (freshness, and quality rules the contract marks ``severity: warning``) are
reported but never fail the run.

One audit row per contract is appended to
``<catalog>.governance_coffee.contract_audit_results``; per-check detail lives in the
``summary`` JSON. Error failures raise ``RuntimeError`` after the audit rows are written.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from kowhai_lakehouse import resolve_project_root
from kowhai_lakehouse.sql_utils import read_generated_text, validate_catalog

AUDIT_TABLE = "governance_coffee.contract_audit_results"
CONTRACTS_ENV_VAR = "KOWHAI_CONTRACTS_DIR"

# ODCS physicalType -> accepted Spark ``DataType.simpleString()`` values
_PHYSICAL_TO_SPARK: dict[str, set[str]] = {
    "STRING": {"string"},
    "BIGINT": {"bigint"},
    "INT": {"int"},
    "INTEGER": {"int"},
    "DOUBLE": {"double"},
    "FLOAT": {"float"},
    "BOOLEAN": {"boolean"},
    "TIMESTAMP": {"timestamp"},
    "DATE": {"date"},
}


def find_contracts_dir(explicit: Path | None = None) -> Path:
    """Explicit path > $KOWHAI_CONTRACTS_DIR > <repo>/contracts/odcs > copy packaged in wheel."""
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(Path(explicit))
    env_val = os.environ.get(CONTRACTS_ENV_VAR, "").strip()
    if env_val:
        candidates.append(Path(env_val))
    candidates.append(resolve_project_root() / "contracts" / "odcs")
    if "__file__" in globals():
        candidates.append(Path(__file__).resolve().parent / "_contracts" / "odcs")
    for candidate in candidates:
        if candidate.is_dir() and any(candidate.glob("*.odcs.yaml")):
            return candidate
    raise FileNotFoundError(
        "No ODCS contracts found; searched: " + ", ".join(str(c) for c in candidates)
    )


@dataclass
class CheckResult:
    table: str
    check: str
    check_type: str
    passed: bool
    observed: Any = None
    expected: Any = None
    detail: str = ""
    severity: str = "error"  # "error" fails the contract; "warning" is reported only

    @property
    def is_error(self) -> bool:
        return not self.passed and self.severity == "error"

    @property
    def is_warning(self) -> bool:
        return not self.passed and self.severity != "error"


def qualify_query(
    query: str, physical_name: str, fqn: str, others: dict[str, str] | None = None
) -> str:
    """Point unqualified ``FROM/JOIN <physicalName>`` references at live UC tables.

    ``others`` maps further physical names (other contracts' tables, e.g. the target of a
    foreign-key check) to their fully-qualified names.
    """
    for name, target in {**(others or {}), physical_name: fqn}.items():
        pattern = re.compile(rf"\b(FROM|JOIN)\s+`?{re.escape(name)}`?(?![\w.])", re.I)
        query = pattern.sub(lambda m, t=target: f"{m.group(1)} {t}", query)
    return query


def contract_table_index(paths: list[Path], catalog: str) -> dict[str, str]:
    """``{physicalName: catalog.schema.physicalName}`` across every contract."""
    index: dict[str, str] = {}
    for path in paths:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        servers = [s for s in doc.get("servers") or [] if s.get("type") == "databricks"]
        if not servers:
            continue
        for obj in doc.get("schema") or []:
            physical = str(obj.get("physicalName") or obj.get("name"))
            index[physical] = f"{catalog}.{servers[0]['schema']}.{physical}"
    return index


def _threshold_ok(rule: dict[str, Any], value: Any) -> tuple[bool, str]:
    """Evaluate an ODCS quality threshold (mustBe, mustBeLessThan, mustBeBetween, ...)."""
    v = 0 if value is None else value
    if "mustBe" in rule:
        return v == rule["mustBe"], f"== {rule['mustBe']}"
    if "mustNotBe" in rule:
        return v != rule["mustNotBe"], f"!= {rule['mustNotBe']}"
    if "mustBeGreaterThan" in rule:
        return v > rule["mustBeGreaterThan"], f"> {rule['mustBeGreaterThan']}"
    if "mustBeGreaterOrEqualTo" in rule:
        return v >= rule["mustBeGreaterOrEqualTo"], f">= {rule['mustBeGreaterOrEqualTo']}"
    if "mustBeLessThan" in rule:
        return v < rule["mustBeLessThan"], f"< {rule['mustBeLessThan']}"
    if "mustBeLessOrEqualTo" in rule:
        return v <= rule["mustBeLessOrEqualTo"], f"<= {rule['mustBeLessOrEqualTo']}"
    if "mustBeBetween" in rule:
        lo, hi = rule["mustBeBetween"]
        return lo <= v <= hi, f"between {lo} and {hi}"
    return v == 0, "== 0"


def _scalar(spark: Any, sql: str) -> Any:
    row = spark.sql(sql).collect()[0]
    return row[0]


def _table_exists(spark: Any, fqn: str) -> bool:
    try:
        return bool(spark.catalog.tableExists(fqn))
    except Exception:
        try:
            spark.sql(f"DESCRIBE TABLE {fqn}").collect()
            return True
        except Exception:
            return False


def column_mask_function(spark: Any, fqn: str, column: str) -> str | None:
    """Return the fully-qualified mask function on ``fqn.column`` or None.

    Tries ``information_schema.column_masks``, then the Databricks SDK as fallback.
    """
    catalog, schema, table = fqn.split(".")
    try:
        rows = spark.sql(
            f"SELECT mask_catalog, mask_schema, mask_name "
            f"FROM {catalog}.information_schema.column_masks "
            f"WHERE table_schema = '{schema}' AND table_name = '{table}' "
            f"AND column_name = '{column}'"
        ).collect()
        if rows:
            return ".".join(str(x) for x in rows[0])
        return None
    except Exception:
        pass
    try:
        from databricks.sdk import WorkspaceClient

        info = WorkspaceClient().tables.get(fqn)
        for col in info.columns or []:
            if col.name == column and getattr(col, "mask", None) is not None:
                return str(col.mask.function_name)
    except Exception as exc:  # pragma: no cover - depends on workspace auth
        print(f"[kowhai-verify-contracts] mask lookup failed for {fqn}.{column}: {exc}")
    return None


def _properties(obj: dict[str, Any]) -> list[dict[str, Any]]:
    return [p for p in obj.get("properties") or [] if isinstance(p, dict)]


def _custom_property(prop: dict[str, Any], name: str) -> Any:
    for cp in prop.get("customProperties") or []:
        if cp.get("property") == name:
            return cp.get("value")
    return None


def verify_schema_object(
    spark: Any,
    catalog: str,
    schema_name: str,
    obj: dict[str, Any],
    table_index: dict[str, str] | None = None,
) -> list[CheckResult]:
    """Run every check for one ODCS schema object against its live UC table."""
    physical = str(obj.get("physicalName") or obj["name"])
    fqn = f"{catalog}.{schema_name}.{physical}"
    results: list[CheckResult] = []

    def record(check: str, check_type: str, passed: bool, **kw: Any) -> None:
        results.append(CheckResult(fqn, check, check_type, bool(passed), **kw))

    if not _table_exists(spark, fqn):
        record("table_exists", "existence", False, detail="table not found")
        return results
    record("table_exists", "existence", True)

    row_count = int(_scalar(spark, f"SELECT COUNT(*) FROM {fqn}"))
    record("row_count_positive", "volume", row_count > 0, observed=row_count, expected="> 0")

    live_types = {f.name: f.dataType.simpleString().lower() for f in spark.table(fqn).schema.fields}
    props = _properties(obj)
    for prop in props:
        col = prop["name"]
        expected_type = str(prop.get("physicalType", "")).upper()
        actual = live_types.get(col)
        accepted = _PHYSICAL_TO_SPARK.get(expected_type, {expected_type.lower()})
        record(
            f"column_{col}",
            "schema",
            actual in accepted,
            observed=actual or "<missing>",
            expected=expected_type,
        )

    pk_cols = [
        p["name"]
        for p in sorted(
            (p for p in props if p.get("primaryKey")),
            key=lambda p: p.get("primaryKeyPosition", 0),
        )
    ]
    if pk_cols and all(c in live_types for c in pk_cols):
        keys = ", ".join(pk_cols)
        null_pred = " OR ".join(f"{c} IS NULL" for c in pk_cols)
        dupes = int(
            _scalar(
                spark,
                f"SELECT COUNT(*) - COUNT(DISTINCT {keys}) + "
                f"COALESCE(SUM(CASE WHEN {null_pred} THEN 1 ELSE 0 END), 0) FROM {fqn}",
            )
        )
        record(
            "primary_key_unique",
            "uniqueness",
            dupes == 0,
            observed=dupes,
            expected=0,
            detail=f"key=({keys})",
        )

    for rule in obj.get("quality") or []:
        if not isinstance(rule, dict) or rule.get("type") != "sql":
            continue
        name = str(rule.get("name") or "sql_rule")
        query = qualify_query(str(rule["query"]), physical, fqn, table_index)
        severity = "error" if str(rule.get("severity", "error")) == "error" else "warning"
        try:
            value = _scalar(spark, query)
            ok, expected = _threshold_ok(rule, value)
            record(name, "quality_sql", ok, observed=value, expected=expected, severity=severity)
        except Exception as exc:
            record(
                name,
                "quality_sql",
                False,
                detail=f"query error: {str(exc)[:200]}",
                severity=severity,
            )

    if schema_name.startswith("silver"):
        for prop in props:
            if "pii" not in (prop.get("tags") or []):
                continue
            mask_ref = str(_custom_property(prop, "columnMask") or "")
            expected_fn = f"{catalog}.{mask_ref}" if mask_ref.count(".") == 1 else mask_ref
            targets = [fqn]
            history = f"{fqn}_history"
            if _table_exists(spark, history):
                targets.append(history)
            for target in targets:
                actual_fn = column_mask_function(spark, target, prop["name"])
                ok = actual_fn is not None and (
                    not expected_fn or actual_fn.lower() == expected_fn.lower()
                )
                results.append(
                    CheckResult(
                        target,
                        f"pii_mask_{prop['name']}",
                        "governance",
                        ok,
                        observed=actual_fn,
                        expected=expected_fn or "<any mask>",
                    )
                )
    return results


def verify_contract(
    spark: Any, contract_path: Path, catalog: str, table_index: dict[str, str] | None = None
) -> dict[str, Any]:
    """Verify one ODCS contract; returns a dict with ``passed`` and ``checks``."""
    doc = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    servers = [s for s in doc.get("servers") or [] if s.get("type") == "databricks"]
    if not servers:
        raise ValueError(f"{contract_path.name}: no databricks server declared")
    schema_name = str(servers[0]["schema"])

    checks: list[CheckResult] = []
    for obj in doc.get("schema") or []:
        try:
            checks.extend(verify_schema_object(spark, catalog, schema_name, obj, table_index))
        except Exception as exc:
            checks.append(
                CheckResult(
                    f"{catalog}.{schema_name}.{obj.get('physicalName')}",
                    "verifier_error",
                    "error",
                    False,
                    detail=str(exc)[:300],
                )
            )
    checks.extend(verify_freshness(spark, catalog, schema_name, doc))
    failed = [c for c in checks if c.is_error]
    return {
        "contract_id": str(doc.get("id", contract_path.stem)),
        "contract_file": contract_path.name,
        "passed": not failed and bool(checks),
        "checks": checks,
        "failed": failed,
        "warnings": [c for c in checks if c.is_warning],
    }


def _check_detail(c: CheckResult) -> dict[str, Any]:
    return {k: (str(v) if k in ("observed", "expected") else v) for k, v in asdict(c).items()}


def table_age_minutes(spark: Any, fqn: str) -> float | None:
    """Minutes since ``fqn`` last changed, measured on the Spark side.

    ``DESCRIBE DETAIL`` gives Delta's ``lastModified``. Where that is unavailable (some
    pipeline-managed objects), fall back to ``information_schema.tables.last_altered``.
    """
    try:
        last = spark.sql(f"DESCRIBE DETAIL {fqn}").collect()[0]["lastModified"]
        now = _scalar(spark, "SELECT current_timestamp()")
        if last is not None and now is not None:
            return max(0.0, (now - last).total_seconds() / 60.0)
    except Exception:
        pass
    catalog, schema, table = fqn.split(".")
    try:
        value = _scalar(
            spark,
            f"SELECT timestampdiff(SECOND, last_altered, current_timestamp()) / 60.0 "
            f"FROM {catalog}.information_schema.tables "
            f"WHERE table_schema = '{schema}' AND table_name = '{table}'",
        )
        return None if value is None else max(0.0, float(value))
    except Exception:
        return None


def verify_freshness(
    spark: Any, catalog: str, schema_name: str, doc: dict[str, Any]
) -> list[CheckResult]:
    """One warning-severity check per ``latency`` SLA (unit minutes) in the contract."""
    objects = [o for o in doc.get("schema") or [] if isinstance(o, dict)]
    results: list[CheckResult] = []
    for sla in doc.get("slaProperties") or []:
        if sla.get("property") != "latency" or str(sla.get("unit", "")).lower() not in (
            "m",
            "min",
            "minute",
            "minutes",
        ):
            continue
        limit = float(sla["value"])
        element = str(sla.get("element") or (objects[0].get("physicalName") if objects else ""))
        fqn = f"{catalog}.{schema_name}.{element}"
        age = table_age_minutes(spark, fqn)
        results.append(
            CheckResult(
                fqn,
                "freshness",
                "timeliness",
                age is not None and age <= limit,
                observed="unknown" if age is None else f"{age:.1f} min",
                expected=f"<= {limit:g} min",
                severity="warning",
            )
        )
    return results


def _audit_rows(
    results: list[dict[str, Any]], run_id: str, executed_at: datetime, catalog: str
) -> list[tuple]:
    rows = []
    for res in results:
        summary = {
            "engine": "pyspark",
            "failed_checks": [_check_detail(c) for c in res["failed"]],
            "warning_checks": [_check_detail(c) for c in res.get("warnings", [])],
            "passed_checks": [c.check for c in res["checks"] if c.passed],
        }
        rows.append(
            (
                run_id,
                executed_at,
                catalog,
                res["contract_id"],
                res["contract_file"],
                bool(res["passed"]),
                len(res["checks"]),
                len(res["failed"]),
                json.dumps(summary, default=str),
            )
        )
    return rows


def audit_table_columns() -> list[dict[str, Any]]:
    """Columns of the audit table, compiled from ``kowhai_governance.yaml``."""
    return json.loads(read_generated_text("governance_tables.json"))[AUDIT_TABLE]["columns"]


def write_audit_results(
    spark: Any, results: list[dict[str, Any]], catalog: str, run_id: str, executed_at: datetime
) -> None:
    from pyspark.sql import types as T

    spark_types = {
        "STRING": T.StringType,
        "TIMESTAMP": T.TimestampType,
        "BOOLEAN": T.BooleanType,
        "INT": T.IntegerType,
        "BIGINT": T.LongType,
        "DOUBLE": T.DoubleType,
        "DATE": T.DateType,
    }
    schema = T.StructType(
        [
            T.StructField(c["name"], spark_types[c["physical_type"]](), not c["required"])
            for c in audit_table_columns()
        ]
    )
    df = spark.createDataFrame(_audit_rows(results, run_id, executed_at, catalog), schema)
    df.write.mode("append").saveAsTable(f"{catalog}.{AUDIT_TABLE}")


def run_all_contract_checks(
    spark: Any,
    catalog: str = "workspace",
    contracts_dir: Path | None = None,
    write_audit: bool = True,
    fail_on_violation: bool = True,
) -> list[dict[str, Any]]:
    """Verify every contract, append audit rows, then raise if anything failed."""
    validate_catalog(catalog)
    directory = find_contracts_dir(contracts_dir)
    run_id = str(uuid.uuid4())
    executed_at = datetime.now(UTC).replace(tzinfo=None)

    paths = sorted(directory.glob("*.odcs.yaml"))
    table_index = contract_table_index(paths, catalog)
    results = [verify_contract(spark, path, catalog, table_index) for path in paths]
    for res in results:
        print(
            f"[kowhai-verify-contracts] {res['contract_id']}: passed={res['passed']} "
            f"checks={len(res['checks'])} failed={len(res['failed'])}"
        )
        for c in res["failed"]:
            print(
                f"    FAIL {c.table} {c.check}: observed={c.observed} expected={c.expected} "
                f"{c.detail}"
            )
        for c in res.get("warnings", []):
            print(
                f"    WARN {c.table} {c.check}: observed={c.observed} expected={c.expected} "
                f"{c.detail}"
            )

    if write_audit and results:
        write_audit_results(spark, results, catalog, run_id, executed_at)
        print(f"[kowhai-verify-contracts] appended {len(results)} rows to {catalog}.{AUDIT_TABLE}")

    failures = [r["contract_id"] for r in results if not r["passed"]]
    if failures and fail_on_violation:
        raise RuntimeError(f"ODCS contract verification failed for: {', '.join(failures)}")
    return results


def _get_spark() -> Any:
    try:
        from pyspark.sql import SparkSession
    except ImportError as exc:  # pragma: no cover - local machines without Spark
        raise RuntimeError(
            "kowhai-verify-contracts runs on Databricks (Serverless job or notebook); "
            "pyspark is not available in this environment."
        ) from exc
    return SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()


def main(argv: list[str] | None = None) -> int:
    """Job entrypoint. Returns 0 on success; never raises ``SystemExit(0)`` (Serverless-safe)."""
    parser = argparse.ArgumentParser(description="Verify ODCS contracts against live UC tables.")
    parser.add_argument("--catalog", default="workspace", help="Target Unity Catalog catalog.")
    parser.add_argument("--contracts-dir", type=Path, default=None)
    parser.add_argument("--no-audit", action="store_true", help="Skip writing audit rows.")
    parser.add_argument("--no-fail", action="store_true", help="Report violations without raising.")
    args, _unknown = parser.parse_known_args(argv)
    results = run_all_contract_checks(
        _get_spark(),
        catalog=args.catalog,
        contracts_dir=args.contracts_dir,
        write_audit=not args.no_audit,
        fail_on_violation=not args.no_fail,
    )
    passed = sum(1 for r in results if r["passed"])
    print(f"[kowhai-verify-contracts] {passed}/{len(results)} contracts passed on {args.catalog}")
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code != 0:
        raise SystemExit(exit_code)
