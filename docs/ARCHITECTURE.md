# The Flat White Lakehouse: architecture walkthrough

The Flat White Lakehouse is a teaching design for Kōwhai Coffee Co., a
fictional neighborhood coffee chain. It pairs **live, open-source weather from
Open-Meteo** with **three synthetic cafe feeds** so the example can feel
familiar without exposing anyone's real customer or store data.

This is a pure-Databricks reference architecture: Delta tables, Unity
Catalog, Spark, Lakeflow, Databricks Asset Bundles, Metric Views, Genie, and a
Databricks-native app. **DuckDB is not part of the design.** Contract checks
are intended to run in Spark, including in the audit wheel.

## Follow one cup of coffee through the system

### 1. Sources arrive as files

- Open-Meteo supplies current or historical weather for the configured
  locations. If the live request is unavailable, the generator records that
  it used its deterministic fallback series.
- Three synthetic feeds represent cafe point-of-sale activity, fridge-probe
  readings, and loyalty-member CDC events.

The feeds are written to Unity Catalog Volumes as landing files. Keeping the
landing area separate from the tables gives the ingestion pipeline a durable,
inspectable hand-off point.

### 2. Auto Loader preserves the arrival record in Bronze

Auto Loader discovers new files and appends their records to Bronze Delta
tables. Bronze retains source fields and ingestion context with minimal
interpretation. A malformed record is not silently discarded just because it
does not match today's business expectations.

This is why the -99.9°C probe event remains findable: it is evidence of what
the source sent, even though it should not become an ordinary Silver
temperature.

### 3. LinkML governs the Silver boundary

A version-controlled LinkML model describes the business fields, physical
constraints, and PII annotations. A project compiler turns that model into
four reviewed layers: ODCS v3.1.0 contracts, Spark Silver expectations, Unity
Catalog comments and mask definitions, and Pydantic models.

Silver processing uses those expectations to separate records:

- Values meeting the physical contract enter the accepted Silver tables.
- Values violating it, such as -99.9°C, enter a Silver quarantine table with
  enough original context and a reason to investigate.
- Valid readings that indicate a real incident, such as +9.4°C, remain in
  Silver so the food-safety rule can raise an alert downstream.

An AUTO CDC flow handles change events and out-of-order updates for entities
where the source feed represents changing state. It is not a substitute for
the physical quality boundary; CDC reconciliation and data validation solve
different problems.

Unity Catalog dynamic PII masking applies to Silver access. Raw Bronze is
restricted with its own grants; a mask does not make an otherwise
over-permissive raw zone safe.

### 4. Gold makes cafe operations understandable

Gold tables and materialized views organize the accepted Silver data into
questions an operator can answer: sales by cafe and day, weather alongside
sales, loyalty-member history, and cold-chain alerts. A warm but physically
plausible milk fridge should contribute to the alert count rather than vanish
as “bad data.”

Unity Catalog Metric Views define the business measures and dimensions in a
governed semantic layer. This keeps terms such as “sales” and “cold-chain
alert” consistent when they are used in SQL, Genie, and the operator
experience.

### 5. A Spark wheel checks the contract and records its work

A Python wheel deployed as a Databricks job runs the ODCS v3.1.0 contract
audit using Spark—not DuckDB or a local compatibility shim. The audit checks
the governed tables and writes a run ledger with the contract version,
results, and timestamps. That ledger makes contract health inspectable over
time rather than a one-off CI message.

### 6. Genie and the Barista Cockpit bring it to people

A Databricks Genie Space is grounded in the governed Gold and Metric View
definitions. The Barista Cockpit is a Databricks-native app for an operator
who would rather see cafe status and alerts than write SQL. Neither should
have to reinterpret the meaning of a metric: they inherit it from the
governed layer.

## Key governed objects

| Purpose | Unity Catalog objects |
|---|---|
| Silver core tables | `silver_coffee.silver_orders`, `silver_coffee.silver_fridge_telemetry`, `silver_coffee.silver_loyalty_members`, `silver_coffee.silver_loyalty_members_history`, `silver_coffee.silver_weather_hourly` |
| Silver quarantine | `silver_coffee.quarantine_orders`, `silver_coffee.quarantine_fridge_telemetry` |
| Gold marts | `gold_coffee.gold_daily_store_weather_sales`, `gold_coffee.gold_fridge_cold_chain_alerts` |
| Metric Views | `gold_coffee.mv_daily_cafe_kpis`, `gold_coffee.mv_fridge_health_kpis` |
| Governance logs | `governance_coffee.contract_audit_results`, `governance_coffee.operator_triage_log` |

## The flow, in one line

```text
Open-Meteo + 3 synthetic feeds
  -> Unity Catalog Volumes
  -> Auto Loader
  -> raw Bronze Delta
  -> LinkML-governed Silver + quarantine + AUTO CDC
  -> Gold materialized views + Unity Catalog Metric Views
  -> Spark-based ODCS audit wheel + run ledger
  -> Genie Space + Barista Cockpit native app
```

## Where to see it

The interactive Archify sources are
[`kowhai-platform-architecture.html`](diagrams/kowhai-platform-architecture.html),
[`kowhai-linkml-compilation-flow.html`](diagrams/kowhai-linkml-compilation-flow.html),
and
[`kowhai-notebooks-to-wheel-dab.html`](diagrams/kowhai-notebooks-to-wheel-dab.html).
PNG previews are companion assets under `docs/diagrams/images/`; the
six learning infographics live under `docs/infographics/`. These visuals are
not a second source of architectural truth; the text and deployable
definitions remain authoritative.

## Empirical Databricks Serverless Field Notes

An early Serverless validation pass taught an important operational lesson:
the orchestrator can report that its tasks completed while separate SQL
probes still find schema mismatches. Treat a successful job state as evidence
that the tasks ran, not as proof that every data assertion passed.

In that first pass, a direct Silver query found the synthetic
`FRG-BAD-001` reading in fridge quarantine. Other hand-written probes did not
all match the deployed column names, and the warm-reading Gold alert,
masking, Metric View, and audit-ledger checks were not all confirmed by that
pass. The useful outcome was not a blanket “green”; it was a concrete list of
assumptions to reconcile against the live schemas before claiming end-to-end
verification.

For a repeatable check, inspect the deployed table and Metric View schemas
first, then run one narrow query per assertion. Keep job status, query
success, and business-result assertions as separate pieces of evidence.
Workspace IDs, hostnames, and account-specific CLI profile names do not
belong in this architecture reference. Live counts and pass rates should be
added only after their corresponding queries succeed and the result has been
reviewed.

## Design choices worth noticing

- **Bronze records; Silver decides.** Preserving the arrival record makes
  quality incidents traceable and reprocessable.
- **Physical validity is not business safety.** The range check quarantines
  an unplugged probe; a valid warm reading raises an alert.
- **One meaning, generated interfaces.** LinkML reduces drift across contracts,
  Spark expectations, catalog governance, and Python validation.
- **Spark checks Spark data.** The contract audit stays on the Databricks
  execution path instead of translating through DuckDB.
- **Notebooks lead into packaging.** Exploration can become tested Python
  code, a wheel, and a repeatable DAB deployment.

This is a reference design, not a claim that every workspace-specific object
is already provisioned. Catalog names, cloud storage, identities, grants, and
app permissions must be configured for the target workspace.
