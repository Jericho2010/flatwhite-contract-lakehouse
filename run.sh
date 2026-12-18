#!/usr/bin/env bash
# Local quality gate: lint -> compile LinkML -> validate ODCS -> semver -> build -> test -> drift.
#   ./run.sh              run the full gate
#   ./run.sh --serve-app  start the local FastAPI demo app
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ "${1:-}" == "--serve-app" ]]; then
    APP_DIR="${KOWHAI_APP_DIR:-}"
    if [[ -z "$APP_DIR" ]]; then
        for candidate in apps/*/; do
            if [[ -f "${candidate}app.py" ]]; then APP_DIR="${candidate%/}"; break; fi
        done
    fi
    if [[ -z "$APP_DIR" || ! -f "$APP_DIR/app.py" ]]; then
        echo "[run] ERROR: no apps/<name>/app.py found (set KOWHAI_APP_DIR)." >&2
        exit 1
    fi
    echo "[run] Serving $APP_DIR/app.py at http://127.0.0.1:8000 ..."
    exec uv run uvicorn app:app --app-dir "$APP_DIR" --host 127.0.0.1 --port 8000 --reload
fi

echo "[run] 1/7 ruff check..."
uv run ruff check .

echo "[run] 2/7 Compiling LinkML -> ODCS + generated artefacts (kowhai-compile)..."
uv run kowhai-compile

echo "[run] 3/7 Validating ODCS v3.1.0 contracts (official JSON Schema + house rules)..."
uv run python -m kowhai_lakehouse.odcs_validation

echo "[run] 4/7 Contract semver gate (kowhai-contract-diff)..."
CONTRACT_BASE=""
if git rev-parse --verify -q origin/main >/dev/null; then
    CONTRACT_BASE="origin/main"
elif git rev-parse --verify -q main >/dev/null; then
    CONTRACT_BASE="main"
fi
if [[ -n "$CONTRACT_BASE" ]]; then
    uv run kowhai-contract-diff --base-ref "$CONTRACT_BASE"
else
    echo "[run]     no main branch to compare with; skipping."
fi

echo "[run] 5/7 Building wheel..."
if grep -qi 'duckdb' uv.lock; then
    echo "[run] ERROR: uv.lock contains duckdb." >&2
    exit 1
fi
uv build --wheel

echo "[run] 6/7 pytest..."
uv run pytest -q

echo "[run] 7/7 Checking generated artefacts are committed (no drift)..."
if ! git diff --exit-code -- generated/ contracts/ apps/barista-cockpit/generated/; then
    echo "[run] ERROR: generated/, contracts/ or apps/barista-cockpit/generated/ drifted from the LinkML model. Commit the output of kowhai-compile." >&2
    exit 1
fi
if [[ -n "$(git ls-files --others --exclude-standard -- generated/ contracts/ apps/barista-cockpit/generated/)" ]]; then
    echo "[run] ERROR: untracked generated files. Commit them." >&2
    git ls-files --others --exclude-standard -- generated/ contracts/ apps/barista-cockpit/generated/ >&2
    exit 1
fi

echo "[run] All checks passed."
