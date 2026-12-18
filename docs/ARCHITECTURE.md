# How cafe records become useful answers

Imagine a cafe manager checking the fridge before opening. One probe reports
**-99.9°C**, probably because the sensor is broken. Another reports
**+9.4°C**: a believable reading that may mean the milk got too warm. The
system must keep the original evidence, set aside the impossible reading,
and still alert someone about the real risk.

The Flat White Lakehouse makes that story visible with four fictional cafes,
synthetic order, fridge, and loyalty records, and live weather from
Open-Meteo. The project runs on Databricks, a cloud workbench for the data
pipeline, shared business measures, plain-English AI questions, and the live
Barista Cockpit app.

## The three-station kitchen

The project uses a three-stage path, often called Bronze, Silver, and Gold:

1. **Bronze is the receiving dock.** Keep what arrived, with enough context
   to trace it. Do not decide whether a business value is good or bad here.
2. **Silver is the rulebook gate.** Check each record against the agreed
   rules. Keep acceptable records; place impossible values in quarantine
   with their reason. A reading can be physically possible and still need
   an alert.
3. **Gold is the serving counter.** Present trusted measures and useful
   alerts for people and reporting tools.

The **-99.9°C** probe is outside the fridge sensor's allowed physical range,
so Silver quarantines it. The **+9.4°C** reading is inside that range, so it
passes Silver and appears in Gold as a cold-chain alert. One number is a
likely equipment fault; the other may be a real food-safety problem.

## How one readable rulebook guides the system

**LinkML** is the readable, version-controlled rulebook for the business
meaning of fields and values. It is not a service watching each row in
Databricks. The project compiler uses that rulebook to produce four useful
outputs:

- **ODCS v3.1.0 contracts:** readable promises about tables and data quality.
- **Spark Silver expectations:** checks that accept or quarantine records.
- **Unity Catalog comments and privacy masks:** descriptions and access rules
  for governed tables.
- **Pydantic models:** typed checks for Python code.

The umbrella model is `models/linkml/kowhai_enterprise.yaml`. It imports the
shared types, point-of-sale and fridge fields, loyalty and weather fields,
and business measures. The generated artifacts are reviewed and checked in
before deployment, so the data pipeline and people-facing tools can use the
same meaning.

The model also carries the settings the compiler needs, so nothing about a
table is written twice:

- **Class annotations** name each governed table (`table`, `object_type`,
  `primary_key`) and, for tables with a contract, its id, name, purpose,
  freshness promise and `contract_version`.
- **Schema annotations** in `kowhai_common.yaml` hold business constants such
  as `cold_chain_threshold_c`. Descriptions write `{cold_chain_threshold_c}`
  and the compiler fills in the value everywhere, including the Gold
  pipeline.
- **Metric Views** live as YAML in `models/metric_views/`.
- **Governance tables** (the contract audit ledger and the operator triage log)
  are LinkML classes too, in `kowhai_governance.yaml`. The compiler writes
  their DDL, and the verifier and the Barista Cockpit read their columns and
  allowed values from `generated/governance_tables.json`.
- The store-code pattern is defined once on the `StoreId` type. Store-code
  fields repeat it (the Pydantic generator only reads field patterns), and
  the compiler fails if any copy differs.

## Follow the records

### 1. Weather and cafe feeds arrive

- Open-Meteo provides current or historical weather for configured
  locations. If the live request is unavailable, the data generator records
  that it used a deterministic fallback series.
- Three synthetic feeds represent point-of-sale orders, fridge-probe
  readings, and loyalty-member changes.

The files first land in a Unity Catalog Volume, Databricks' governed storage
area for files. This is a durable hand-off between feed generation and table
ingestion.

### 2. Bronze keeps the original evidence

Auto Loader is Databricks' file-ingestion service; it discovers new files
and appends their records to Bronze Delta tables. Bronze keeps source fields
and ingestion context with minimal interpretation. An unfamiliar or
physically impossible value is not silently discarded at the door.

That is why the -99.9°C probe event remains findable even though it should
not become an ordinary Silver temperature average.

### 3. Silver checks, explains, and protects

Lakeflow Declarative Pipelines is the Databricks workflow that turns incoming
records into governed tables. It applies the generated LinkML expectations:

- Records that meet the physical rules enter the accepted Silver tables.
- Records that violate those rules, such as -99.9°C, enter a Silver
  quarantine table with their original context and the rule they failed.
- A valid reading such as +9.4°C remains in Silver so the food-safety rule
  can raise an alert downstream.

Not every rule should throw a record away. A rule marked `on_violation: warn`
in the model keeps the record and only counts the violation in the
pipeline's expectation metrics. Its contract check is a warning, not an
error. Two examples in the orders model:

- **Cross-field rule:** a LinkML class rule says `order_total_nzd` equals
  `{quantity} * {unit_price_nzd}`. The compiler turns it into Spark SQL with
  a one-cent tolerance. It warns rather than drops, because a till discount
  can explain a difference.
- **Referential rule:** `member_id` references
  `silver_loyalty_members.member_id`. This becomes an ODCS foreign-key
  relationship plus a warning check run by the verifier. It needs a join, so
  it is checked against the contract rather than in the streaming pipeline.
  It warns because a member who asks to be forgotten leaves past orders
  behind.

The loyalty feed contains changes over time. An automated change-data
capture flow (AUTO CDC) reconciles those changes, including out-of-order
updates, into current and history tables. This handles changing state; it
does not replace the Silver quality boundary.

Unity Catalog controls access and descriptions for Databricks data. Its
dynamic email mask is applied to Silver loyalty tables. Bronze has separate
access grants; a mask on Silver does not make an unrestricted raw table safe.

### 4. Gold makes cafe operations understandable

Gold tables and materialized views organize accepted records into questions
an operator can answer: sales by cafe and day, weather alongside sales, and
cold-chain alerts. A warm but physically possible fridge reading belongs in
the alert count rather than being hidden as a malformed value.

Unity Catalog Metric Views define shared business measures and dimensions,
so terms such as “net revenue” and “fridge alert” keep the same meaning in
SQL, Genie, and the Barista Cockpit.

### 5. A tested Python package checks the promises

The project turns reusable Python code into a wheel, a versioned package
that a job can install and run. The job checks the ODCS contracts against
governed tables with Spark and records the results in an audit ledger. This
makes contract health reviewable over time, rather than only showing a
one-time test result.

Six contracts cover the four Silver tables and both Gold tables. Each check
has a severity. Error checks (columns, keys, rules, privacy masks) decide
whether a table keeps its promise. Warning checks are reported in the ledger
and the cockpit but never fail the job. The freshness promise in each
contract is a warning check: it compares the minutes since the table last
changed with the contract's latency limit.

### 6. Genie and the Barista Cockpit bring results to people

Databricks Genie is an AI question-and-answer tool grounded in the governed
tables and shared measure definitions. The Barista Cockpit is a Databricks
app for someone who wants cafe status, weather, explanations, and alerts
without writing SQL. Both use the definitions established earlier in the
flow.

## Key governed tables and measures

| Purpose | Unity Catalog objects |
|---|---|
| Silver tables | `silver_coffee.silver_orders`, `silver_coffee.silver_fridge_telemetry`, `silver_coffee.silver_loyalty_members`, `silver_coffee.silver_loyalty_members_history`, `silver_coffee.silver_weather_hourly` |
| Silver quarantine | `silver_coffee.quarantine_orders`, `silver_coffee.quarantine_fridge_telemetry`, `silver_coffee.quarantine_weather_hourly` |
| Gold tables | `gold_coffee.gold_daily_store_weather_sales`, `gold_coffee.gold_fridge_cold_chain_alerts` |
| Shared measures | `gold_coffee.mv_daily_cafe_kpis`, `gold_coffee.mv_fridge_health_kpis` |
| Audit and operator follow-up | `governance_coffee.contract_audit_results`, `governance_coffee.operator_triage_log` |

The complete path is:

```text
Open-Meteo weather + 3 synthetic cafe feeds
  -> Unity Catalog Volume
  -> Auto Loader
  -> Bronze: original records
  -> Silver: accepted records + explained quarantine + change reconciliation
  -> Gold: shared measures + operational alerts
  -> Spark contract audit + results ledger
  -> Genie Q&A + Barista Cockpit
```

## What the live run showed

One Databricks Serverless verification run completed all 4/4 automated job
tasks, including the notebook-to-wheel contract audit. It received 384 live
Open-Meteo weather rows, quarantined all three unusual POS orders and the
-99.9°C fridge probe, and surfaced the Auckland +9.4°C reading as a Gold
alert. The Silver privacy mask returned `ar***@kiwi-coffee.example`, and all
109 contract checks passed with no failures. The Barista Cockpit was also
verified running with live cafe measures and weather. These are results from
one run, not a guarantee about every workspace.

### Empirical Databricks Serverless field notes

A successful job status tells us that its tasks completed; separate queries
are still needed to verify the resulting data. The live check therefore
reviewed the job, the quarantine rows, the Gold alert, the Silver mask, the
shared-measure queries, and the audit ledger as distinct pieces of evidence.
When repeating the check, inspect the deployed table and measure names
first, then run a focused query for each claim.

Workspace IDs, hostnames, and account-specific CLI profile names do not
belong in this public architecture guide.

## Where to see the rest

The interactive architecture sources are
[`kowhai-platform-architecture.html`](diagrams/kowhai-platform-architecture.html),
[`kowhai-linkml-compilation-flow.html`](diagrams/kowhai-linkml-compilation-flow.html),
and
[`kowhai-notebooks-to-wheel-dab.html`](diagrams/kowhai-notebooks-to-wheel-dab.html).
The deployment process has three more:
[`kowhai-release-sequence.html`](diagrams/kowhai-release-sequence.html),
[`kowhai-deploy-script.html`](diagrams/kowhai-deploy-script.html) and
[`kowhai-orchestrator-job.html`](diagrams/kowhai-orchestrator-job.html),
explained in the [deployment guide](DEPLOYMENT_GUIDE.md). PNG previews are in `docs/diagrams/images/`; the six learning infographics
are in `docs/infographics/`. The text and deployable definitions remain the
reference for how the project works.

## Design choices to notice

- **Keep the arrival; decide at the gate.** The original record makes a
  quality incident traceable and possible to review again.
- **Physical validity is not food safety.** Quarantine an unplugged probe;
  alert on a believable but warm reading.
- **Write the meaning once.** LinkML helps keep contracts, pipeline checks,
  catalog governance, and Python validation aligned.
- **Explore, then package.** Notebooks help learners inspect the work; tested
  Python code and a Databricks bundle make it repeatable.

This is a reference design, not a claim that every workspace-specific object
is provisioned for every reader. Catalogs, cloud storage, identities,
permissions, and app access must be configured for each workspace.
