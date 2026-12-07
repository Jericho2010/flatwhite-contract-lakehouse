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

## Deploy to Databricks

You need a Databricks workspace, Databricks CLI 1.3.0 or later, Python 3,
`uv`, permission to create the configured Unity Catalog objects, and a
Serverless SQL Warehouse. The deploy script verifies CLI authentication and
auto-detects a warehouse when one is available. If necessary, sign in with a
named profile:

```bash
databricks auth login --host https://<your-workspace-url> --profile flatwhite
```

Then build and deploy the bundle and app:

```bash
./setup.sh
./scripts/deploy_databricks.sh --profile flatwhite --deploy-app
```

The script defaults the catalog to `workspace`; override it with
`--catalog <catalog>`, and optionally pass `--warehouse-id <id>` if automatic
warehouse selection is unsuitable. It validates and deploys the bundle,
runs the four-task `kowhai_e2e_orchestrator`, then deploys
`kowhai-barista-cockpit`. On a first deploy it may defer Genie creation until
after the job creates Gold Metric Views, then deploy Genie and the app.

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

The four-task job also creates `governance_coffee.operator_triage_log` for
operator dispositions on exceptions. These names match the LinkML-generated
contracts, pipeline definitions, and the bootstrap notebook.

## Verified Serverless run

The public-safe receipt at `docs/LIVE_VERIFICATION_RECEIPT.json` records one
Databricks Serverless run with `overall_pass: true`: all 4/4 orchestrator
tasks completed, including the notebook-to-wheel audit; 384 live Open-Meteo
rows were present; all three POS poison pills and `FRG-BAD-001` (-99.9°C)
were quarantined; `FRG-ALERT-001` (+9.4°C) appeared in Auckland's Gold
cold-chain alerts; the Silver email mask returned
`ar***@kiwi-coffee.example`; both shared-measure queries succeeded; and all
109 Spark-based data-contract checks passed with no failures.

This is a verified snapshot from one run, not a guarantee about every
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
- **The app or Genie cannot query a metric:** check the configured warehouse,
  source Metric Views, and Unity Catalog grants.

Workspace permissions, outbound network access to Open-Meteo, quotas, and
first-time resource creation affect deployment time and results. Review
access, retention, and cost settings with your platform owners before using
this teaching project beyond a learning environment.
