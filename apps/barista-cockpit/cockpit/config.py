"""Runtime configuration read from the environment on every call (tests can monkeypatch)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from cockpit.demo_data import DEMO_TRIAGE_SEED

APP_DIR = Path(__file__).resolve().parents[1]
STATIC_DIR = APP_DIR / "static"

_CATALOG_RE = re.compile(r"^[A-Za-z0-9_]+$")


class RuntimeState:
    """Environment-backed settings plus the in-memory demo triage log."""

    def __init__(self) -> None:
        self.triage_log: list[dict[str, Any]] = list(DEMO_TRIAGE_SEED)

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


STATE = RuntimeState()
