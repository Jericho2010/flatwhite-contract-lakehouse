"""Databricks SQL Warehouse access (Statement Execution API, named parameters only)."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from cockpit.config import STATE


def workspace_client():
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient()


def execute_sql(statement: str, parameters: dict[str, Any] | None = None) -> list[dict]:
    """Run SQL on the warehouse with named parameters (``:name``); return rows as dicts."""
    from databricks.sdk.service.sql import StatementParameterListItem

    params = [
        StatementParameterListItem(
            name=name, value=None if value is None else str(value), type="STRING"
        )
        for name, value in (parameters or {}).items()
    ]
    resp = workspace_client().statement_execution.execute_statement(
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


def num(value: Any, digits: int = 2) -> float | None:
    if value is None or value == "":
        return None
    return round(float(value), digits)


def int_(value: Any) -> int:
    return int(float(value)) if value not in (None, "") else 0


def live_or_error(fn):
    """Run ``fn``; surface warehouse errors as HTTP 502 with a readable message."""
    try:
        return fn()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Databricks query failed: {exc}") from exc
