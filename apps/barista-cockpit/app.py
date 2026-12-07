"""Kōwhai Barista & Data Contract Cockpit: a Databricks App (FastAPI).

Live mode  : Databricks Serverless SQL Warehouse via the databricks-sdk Statement Execution
             API (named, typed parameters only) and the Genie Conversation API.
Demo mode  : a deterministic in-memory fixture (seed=42) with the same cafes and poison pills,
             so ``./run.sh --serve-app`` works offline in seconds.

Runs directly on Databricks SQL Warehouse with a local offline demo mode.

Environment:
  KOWHAI_CATALOG            Unity Catalog catalog (default "workspace")
  DATABRICKS_WAREHOUSE_ID   SQL warehouse id (live mode)
  GENIE_SPACE_ID            Genie space id (live Genie)
  KOWHAI_DEMO_MODE          "1"/"true" forces demo, "0"/"false" forces live; unset means live
                            only when a warehouse id and DATABRICKS_HOST are both present
"""

from __future__ import annotations

import json
import os
import random
import re
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
DEMO_SEED = 42

CAFES: tuple[dict[str, Any], ...] = (
    {"store_id": "KC-AKL-01", "city": "Auckland", "base_temp_c": 18.0},
    {"store_id": "KC-WLG-01", "city": "Wellington", "base_temp_c": 14.5},
    {"store_id": "KC-CHC-01", "city": "Christchurch", "base_temp_c": 13.0},
    {"store_id": "KC-ZQN-01", "city": "Queenstown", "base_temp_c": 11.0},
)

_CATALOG_RE = re.compile(r"^[A-Za-z0-9_]+$")
_ENTITY_ID_RE = r"^[A-Za-z0-9_\-]{2,64}$"


# ---------------------------------------------------------------------------
# Runtime configuration
# ---------------------------------------------------------------------------


class RuntimeState:
    """Reads configuration from the environment on every call (tests can monkeypatch)."""

    def __init__(self) -> None:
        self.triage_log: list[dict[str, Any]] = list(_DEMO_TRIAGE_SEED)

    @property
    def catalog(self) -> str:
        raw = os.environ.get("KOWHAI_CATALOG", "workspace").strip() or "workspace"
        if not _CATALOG_RE.match(raw):
            raise ValueError(f"Unsafe catalog identifier: {raw!r}")
        return raw

    @property
    def warehouse_id(self) -> str:
        return os.environ.get("DATABRICKS_WAREHOUSE_ID", "").strip()

    @property
    def genie_space_id(self) -> str:
        return os.environ.get("GENIE_SPACE_ID", "").strip()

    @property
    def demo_mode(self) -> bool:
        forced = os.environ.get("KOWHAI_DEMO_MODE", "").strip().lower()
        if forced in {"1", "true", "yes", "on"}:
            return True
        if forced in {"0", "false", "no", "off"}:
            return False
        return not (self.warehouse_id and os.environ.get("DATABRICKS_HOST", "").strip())


_DEMO_TRIAGE_SEED: tuple[dict[str, Any], ...] = (
    {
        "triage_id": "tr-demo-0001",
        "triaged_at": "2026-03-16T03:20:00Z",
        "exception_id": "FRG-ALERT-001",
        "entity_type": "COLD_CHAIN_ALERT",
        "entity_id": "FRG-ALERT-001",
        "store_id": "KC-AKL-01",
        "severity": "HIGH",
        "disposition": "DISCARD_MILK",
        "operator_note": "Door left ajar 7 min during the lunch rush. Binned 6L of milk.",
        "triaged_by": "aroha.manager@kowhai",
    },
)

STATE = RuntimeState()

app = FastAPI(
    title="Kōwhai Barista & Data Contract Cockpit",
    version="1.0.0",
    description=(
        "Café pulse, bad data vs real alerts, promise (data contract) checks and Ask the Data."
    ),
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------------------------------------------------------------------
# Databricks SQL (Statement Execution API)
# ---------------------------------------------------------------------------


def _workspace_client():
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient()


def _execute_sql(statement: str, parameters: dict[str, Any] | None = None) -> list[dict]:
    """Run SQL on the warehouse with named parameters (``:name``); return rows as dicts."""
    from databricks.sdk.service.sql import StatementParameterListItem

    params = [
        StatementParameterListItem(
            name=name, value=None if value is None else str(value), type="STRING"
        )
        for name, value in (parameters or {}).items()
    ]
    resp = _workspace_client().statement_execution.execute_statement(
        warehouse_id=STATE.warehouse_id,
        statement=statement,
        parameters=params or None,
        wait_timeout="30s",
    )
    state = getattr(getattr(resp, "status", None), "state", None)
    state_value = str(getattr(state, "value", state) or "").upper()
    if state_value and state_value != "SUCCEEDED":
        err = getattr(getattr(resp, "status", None), "error", None)
        raise RuntimeError(f"SQL statement {state_value}: {getattr(err, 'message', err)}")
    cols = (
        [c.name for c in (resp.manifest.schema.columns or [])]
        if resp.manifest and resp.manifest.schema
        else []
    )
    rows = (resp.result.data_array or []) if resp.result else []
    return [dict(zip(cols, row, strict=False)) for row in rows]


def _num(value: Any, digits: int = 2) -> float | None:
    if value is None or value == "":
        return None
    return round(float(value), digits)


def _int(value: Any) -> int:
    return int(float(value)) if value not in (None, "") else 0


def _live_or_error(fn):
    try:
        return fn()
    except HTTPException:
        raise
    except Exception as exc:  # surface warehouse errors as 502 with a readable message
        raise HTTPException(status_code=502, detail=f"Databricks query failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Demo fixture (seed=42, deterministic)
# ---------------------------------------------------------------------------


def _demo_daily_rows() -> list[dict[str, Any]]:
    rng = random.Random(DEMO_SEED)
    rows: list[dict[str, Any]] = []
    for day in range(3):
        sales_date = date(2026, 3, 15) + timedelta(days=day)
        for cafe in CAFES:
            temp = round(cafe["base_temp_c"] + rng.uniform(-1.8, 2.6), 1)
            precip = round(max(0.0, rng.gauss(1.2, 2.0)), 1)
            paid = rng.randint(34, 58)
            voided = rng.randint(0, 3)
            iced = round(min(68.0, max(3.0, 6.0 + (temp - 10.0) * 3.1 + rng.uniform(-3, 3))), 1)
            revenue = round(paid * rng.uniform(5.2, 6.4), 2)
            rows.append(
                {
                    "sales_date": sales_date.isoformat(),
                    "store_id": cafe["store_id"],
                    "city": cafe["city"],
                    "avg_temp_c": temp,
                    "total_precip_mm": precip,
                    "paid_order_count": paid,
                    "voided_or_refunded_count": voided,
                    "net_revenue_nzd": revenue,
                    "iced_drink_share_pct": iced,
                }
            )
    return rows


def _cafe_rollup(daily: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate daily rows per cafe exactly as the Metric View measures do."""
    out = []
    for cafe in CAFES:
        rows = [r for r in daily if r["store_id"] == cafe["store_id"]]
        if not rows:
            continue
        latest = max(rows, key=lambda r: r["sales_date"])
        paid = sum(r["paid_order_count"] for r in rows)
        voided = sum(r["voided_or_refunded_count"] for r in rows)
        temps = [r["avg_temp_c"] for r in rows if r["avg_temp_c"] is not None]
        iced = [r["iced_drink_share_pct"] for r in rows if r["iced_drink_share_pct"] is not None]
        out.append(
            {
                "store_id": cafe["store_id"],
                "city": latest["city"] or cafe["city"],
                "latest_date": latest["sales_date"],
                "latest_temp_c": latest["avg_temp_c"],
                "avg_temp_c": round(sum(temps) / len(temps), 1) if temps else None,
                "total_precip_mm": round(sum(r["total_precip_mm"] or 0 for r in rows), 1),
                "net_revenue_nzd": round(sum(r["net_revenue_nzd"] for r in rows), 2),
                "paid_order_count": paid,
                "voided_or_refunded_count": voided,
                "void_refund_rate_pct": round(100.0 * voided / (paid + voided), 1)
                if paid + voided
                else 0.0,
                "iced_drink_share_pct": round(sum(iced) / len(iced), 1) if iced else None,
            }
        )
    return out


def _fleet_totals(cafes: list[dict[str, Any]]) -> dict[str, Any]:
    paid = sum(c["paid_order_count"] for c in cafes)
    voided = sum(c["voided_or_refunded_count"] for c in cafes)
    iced = [c["iced_drink_share_pct"] for c in cafes if c["iced_drink_share_pct"] is not None]
    temps = [c["avg_temp_c"] for c in cafes if c["avg_temp_c"] is not None]
    return {
        "net_revenue_nzd": round(sum(c["net_revenue_nzd"] for c in cafes), 2),
        "paid_order_count": paid,
        "voided_or_refunded_count": voided,
        "void_refund_rate_pct": round(100.0 * voided / (paid + voided), 1) if paid + voided else 0,
        "avg_iced_drink_share_pct": round(sum(iced) / len(iced), 1) if iced else None,
        "avg_temp_c": round(sum(temps) / len(temps), 1) if temps else None,
        "cafe_count": len(cafes),
    }


def _mask_email(email: str) -> str:
    """Python twin of governance_coffee.mask_pii_email (for the demo fixture)."""
    return re.sub(r"^([^@]{1,2})[^@]*(@.*)$", r"\1***\2", email)


_DEMO_MEMBERS = (
    ("MEM-0001", "Aroha Williams", "aroha.williams1@kiwi-coffee.example", "BRONZE", "KC-AKL-01"),
    ("MEM-0002", "Wiremu Singh", "wiremu.singh2@kiwi-coffee.example", "SILVER", "KC-WLG-01"),
    ("MEM-0003", "Mia Kumar", "mia.kumar3@kiwi-coffee.example", "GOLD", "KC-CHC-01"),
    ("MEM-0004", "Jack Ngata", "jack.ngata4@kiwi-coffee.example", "BRONZE", "KC-ZQN-01"),
    ("MEM-0005", "Hine Williams", "hine.williams5@kiwi-coffee.example", "SILVER", "KC-AKL-01"),
    ("MEM-0006", "Oliver Singh", "oliver.singh6@kiwi-coffee.example", "GOLD", "KC-WLG-01"),
)


def _demo_quarantine() -> dict[str, Any]:
    q_at = "2026-03-15T08:02:11Z"
    rng = random.Random(DEMO_SEED)
    return {
        "quarantine_orders": [
            {
                "order_id": "ORD-BAD-001",
                "store_id": "KC-AKL-01",
                "item_name": "Flat White",
                "quantity": 2,
                "order_total_nzd": -45.0,
                "quarantine_reason": "order_total_nzd_min_bound",
                "quarantined_at": q_at,
            },
            {
                "order_id": "ORD-BAD-002",
                "store_id": "POPUP_99",
                "item_name": "Cold Brew",
                "quantity": 1,
                "order_total_nzd": 6.0,
                "quarantine_reason": "store_id_pattern",
                "quarantined_at": q_at,
            },
            {
                "order_id": "ORD-BAD-003",
                "store_id": "KC-ZQN-01",
                "item_name": "Almond Croissant",
                "quantity": 999,
                "order_total_nzd": 5494.5,
                "quarantine_reason": "quantity_max_bound; order_total_nzd_max_bound",
                "quarantined_at": q_at,
            },
        ],
        "quarantine_fridge_telemetry": [
            {
                "reading_id": "FRG-BAD-001",
                "store_id": "KC-WLG-01",
                "fridge_id": "FRIDGE-01",
                "recorded_at": "2026-03-15T04:00:00Z",
                "milk_temp_c": -99.9,
                "door_open_seconds": 0,
                "battery_pct": 88.0,
                "quarantine_reason": "milk_temp_c_min_bound",
                "quarantined_at": q_at,
            }
        ],
        "cold_chain_alerts": [
            {
                "reading_id": "FRG-ALERT-001",
                "store_id": "KC-AKL-01",
                "fridge_id": "FRIDGE-02",
                "recorded_at": "2026-03-15T09:00:00Z",
                "milk_temp_c": 9.4,
                "door_open_seconds": 420,
                "battery_pct": 74.0,
                "cold_chain_status": "COLD_CHAIN_ALERT",
            }
        ],
        "masked_loyalty_members": [
            {
                "member_id": mid,
                "full_name": name,
                "customer_email": _mask_email(email),
                "tier": tier,
                "home_store_id": store,
                "points_balance": rng.randint(50, 2400),
            }
            for mid, name, email, tier, store in _DEMO_MEMBERS
        ],
    }


_DEMO_CONTRACT_FILES = (
    ("kowhai-gold-daily-store-weather-sales", "gold_daily_store_weather_sales.odcs.yaml", 30),
    ("kowhai-silver-fridge-telemetry", "silver_fridge_telemetry.odcs.yaml", 33),
    ("kowhai-silver-loyalty-members", "silver_loyalty_members.odcs.yaml", 37),
    ("kowhai-silver-orders", "silver_orders.odcs.yaml", 40),
)


def _demo_contract_audit() -> list[dict[str, Any]]:
    return [
        {
            "run_id": "run-demo-42",
            "executed_at": "2026-03-15T08:15:00Z",
            "catalog_name": STATE.catalog,
            "contract_id": cid,
            "contract_file": fname,
            "passed": True,
            "checks_total": checks,
            "checks_failed": 0,
            "summary": json.dumps({"engine": "pyspark", "failed_checks": []}),
        }
        for cid, fname, checks in _DEMO_CONTRACT_FILES
    ]


# ---------------------------------------------------------------------------
# LinkML glass box: compiled rules from generated/ldp_expectations.json
# ---------------------------------------------------------------------------


def _expectations_path() -> Path | None:
    env = os.environ.get("KOWHAI_EXPECTATIONS_PATH", "").strip()
    for candidate in (
        Path(env) if env else None,
        APP_DIR.parents[1] / "generated" / "ldp_expectations.json",  # repo checkout
        APP_DIR / "generated" / "ldp_expectations.json",  # copy deployed with the app
    ):
        if candidate is not None and candidate.is_file():
            return candidate
    return None


_DELTA_TO_LINKML = {
    "STRING": "string",
    "BIGINT": "integer",
    "DOUBLE": "float",
    "TIMESTAMP": "datetime",
    "DATE": "date",
    "BOOLEAN": "boolean",
}


def _slot_yaml(column: str, delta_type: str, comment: str, rules: list[dict]) -> str:
    """Render the LinkML slot definition that the compiled rules came from."""
    lines = [f"{column}:"]
    enum_rule = next((r for r in rules if r["source_rule"].startswith("enum:")), None)
    rng = (
        enum_rule["source_rule"].split(":", 1)[1]
        if enum_rule
        else _DELTA_TO_LINKML.get(delta_type, "string")
    )
    lines.append(f"  range: {rng}")
    lines.append(
        f"  required: {'true' if any(r['source_rule'] == 'required' for r in rules) else 'false'}"
    )
    for r in rules:
        kind, _, value = r["source_rule"].partition(":")
        if kind == "pattern":
            lines.append(f"  pattern: '{value}'")
        elif kind in ("minimum_value", "maximum_value"):
            lines.append(f"  {kind}: {value}")
    lines.append(f"  description: {comment}")
    return "\n".join(lines)


def load_glass_box_rules() -> dict[str, Any]:
    path = _expectations_path()
    if path is None:
        return {"source": None, "tables": []}
    registry = json.loads(path.read_text(encoding="utf-8"))
    tables = []
    for fqn, spec in registry.items():
        slots = []
        for col, delta_type in spec["columns"].items():
            col_rules = [r for r in spec["rules"] if r["column"] == col]
            slots.append(
                {
                    "column": col,
                    "physical_type": delta_type,
                    "description": spec.get("column_comments", {}).get(col, ""),
                    "linkml_yaml": _slot_yaml(
                        col, delta_type, spec.get("column_comments", {}).get(col, ""), col_rules
                    ),
                    "spark_rules": [
                        {"name": r["name"], "sql": r["sql"], "source_rule": r["source_rule"]}
                        for r in col_rules
                    ],
                }
            )
        tables.append(
            {
                "table": fqn,
                "class_name": spec["class_name"],
                "description": spec.get("table_comment", ""),
                "primary_key": spec.get("primary_key", []),
                "rule_count": len(spec["rules"]),
                "slots": slots,
            }
        )
    return {"source": "generated/ldp_expectations.json", "tables": tables}


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict[str, Any]:
    demo = STATE.demo_mode
    return {
        "status": "ok",
        "mode": "demo" if demo else "live",
        "catalog": STATE.catalog,
        "warehouse_configured": bool(STATE.warehouse_id),
        "genie_configured": bool(STATE.genie_space_id),
        "genie_mode": "live" if (not demo and STATE.genie_space_id) else "demo",
        "engine": "Databricks SQL Warehouse" if not demo else "in-memory fixture (seed=42)",
    }


def _live_kpis() -> dict[str, Any]:
    c = STATE.catalog
    daily_raw = _execute_sql(
        f"""
        SELECT CAST(sales_date AS STRING) AS sales_date, store_id, city, avg_temp_c,
               total_precip_mm, paid_order_count, voided_or_refunded_count,
               net_revenue_nzd, iced_drink_share_pct
        FROM {c}.gold_coffee.gold_daily_store_weather_sales
        ORDER BY sales_date, store_id
        """
    )
    daily = [
        {
            "sales_date": r["sales_date"],
            "store_id": r["store_id"],
            "city": r["city"],
            "avg_temp_c": _num(r["avg_temp_c"], 1),
            "total_precip_mm": _num(r["total_precip_mm"], 1),
            "paid_order_count": _int(r["paid_order_count"]),
            "voided_or_refunded_count": _int(r["voided_or_refunded_count"]),
            "net_revenue_nzd": _num(r["net_revenue_nzd"]) or 0.0,
            "iced_drink_share_pct": _num(r["iced_drink_share_pct"], 1),
        }
        for r in daily_raw
    ]
    cafes = _cafe_rollup(daily)
    source = "gold_coffee.gold_daily_store_weather_sales"
    try:
        mv_rows = _execute_sql(
            f"""
            SELECT store_id,
                   MEASURE(total_net_revenue_nzd) AS net_revenue_nzd,
                   MEASURE(total_paid_orders) AS paid_order_count,
                   MEASURE(total_voided_or_refunded) AS voided_or_refunded_count,
                   MEASURE(void_refund_rate_pct) AS void_refund_rate_pct,
                   MEASURE(avg_iced_drink_share_pct) AS iced_drink_share_pct,
                   MEASURE(avg_daily_temp_c) AS avg_temp_c
            FROM {c}.gold_coffee.mv_daily_cafe_kpis
            GROUP BY store_id
            """
        )
        by_store = {r["store_id"]: r for r in mv_rows}
        for cafe in cafes:
            mv = by_store.get(cafe["store_id"])
            if not mv:
                continue
            cafe.update(
                net_revenue_nzd=_num(mv["net_revenue_nzd"]) or 0.0,
                paid_order_count=_int(mv["paid_order_count"]),
                voided_or_refunded_count=_int(mv["voided_or_refunded_count"]),
                void_refund_rate_pct=_num(mv["void_refund_rate_pct"], 1) or 0.0,
                iced_drink_share_pct=_num(mv["iced_drink_share_pct"], 1),
                avg_temp_c=_num(mv["avg_temp_c"], 1),
            )
        source = "gold_coffee.mv_daily_cafe_kpis (Metric View, MEASURE())"
    except Exception as exc:  # metric view not deployed yet -> gold table fallback
        source = f"gold_coffee.gold_daily_store_weather_sales (fallback: {str(exc)[:80]})"
    return {
        "mode": "live",
        "source": source,
        "fleet": _fleet_totals(cafes),
        "cafes": cafes,
        "daily": daily,
    }


@app.get("/api/kpis")
def kpis() -> dict[str, Any]:
    if STATE.demo_mode:
        daily = _demo_daily_rows()
        cafes = _cafe_rollup(daily)
        return {
            "mode": "demo",
            "source": "demo fixture mirroring gold_coffee.mv_daily_cafe_kpis",
            "fleet": _fleet_totals(cafes),
            "cafes": cafes,
            "daily": daily,
        }
    return _live_or_error(_live_kpis)


def _live_quarantine() -> dict[str, Any]:
    c = STATE.catalog
    orders = _execute_sql(
        f"""
        SELECT order_id, store_id, item_name, quantity, order_total_nzd, quarantine_reason,
               CAST(quarantined_at AS STRING) AS quarantined_at
        FROM {c}.silver_coffee.quarantine_orders
        ORDER BY order_id LIMIT 50
        """
    )
    fridge = _execute_sql(
        f"""
        SELECT reading_id, store_id, fridge_id, CAST(recorded_at AS STRING) AS recorded_at,
               milk_temp_c, door_open_seconds, battery_pct, quarantine_reason,
               CAST(quarantined_at AS STRING) AS quarantined_at
        FROM {c}.silver_coffee.quarantine_fridge_telemetry
        ORDER BY reading_id LIMIT 50
        """
    )
    alerts = _execute_sql(
        f"""
        SELECT reading_id, store_id, fridge_id, CAST(recorded_at AS STRING) AS recorded_at,
               milk_temp_c, door_open_seconds, battery_pct, cold_chain_status
        FROM {c}.gold_coffee.gold_fridge_cold_chain_alerts
        WHERE cold_chain_status = :status
        ORDER BY milk_temp_c DESC LIMIT 50
        """,
        {"status": "COLD_CHAIN_ALERT"},
    )
    members = _execute_sql(
        f"""
        SELECT member_id, full_name, customer_email, tier, home_store_id, points_balance
        FROM {c}.silver_coffee.silver_loyalty_members
        ORDER BY member_id LIMIT 8
        """
    )
    for row in orders:
        row["quantity"] = _int(row["quantity"])
        row["order_total_nzd"] = _num(row["order_total_nzd"])
    for row in fridge + alerts:
        row["milk_temp_c"] = _num(row["milk_temp_c"], 1)
        row["door_open_seconds"] = _int(row["door_open_seconds"])
        row["battery_pct"] = _num(row["battery_pct"], 1)
    for row in members:
        row["points_balance"] = _int(row["points_balance"])
    return {
        "mode": "live",
        "quarantine_orders": orders,
        "quarantine_fridge_telemetry": fridge,
        "cold_chain_alerts": alerts,
        "masked_loyalty_members": members,
    }


@app.get("/api/quarantine")
def quarantine() -> dict[str, Any]:
    if STATE.demo_mode:
        return {"mode": "demo", **_demo_quarantine()}
    return _live_or_error(_live_quarantine)


def _live_contracts() -> list[dict[str, Any]]:
    rows = _execute_sql(
        f"""
        SELECT run_id, CAST(executed_at AS STRING) AS executed_at, catalog_name, contract_id,
               contract_file, passed, checks_total, checks_failed, summary
        FROM {STATE.catalog}.governance_coffee.contract_audit_results
        ORDER BY executed_at DESC, contract_id LIMIT 100
        """
    )
    for r in rows:
        r["passed"] = str(r["passed"]).lower() == "true"
        r["checks_total"] = _int(r["checks_total"])
        r["checks_failed"] = _int(r["checks_failed"])
    return rows


@app.get("/api/contracts")
def contracts() -> dict[str, Any]:
    audit = _demo_contract_audit() if STATE.demo_mode else _live_or_error(_live_contracts)
    latest_run = audit[0]["run_id"] if audit else None
    latest = [r for r in audit if r["run_id"] == latest_run]
    return {
        "mode": "demo" if STATE.demo_mode else "live",
        "engine": "100% Pure Databricks Spark (PySpark; kowhai-verify-contracts)",
        "audit_table": f"{STATE.catalog}.governance_coffee.contract_audit_results",
        "latest_run_id": latest_run,
        "latest": latest,
        "history": audit,
        "summary": {
            "contracts": len(latest),
            "passed": sum(1 for r in latest if r["passed"]),
            "checks_total": sum(r["checks_total"] for r in latest),
            "checks_failed": sum(r["checks_failed"] for r in latest),
        },
        "linkml_rules": load_glass_box_rules(),
    }


class TriageRequest(BaseModel):
    exception_id: str = Field(pattern=_ENTITY_ID_RE)
    entity_type: Literal["POS_ORDER", "FRIDGE_READING", "COLD_CHAIN_ALERT", "LOYALTY_MEMBER"]
    entity_id: str = Field(pattern=_ENTITY_ID_RE)
    store_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_\-]{2,32}$")
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    disposition: Literal[
        "DISCARD_MILK",
        "RECALIBRATE_SENSOR",
        "CORRECT_AND_REPLAY",
        "VOID_ORDER",
        "ESCALATE_MANAGER",
        "ACCEPT_AS_IS",
    ]
    operator_note: str = Field(default="", max_length=500)
    triaged_by: str = Field(min_length=2, max_length=80)


_TRIAGE_COLUMNS = (
    "triage_id, triaged_at, exception_id, entity_type, entity_id, store_id, severity, "
    "disposition, operator_note, triaged_by"
)


@app.get("/api/triage")
def list_triage() -> dict[str, Any]:
    if STATE.demo_mode:
        rows = sorted(STATE.triage_log, key=lambda r: r["triaged_at"], reverse=True)
        return {"mode": "demo", "count": len(rows), "items": rows}

    def _q() -> list[dict]:
        return _execute_sql(
            f"""
            SELECT triage_id, CAST(triaged_at AS STRING) AS triaged_at, exception_id,
                   entity_type, entity_id, store_id, severity, disposition, operator_note,
                   triaged_by
            FROM {STATE.catalog}.governance_coffee.operator_triage_log
            ORDER BY triaged_at DESC LIMIT 50
            """
        )

    rows = _live_or_error(_q)
    return {"mode": "live", "count": len(rows), "items": rows}


@app.post("/api/triage", status_code=201)
def create_triage(payload: TriageRequest) -> dict[str, Any]:
    record = {
        "triage_id": f"tr-{uuid.uuid4().hex[:10]}",
        "triaged_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **payload.model_dump(),
    }
    if STATE.demo_mode:
        STATE.triage_log.append(record)
        return {"status": "persisted", "mode": "demo", "record": record}

    def _insert() -> None:
        _execute_sql(
            f"""
            INSERT INTO {STATE.catalog}.governance_coffee.operator_triage_log
                ({_TRIAGE_COLUMNS})
            VALUES (:triage_id, CAST(:triaged_at AS TIMESTAMP), :exception_id, :entity_type,
                    :entity_id, :store_id, :severity, :disposition, :operator_note,
                    :triaged_by)
            """,
            {k: record[k] for k in _TRIAGE_COLUMNS.replace(" ", "").split(",")},
        )

    _live_or_error(_insert)
    return {"status": "persisted", "mode": "live", "record": record}


class GenieAskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)


def _demo_genie(question: str, fallback_reason: str | None = None) -> dict[str, Any]:
    """Deterministic Genie stand-in grounded in the seed=42 demo fixture."""
    q = question.lower()
    c = STATE.catalog
    cafes = {x["store_id"]: x for x in _cafe_rollup(_demo_daily_rows())}
    akl = cafes["KC-AKL-01"]
    zqn = cafes["KC-ZQN-01"]
    if any(k in q for k in ("warm", "alert", "fridge", "milk", "cold chain", "cold-chain")):
        answer = (
            "Auckland (KC-AKL-01) had the only warm milk alert: FRIDGE-02 reading FRG-ALERT-001 "
            "hit +9.4°C with the door open 420 s. That is valid data, so it reached Gold as "
            "COLD_CHAIN_ALERT. The -99.9°C reading FRG-BAD-001 in Wellington was a sensor "
            "glitch that broke the LinkML -15..40°C contract, so Silver quarantined it."
        )
        sql = (
            f"SELECT store_id, fridge_id, MEASURE(cold_chain_alert_count) AS alerts, "
            f"MEASURE(max_milk_temp_c) AS max_temp\nFROM {c}.gold_coffee.mv_fridge_health_kpis\n"
            f"WHERE cold_chain_status = 'COLD_CHAIN_ALERT'\nGROUP BY store_id, fridge_id"
        )
        rows = [{"store_id": "KC-AKL-01", "fridge_id": "FRIDGE-02", "alerts": 1, "max_temp": 9.4}]
    elif any(k in q for k in ("quarantine", "poison", "bad", "reject")):
        answer = (
            "Silver quarantined 3 POS orders and 1 fridge reading: ORD-BAD-001 (-$45.00 total), "
            "ORD-BAD-002 (unknown store POPUP_99), ORD-BAD-003 (quantity 999) and FRG-BAD-001 "
            "(-99.9°C). Every rejection names the LinkML rule it broke."
        )
        sql = (
            f"SELECT order_id, store_id, quarantine_reason\n"
            f"FROM {c}.silver_coffee.quarantine_orders ORDER BY order_id"
        )
        rows = [
            {"order_id": "ORD-BAD-001", "quarantine_reason": "order_total_nzd_min_bound"},
            {"order_id": "ORD-BAD-002", "quarantine_reason": "store_id_pattern"},
            {"order_id": "ORD-BAD-003", "quarantine_reason": "quantity_max_bound"},
        ]
    elif any(k in q for k in ("revenue", "sales", "takings", "most money", "best")):
        ranked = sorted(cafes.values(), key=lambda x: -x["net_revenue_nzd"])
        top = ranked[0]
        answer = (
            f"{top['city']} ({top['store_id']}) made the most: ${top['net_revenue_nzd']:,.2f} net "
            f"from {top['paid_order_count']} paid orders. Fleet total was "
            f"${sum(x['net_revenue_nzd'] for x in ranked):,.2f}."
        )
        sql = (
            f"SELECT store_id, city, MEASURE(total_net_revenue_nzd) AS net_revenue_nzd,\n"
            f"       MEASURE(total_paid_orders) AS paid_orders\n"
            f"FROM {c}.gold_coffee.mv_daily_cafe_kpis\n"
            f"GROUP BY store_id, city ORDER BY net_revenue_nzd DESC"
        )
        rows = [
            {
                "store_id": x["store_id"],
                "city": x["city"],
                "net_revenue_nzd": x["net_revenue_nzd"],
                "paid_orders": x["paid_order_count"],
            }
            for x in ranked
        ]
    else:
        answer = (
            f"Warmer cafes sell more iced coffee. Auckland averaged {akl['avg_temp_c']}°C with "
            f"{akl['iced_drink_share_pct']}% of drinks iced, while Queenstown averaged "
            f"{zqn['avg_temp_c']}°C with only {zqn['iced_drink_share_pct']}% iced. Auckland "
            f"took ${akl['net_revenue_nzd']:,.2f} net over the period."
        )
        sql = (
            f"SELECT city, MEASURE(avg_daily_temp_c) AS avg_temp_c,\n"
            f"       MEASURE(avg_iced_drink_share_pct) AS iced_share_pct,\n"
            f"       MEASURE(total_net_revenue_nzd) AS net_revenue_nzd\n"
            f"FROM {c}.gold_coffee.mv_daily_cafe_kpis\nGROUP BY city ORDER BY avg_temp_c DESC"
        )
        rows = [
            {
                "city": x["city"],
                "avg_temp_c": x["avg_temp_c"],
                "iced_share_pct": x["iced_drink_share_pct"],
                "net_revenue_nzd": x["net_revenue_nzd"],
            }
            for x in sorted(cafes.values(), key=lambda x: -(x["avg_temp_c"] or 0))
        ]
    return {
        "mode": "demo",
        "question": question,
        "answer": answer,
        "generated_sql": sql,
        "rows": rows,
        "genie_fallback": fallback_reason,
    }


def _live_genie(question: str) -> dict[str, Any]:
    client = _workspace_client()
    msg = client.genie.start_conversation_and_wait(space_id=STATE.genie_space_id, content=question)
    texts, sql, rows = [], None, []
    for att in msg.attachments or []:
        text = getattr(getattr(att, "text", None), "content", None)
        if text:
            texts.append(text)
        query = getattr(att, "query", None)
        if query is not None and getattr(query, "query", None):
            sql = query.query
            if getattr(query, "description", None):
                texts.append(query.description)
            try:
                res = client.genie.get_message_attachment_query_result(
                    STATE.genie_space_id, msg.conversation_id, msg.message_id, att.attachment_id
                )
                stmt = res.statement_response
                cols = [col.name for col in stmt.manifest.schema.columns]
                rows = [
                    dict(zip(cols, r, strict=False)) for r in (stmt.result.data_array or [])[:20]
                ]
            except Exception:
                rows = []
    return {
        "mode": "live",
        "question": question,
        "answer": "\n\n".join(texts) or "Genie ran the query. See the generated SQL.",
        "generated_sql": sql,
        "rows": rows,
        "conversation_id": msg.conversation_id,
        "genie_fallback": None,
    }


@app.post("/api/genie/ask")
def ask_genie(payload: GenieAskRequest) -> dict[str, Any]:
    if STATE.demo_mode:
        return _demo_genie(payload.question)
    if not STATE.genie_space_id:
        return _demo_genie(payload.question, fallback_reason="GENIE_SPACE_ID is not set")
    return _live_or_error(lambda: _live_genie(payload.question))
