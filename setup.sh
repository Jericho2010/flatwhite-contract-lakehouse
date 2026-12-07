#!/usr/bin/env bash
# One-time local setup: sync the uv environment and build the deployable wheel.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if ! command -v uv >/dev/null 2>&1; then
    echo "[setup] ERROR: 'uv' is required. Install: curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
    exit 1
fi

echo "[setup] 1/3 Syncing Python >=3.11 environment (uv sync)..."
uv sync

echo "[setup] 2/3 Guarding the lockfile: zero DuckDB allowed..."
if grep -qi 'duckdb' uv.lock; then
    echo "[setup] ERROR: uv.lock contains duckdb. This project is 100% Databricks." >&2
    exit 1
fi

echo "[setup] 3/3 Building wheel (uv build --wheel)..."
uv build --wheel

echo "[setup] Done. Next: ./run.sh"
