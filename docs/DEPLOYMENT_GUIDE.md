# Run the cafe data example

This project follows cafe records from their arrival through quality checks
to useful measures and alerts. Use the local demo to explore the Barista
Cockpit, or deploy the workflow and app to a Databricks workspace. Kōwhai
Coffee Co. and its cafe records are fictional; weather is requested live
from Open-Meteo, with a deterministic fallback recorded if the request
cannot be completed.

The deployment uses a Databricks Asset Bundle (DAB): a project definition
that describes the workspace jobs, pipeline, and app.

## Local demo

Requirements: Git, Python 3.11 or later, and `uv`.

```bash
./setup.sh
./run.sh --serve-app
```

`setup.sh` syncs the environment and builds the Python wheel. The `--serve-app`
option starts the local FastAPI app on `http://127.0.0.1:8000`; stop it with
`Ctrl-C`. To run the full local quality gate instead, use `./run.sh`.

## Release path at a glance

A change reaches the workspace in three stages. Each stage has an
interactive Archify diagram whose nodes link to the source lines they
describe.

1. **Gate the change.** Edit `models/`, then run `./run.sh`: ruff, compile,
   ODCS lint, the contract semver gate, wheel build, pytest and the drift
   check. A pull request runs the same gates in GitHub Actions. Merge when
   it is green.
2. **Deploy.** `scripts/deploy_databricks.sh` checks the CLI sign-in and
   warehouse, validates the bundle, checks the Genie tables, deploys the
   bundle and runs the job.
3. **Run the job, then start the app.** The four-task job builds and checks
   the data. The app is deployed last.

![Release sequence](diagrams/images/kowhai-release-sequence.png)

Interactive: [`kowhai-release-sequence.html`](diagrams/kowhai-release-sequence.html)

## Deploy to Databricks

You need a Databricks workspace, Databricks CLI 1.3.0 or later, Python 3,
`uv`, permission to create the configured Unity Catalog objects, and a
Serverless SQL Warehouse. If necessary, sign in with a named profile:

```bash
databricks auth login --host https://<your-workspace-url> --profile flatwhite
```

Then build and deploy the bundle, job and app:

```bash
./setup.sh
./scripts/deploy_databricks.sh --profile flatwhite --deploy-app
```

Options: `--catalog <catalog>` (default `workspace`), `--warehouse-id <id>`
(default: the first serverless warehouse) and `--deploy-app` (otherwise the
app step is skipped).

### What the script does

![deploy_databricks.sh decision flow](diagrams/images/kowhai-deploy-script.png)

Interactive: [`kowhai-deploy-script.html`](diagrams/kowhai-deploy-script.html)

| Step | Command | Notes |
|---|---|---|
| 1. Preflight | `databricks current-user me`, `warehouses list` | Stops if the CLI is not signed in or no warehouse is found. |
| 2. Validate | `databricks bundle validate -t dev` | Passes the catalog and warehouse as bundle variables. |
| 3. Genie table check | `databricks tables get` for each Genie source | Reads the sources from `src/genie/kowhai_coffee_genie.geniespace.json`. |
| 4. Deploy and run | `bundle deploy`, then `bundle run kowhai_e2e_orchestrator` | Builds and uploads the wheel; waits for the job. |
| 5. App | `bundle run kowhai_barista_cockpit` | Only with `--deploy-app`. |

The script uses `set -euo pipefail`, so any failed call stops it. Because
`bundle run` waits for the job, a failed task (for example a contract error)
fails the deploy.

### First run and new Genie tables

A Genie Space can only be created or updated once every table it uses
exists, and the job creates those tables. So when step 3 finds a missing
table (on a new workspace, or after a new table is added to Genie), the
script bootstraps first:

1. It copies the repo's files and `dist/` into a temporary folder. The repo
   itself is never moved or edited.
2. In that copy it removes the missing tables from the Genie spec, so the
   existing Genie Space and app are updated in place. On a brand-new
   workspace, where none of the tables exist yet, it leaves out the Genie
   Space and the app instead.
3. It deploys the copy and runs the job, which creates the tables.
4. It re-deploys the full bundle from the repo, which adds the missing
   tables to Genie.

### App configuration

The app's start command and environment live in `resources/apps.yml` (the
bundle), not in an `app.yaml` in the app folder. `KOWHAI_CATALOG`,
`DATABRICKS_WAREHOUSE_ID` and `GENIE_SPACE_ID` are therefore always the
values this bundle deployed. Deploy the app with `bundle run` (as the script
does). A plain `databricks apps deploy` ignores the bundle's config and
starts the app with the default `python app.py`, which fails.

### The orchestrator job

![kowhai_e2e_orchestrator tasks](diagrams/images/kowhai-orchestrator-job.png)

Interactive: [`kowhai-orchestrator-job.html`](diagrams/kowhai-orchestrator-job.html)

| Task | Runs | Writes | Fails when |
|---|---|---|---|
| 1. `bootstrap_and_ingest` | Notebook 02 | Schemas, the `raw_landing` volume, four JSONL feeds | Landing fails |
| 2. `run_coffee_medallion_pipeline` | Lakeflow pipeline, full refresh | Bronze, Silver, `quarantine_*`, Gold | The pipeline fails |
| 3. `apply_uc_governance_and_metrics` | Notebook 03 | Masks, comments, governance tables, two Metric Views | Any SQL statement fails, or a Metric View is missing |
| 4. `verify_odcs_contracts_wheel` | Wheel entry point `kowhai-verify-contracts` | One `contract_audit_results` row per contract | A contract has an error-severity failure |

In Silver, a **drop** rule moves a bad row to quarantine. A **warn** rule
keeps the row and records the violation in the pipeline's expectation
metrics. In task 4, freshness and the orphaned-member check are
warning-severity: they are recorded in the audit summary but do not fail
the job.

## Verify the deployed objects

Open a Databricks SQL editor connected to the deployment's warehouse and
replace `<catalog>` below with the catalog passed to the deploy script
(default: `workspace`).

**Confirm all four Bronze feeds landed:**

```sql
USE CATALOG <catalog>;

SELECT 'weather' AS feed_name, COUNT(*) AS row_count
FROM bronze_coffee.bronze_weather_hourly
UNION ALL
SELECT 'POS orders', COUNT(*)
FROM bronze_coffee.bronze_pos_orders
UNION ALL
SELECT 'fridge telemetry', COUNT(*)
FROM bronze_coffee.bronze_fridge_telemetry
UNION ALL
SELECT 'loyalty CDC', COUNT(*)
FROM bronze_coffee.bronze_loyalty_cdc;
```

**Confirm the valid +9.4°C teaching reading passed the Silver physical
range:**

```sql
SELECT reading_id, store_id, milk_temp_c
FROM silver_coffee.silver_fridge_telemetry
WHERE reading_id = 'FRG-ALERT-001';
```

**Confirm the impossible -99.9°C probe is quarantined:**

```sql
SELECT reading_id, milk_temp_c, quarantine_reason, raw_record
FROM silver_coffee.quarantine_fridge_telemetry
WHERE reading_id = 'FRG-BAD-001';
```

**Confirm the warm but valid reading becomes a Gold alert:**

```sql
SELECT reading_id, store_id, milk_temp_c, cold_chain_status, cold_chain_alert_flag
FROM gold_coffee.gold_fridge_cold_chain_alerts
WHERE reading_id = 'FRG-ALERT-001';
```

**Check the dynamic PII mask as an ordinary reader and as a member of
`kowhai_pii_readers`:**

```sql
SELECT member_id, customer_email
FROM silver_coffee.silver_loyalty_members
WHERE member_id = 'MEM-0001';
```

The authorized group receives the original email; other readers receive the
generated masked form. The mask is on the current and history Silver tables.

**Verify both Unity Catalog Metric Views exist and can answer measures:**

```sql
SHOW VIEWS IN gold_coffee LIKE 'mv_*';

SELECT MEASURE(total_net_revenue_nzd) AS net_revenue_nzd
FROM gold_coffee.mv_daily_cafe_kpis;

SELECT MEASURE(cold_chain_alert_count) AS alert_count
FROM gold_coffee.mv_fridge_health_kpis;
```

**Inspect the Spark-based data-contract audit ledger:**

```sql
SELECT run_id, contract_id, contract_file, passed, checks_total, checks_failed,
       executed_at, summary
FROM governance_coffee.contract_audit_results
ORDER BY executed_at DESC
LIMIT 20;
```

**See the warnings from the latest contract run** (freshness and the
orphaned-member check):

```sql
SELECT contract_id, passed, get_json_object(summary, '$.warning_checks') AS warnings
FROM governance_coffee.contract_audit_results
WHERE run_id = (SELECT max_by(run_id, executed_at)
                FROM governance_coffee.contract_audit_results)
ORDER BY contract_id;
```

**See warn rules as pipeline metrics, not drops** (replace `<pipeline_id>`
with the id of `kowhai_coffee_medallion`):

```sql
SELECT e.origin.flow_name, x.name, x.passed_records, x.failed_records
FROM event_log('<pipeline_id>') e
LATERAL VIEW explode(from_json(
  e.details:flow_progress:data_quality:expectations,
  'array<struct<name:string,dataset:string,passed_records:bigint,failed_records:bigint>>')) t AS x
WHERE e.event_type = 'flow_progress' AND x.name = 'order_total_matches_lines';
```

Task 3 also creates `governance_coffee.operator_triage_log` for operator
dispositions on exceptions. Both governance tables are defined in
`models/linkml/kowhai_governance.yaml`.

## Verified Serverless run

The public-safe receipt at `docs/LIVE_VERIFICATION_RECEIPT.json` records one
Databricks Serverless run with `overall_pass: true`: all 4/4 orchestrator
tasks completed, including the notebook-to-wheel audit; 384 live Open-Meteo
rows were present; all three POS poison pills and `FRG-BAD-001` (-99.9°C)
were quarantined; `FRG-ALERT-001` (+9.4°C) appeared in Auckland's Gold
cold-chain alerts; the Silver email mask returned
`ar***@kiwi-coffee.example`; both shared-measure queries succeeded; and all
109 Spark-based data-contract checks passed with no failures.

A later run on 2026-12-18 used the model-driven contracts. That run included
the first-run bootstrap path, because the new weather quarantine table did
not exist yet. Results:

- All 4/4 tasks succeeded.
- 6/6 contracts passed, with 179 checks and 0 errors.
- Freshness was checked on all six tables, including the Gold materialized
  views.
- One warning was recorded: 6 orders reference loyalty members that no
  longer exist.
- The warn rule `order_total_matches_lines` appeared as a pipeline metric.
- The app started from the bundle's config.

These are verified snapshots from single runs, not a guarantee about every
workspace. For a new deployment, rerun the SQL checks above and distinguish
an empty result from a successful non-empty validation. The video walkthrough
and animated preview are available in `media/`.

## Troubleshooting

- **Bronze is empty:** inspect the landing Volume and the bootstrap task's
  run output; verify Auto Loader is reading the configured paths.
- **A record is quarantined:** compare the source value with the generated
  expectation and review its `quarantine_reason` before changing the model.
- **The masked email looks wrong:** check the column mask, effective table
  grants, and membership of `kowhai_pii_readers`.
- **The audit ledger is empty:** inspect the wheel task's run output and
  confirm its identity can read the Silver/Gold tables and write the
  governance schema.
- **Genie update fails with "Table ... does not exist" (403):** a table the
  Genie spec names has not been created yet. Re-run the deploy script: its
  Genie table check bootstraps the job first.
- **"Cannot deploy app ... active deployment in progress":** wait for the
  current app deployment to finish (`databricks apps get
  kowhai-barista-cockpit`), then re-run the app step.
- **The app starts with `python app.py` and fails:** it was deployed without
  the bundle's config. Deploy it with
  `databricks bundle run -t dev kowhai_barista_cockpit`.
- **A contract warning appears:** warnings do not fail the job. Review the
  `warning_checks` in the audit summary, then decide whether the data or the
  model needs to change.
- **The app or Genie cannot query a metric:** check the configured warehouse,
  source Metric Views, and Unity Catalog grants.

Workspace permissions, outbound network access to Open-Meteo, quotas, and
first-time resource creation affect deployment time and results. Review
access, retention, and cost settings with your platform owners before using
this teaching project beyond a learning environment.
