#!/usr/bin/env bash
set -euo pipefail

# One-command Databricks Free Edition deployer for The Flat White Lakehouse
# (Kōwhai Coffee Co.). Authenticated Databricks CLI (v1.3.0+) + Serverless SQL Warehouse.
#
# Usage:
#   ./scripts/deploy_databricks.sh [--profile <name>] [--warehouse-id <id>] [--catalog <name>] [--deploy-app]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$REPO_ROOT"

PROFILE=""
WAREHOUSE_ID=""
CATALOG="workspace"
DEPLOY_APP="false"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --profile)
            PROFILE="${2:?--profile requires a value}"
            shift 2
            ;;
        --warehouse-id)
            WAREHOUSE_ID="${2:?--warehouse-id requires a value}"
            shift 2
            ;;
        --catalog)
            CATALOG="${2:?--catalog requires a value}"
            shift 2
            ;;
        --deploy-app)
            DEPLOY_APP="true"
            shift
            ;;
        -h|--help)
            sed -n '3,9p' "$0"
            exit 0
            ;;
        *)
            echo "[deploy] Unknown argument: $1" >&2
            exit 2
            ;;
    esac
done

if ! command -v databricks >/dev/null 2>&1; then
    echo "[deploy] ERROR: Databricks CLI (>= 1.3.0) not found." >&2
    echo "[deploy] Install: curl -fsSL https://raw.githubusercontent.com/databricks/setup-cli/main/install.sh | sh" >&2
    exit 1
fi

PROFILE_ARGS=()
if [[ -n "$PROFILE" ]]; then
    PROFILE_ARGS=(--profile "$PROFILE")
fi

echo "[deploy] 1/5 Verifying Databricks CLI authentication..."
USER_JSON="$(databricks "${PROFILE_ARGS[@]}" current-user me --output json)"
DBX_USER="$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("userName",""))' <<< "$USER_JSON")"
if [[ -z "$DBX_USER" ]]; then
    echo "[deploy] ERROR: Could not resolve current Databricks user. Run: databricks auth login --host https://<your-workspace>" >&2
    exit 1
fi
echo "[deploy] Authenticated as ${DBX_USER}."

if [[ -z "$WAREHOUSE_ID" ]]; then
    echo "[deploy] Auto-detecting Serverless SQL Warehouse..."
    WH_JSON="$(databricks "${PROFILE_ARGS[@]}" warehouses list --output json)"
    WAREHOUSE_ID="$(python3 -c '
import json, sys
whs = json.load(sys.stdin)
serverless = [w for w in whs if w.get("enable_serverless_compute")]
chosen = serverless[0] if serverless else (whs[0] if whs else None)
print(chosen["id"] if chosen else "")
' <<< "$WH_JSON")"
    if [[ -z "$WAREHOUSE_ID" ]]; then
        echo "[deploy] ERROR: No SQL Warehouse found. Pass --warehouse-id <id> explicitly." >&2
        exit 1
    fi
fi
echo "[deploy] Target catalog: ${CATALOG} | warehouse_id=${WAREHOUSE_ID}"

echo "[deploy] 2/5 Validating Databricks Asset Bundle (dev)..."
databricks "${PROFILE_ARGS[@]}" bundle validate -t dev \
    --var="catalog=${CATALOG}" \
    --var="warehouse_id=${WAREHOUSE_ID}"

BUNDLE_VARS=(--var="catalog=${CATALOG}" --var="warehouse_id=${WAREHOUSE_ID}")

# The Genie Space can only be created or updated once every table and Metric View it
# references exists, and those are made by the orchestrator job. Check each one explicitly
# (rather than guessing from a failed deploy), so a newly added Genie table also bootstraps.
GENIE_JSON="src/genie/kowhai_coffee_genie.geniespace.json"
MISSING_GENIE_TABLES=()
while IFS= read -r ident; do
    if ! databricks "${PROFILE_ARGS[@]}" tables get "$ident" >/dev/null 2>&1; then
        MISSING_GENIE_TABLES+=("$ident")
    fi
done < <(python3 - "$GENIE_JSON" "$CATALOG" <<'PY'
import json, sys
spec = json.load(open(sys.argv[1]))
for group in ("tables", "metric_views"):
    for item in spec.get("data_sources", {}).get(group, []):
        _, rest = item["identifier"].split(".", 1)
        print(f"{sys.argv[2]}.{rest}")
PY
)

if [[ ${#MISSING_GENIE_TABLES[@]} -eq 0 ]]; then
    echo "[deploy] 3/5 Deploying flatwhite-contract-lakehouse bundle..."
    databricks "${PROFILE_ARGS[@]}" bundle deploy -t dev "${BUNDLE_VARS[@]}"
    echo "[deploy] 4/5 Running 4-task kowhai_e2e_orchestrator job..."
    databricks "${PROFILE_ARGS[@]}" bundle run -t dev "${BUNDLE_VARS[@]}" kowhai_e2e_orchestrator
else
    echo "[deploy] 3/5 Genie Space tables not created yet: ${MISSING_GENIE_TABLES[*]}"
    echo "[deploy]     Bootstrapping from a staged copy so the job can create them first."
    echo "[deploy]     The repo is not modified."
    STAGE_DIR="$(mktemp -d)"
    trap 'rm -rf "$STAGE_DIR"' EXIT
    git ls-files -co --exclude-standard -z | xargs -0 cp --parents -t "$STAGE_DIR"
    if [[ -d dist ]]; then
        cp -r dist "$STAGE_DIR/"
    fi
    # Drop the missing tables from the staged Genie spec, so an existing Genie Space and App
    # are updated in place rather than removed. On a brand-new workspace (nothing exists
    # yet) a Genie Space cannot be created at all, so the staged copy leaves out the Genie
    # Space and the App (which references the Genie Space id) instead.
    REMAINING="$(python3 - "$STAGE_DIR/$GENIE_JSON" "${MISSING_GENIE_TABLES[@]}" <<'PY'
import json, sys
path, missing = sys.argv[1], {m.split(".", 1)[1] for m in sys.argv[2:]}
spec = json.load(open(path))
left = 0
for group in ("tables", "metric_views"):
    items = spec.get("data_sources", {}).get(group, [])
    kept = [i for i in items if i["identifier"].split(".", 1)[1] not in missing]
    spec["data_sources"][group] = kept
    left += len(kept)
json.dump(spec, open(path, "w"), indent=2, ensure_ascii=False)
print(left)
PY
)"
    if [[ "$REMAINING" -eq 0 ]]; then
        echo "[deploy]     Brand-new workspace: deploying without the Genie Space and App first."
        rm -f "$STAGE_DIR/resources/genie_spaces.yml" "$STAGE_DIR/resources/apps.yml"
    fi
    (
        cd "$STAGE_DIR"
        databricks "${PROFILE_ARGS[@]}" bundle deploy -t dev "${BUNDLE_VARS[@]}"
        echo "[deploy] 4/5 Running 4-task kowhai_e2e_orchestrator job (bootstrap)..."
        databricks "${PROFILE_ARGS[@]}" bundle run -t dev "${BUNDLE_VARS[@]}" \
            kowhai_e2e_orchestrator
    )
    rm -rf "$STAGE_DIR"
    trap - EXIT
    echo "[deploy]     Re-deploying the full bundle (with Genie Space and App) from the repo..."
    databricks "${PROFILE_ARGS[@]}" bundle deploy -t dev "${BUNDLE_VARS[@]}"
fi

if [[ "$DEPLOY_APP" == "true" ]]; then
    echo "[deploy] 5/5 Starting and deploying kowhai-barista-cockpit Databricks App..."
    # bundle run deploys the app with the bundle's config (command + env, including the
    # Genie Space id); a plain "apps deploy" would ignore that config.
    databricks "${PROFILE_ARGS[@]}" bundle run -t dev "${BUNDLE_VARS[@]}" kowhai_barista_cockpit
    echo "[deploy] App deployed. Status: databricks apps get kowhai-barista-cockpit"
else
    echo "[deploy] 5/5 Skipping Databricks App deploy (re-run with --deploy-app to start kowhai-barista-cockpit)."
fi

echo "[deploy] Done! Inspect UC Metric Views, quarantine tables, and contract_audit_results in docs/DEPLOYMENT_GUIDE.md."
