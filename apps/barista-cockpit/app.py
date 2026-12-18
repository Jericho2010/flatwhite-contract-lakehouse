"""Kōwhai Barista & Data Contract Cockpit: a Databricks App (FastAPI).

Live mode  : Databricks Serverless SQL Warehouse via the databricks-sdk Statement Execution
             API (named, typed parameters only) and the Genie Conversation API.
Demo mode  : a deterministic in-memory fixture (seed=42) with the same cafes and poison pills,
             so ``./run.sh --serve-app`` works offline in seconds.

Environment:
  KOWHAI_CATALOG            Unity Catalog catalog (default "workspace")
  DATABRICKS_WAREHOUSE_ID   SQL warehouse id (live mode)
  GENIE_SPACE_ID            Genie space id (live Genie)
  KOWHAI_DEMO_MODE          "1"/"true" forces demo, "0"/"false" forces live; unset means live
                            only when a warehouse id and DATABRICKS_HOST are both present

Routes live here; the pieces they use live in the ``cockpit`` package next to this file.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from cockpit import genie, queries, warehouse
from cockpit.config import STATE, STATIC_DIR, current_user
from cockpit.demo_data import (
    cafe_rollup,
    demo_contract_audit,
    demo_daily_rows,
    demo_quarantine,
    fleet_totals,
)
from cockpit.glass_box import load_glass_box_rules
from cockpit.governance import TRIAGE_COLUMNS, enum_literal, pattern

app = FastAPI(
    title="Kōwhai Barista & Data Contract Cockpit",
    version="1.0.0",
    description=(
        "Café pulse, bad data vs real alerts, promise (data contract) checks and Ask the Data."
    ),
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health(request: Request) -> dict[str, Any]:
    demo = STATE.demo_mode
    return {
        "status": "ok",
        "mode": "demo" if demo else "live",
        "catalog": STATE.catalog,
        "warehouse_configured": bool(STATE.warehouse_id),
        "genie_configured": bool(STATE.genie_space_id),
        "genie_mode": "live" if (not demo and STATE.genie_space_id) else "demo",
        "engine": "Databricks SQL Warehouse" if not demo else "in-memory fixture (seed=42)",
        "user": current_user(request),
    }


@app.get("/api/kpis")
def kpis() -> dict[str, Any]:
    if STATE.demo_mode:
        cafes = cafe_rollup(daily := demo_daily_rows())
        return {
            "mode": "demo",
            "source": "demo fixture mirroring gold_coffee.mv_daily_cafe_kpis",
            "fleet": fleet_totals(cafes),
            "cafes": cafes,
            "daily": daily,
        }
    return warehouse.live_or_error(queries.live_kpis)


@app.get("/api/quarantine")
def quarantine() -> dict[str, Any]:
    if STATE.demo_mode:
        return {"mode": "demo", **demo_quarantine()}
    return warehouse.live_or_error(queries.live_quarantine)


def _warning_count(summary: Any) -> int:
    """Warning-severity checks (e.g. freshness) recorded in an audit row's summary JSON."""
    try:
        return len(json.loads(summary or "{}").get("warning_checks") or [])
    except (TypeError, ValueError, AttributeError):
        return 0


@app.get("/api/contracts")
def contracts() -> dict[str, Any]:
    audit = (
        demo_contract_audit(STATE.catalog)
        if STATE.demo_mode
        else warehouse.live_or_error(queries.live_contracts)
    )
    latest_run = audit[0]["run_id"] if audit else None
    latest = [r for r in audit if r["run_id"] == latest_run]
    for row in audit:
        row["checks_warned"] = _warning_count(row.get("summary"))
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
            "checks_warned": sum(r["checks_warned"] for r in latest),
        },
        "linkml_rules": load_glass_box_rules(),
    }


# Allowed values and patterns come from kowhai_governance.yaml via generated/governance_tables.json.
EntityType = enum_literal("entity_type")
Severity = enum_literal("severity")
Disposition = enum_literal("disposition")


class TriageRequest(BaseModel):
    exception_id: str = Field(pattern=pattern("exception_id"))
    entity_type: EntityType
    entity_id: str = Field(pattern=pattern("entity_id"))
    store_id: str | None = Field(default=None, pattern=pattern("store_id"))
    severity: Severity
    disposition: Disposition
    operator_note: str = Field(default="", max_length=500)
    # Only honoured in demo mode. In live mode the signed-in user from the Databricks Apps
    # proxy headers is recorded instead, so the audit log cannot be spoofed by the client.
    triaged_by: str | None = Field(default=None, min_length=2, max_length=80)


_TRIAGE_COLUMNS = ", ".join(TRIAGE_COLUMNS)


@app.get("/api/triage")
def list_triage() -> dict[str, Any]:
    if STATE.demo_mode:
        rows = sorted(STATE.triage_log, key=lambda r: r["triaged_at"], reverse=True)
        return {"mode": "demo", "count": len(rows), "items": rows}

    def _q() -> list[dict]:
        return warehouse.execute_sql(
            f"""
            SELECT triage_id, CAST(triaged_at AS STRING) AS triaged_at, exception_id,
                   entity_type, entity_id, store_id, severity, disposition, operator_note,
                   triaged_by
            FROM {STATE.catalog}.governance_coffee.operator_triage_log
            ORDER BY triaged_at DESC LIMIT 50
            """
        )

    rows = warehouse.live_or_error(_q)
    return {"mode": "live", "count": len(rows), "items": rows}


@app.post("/api/triage", status_code=201)
def create_triage(payload: TriageRequest, request: Request) -> dict[str, Any]:
    user = current_user(request)
    if STATE.demo_mode:
        triaged_by = user or payload.triaged_by or "demo.barista"
    elif user:
        triaged_by = user
    else:
        raise HTTPException(
            status_code=401,
            detail="No signed-in user: the Databricks Apps proxy did not forward an identity.",
        )
    record = {
        "triage_id": f"tr-{uuid.uuid4().hex[:10]}",
        "triaged_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **payload.model_dump(),
        "triaged_by": triaged_by,
    }
    if STATE.demo_mode:
        STATE.triage_log.append(record)
        return {"status": "persisted", "mode": "demo", "record": record}

    def _insert() -> None:
        warehouse.execute_sql(
            f"""
            INSERT INTO {STATE.catalog}.governance_coffee.operator_triage_log
                ({_TRIAGE_COLUMNS})
            VALUES (:triage_id, CAST(:triaged_at AS TIMESTAMP), :exception_id, :entity_type,
                    :entity_id, :store_id, :severity, :disposition, :operator_note,
                    :triaged_by)
            """,
            {k: record[k] for k in TRIAGE_COLUMNS},
        )

    warehouse.live_or_error(_insert)
    return {"status": "persisted", "mode": "live", "record": record}


class GenieAskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)


@app.post("/api/genie/ask")
def ask_genie(payload: GenieAskRequest) -> dict[str, Any]:
    if STATE.demo_mode:
        return genie.demo_genie(payload.question)
    if not STATE.genie_space_id:
        return genie.demo_genie(payload.question, fallback_reason="GENIE_SPACE_ID is not set")
    return warehouse.live_or_error(lambda: genie.live_genie(payload.question))
