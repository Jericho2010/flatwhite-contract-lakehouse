<p align="center">
  <img src="docs/infographics/kowhai_hero_banner.png" alt="The Flat White Lakehouse — Kōwhai Coffee Co." width="100%">
</p>

<h1 align="center">The Flat White Lakehouse</h1>
<p align="center"><strong>A plain-English guide to data promises, LinkML, and Databricks</strong></p>

## New Here? 60-Second Plain-English Guide

Imagine a cafe's morning fridge report: one probe says **-99.9°C**, likely a
broken sensor; another says **+9.4°C**, a believable reading that may mean
the milk got too warm. A good system should set aside the broken probe
without hiding the real warning.

- **A data contract** is a clear, testable promise about what information
  should look like and which values make sense.
- **LinkML** is a readable rulebook kept with the project. Write the meaning
  once, then compile it into quality checks, table descriptions, privacy
  protections, and Python models.
- **Bronze → Silver → Gold** is a three-station kitchen: Bronze keeps what
  arrived; Silver checks it against the rulebook and sets impossible records
  aside with a reason; Gold serves trusted totals and real alerts.
- **Databricks** is the cloud workbench running the data pipeline, shared
  measures, plain-English AI questions, and the live Barista Cockpit app.

This example follows four fictional cafes, their orders and fridge readings,
and live weather. The **-99.9°C** probe is quarantined; **+9.4°C** passes the
physical check and raises a Gold alert.

<p align="center">
  <a href="./.github/workflows/ci.yml"><img src="https://img.shields.io/badge/GitHub_Actions-CI-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="GitHub Actions CI"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/uv-managed-DE5FE9?style=flat-square" alt="uv">
  <img src="https://img.shields.io/badge/LinkML-schema-168B75?style=flat-square" alt="LinkML">
  <img src="https://img.shields.io/badge/ODCS-v3.1.0-52606D?style=flat-square" alt="ODCS v3.1.0">
  <img src="https://img.shields.io/badge/Native-Databricks-EF3E2F?style=flat-square&logo=databricks&logoColor=white" alt="Native Databricks">
  <img src="https://img.shields.io/badge/Plain_English-First-4F46E5?style=flat-square" alt="Plain-English first">
  <img src="https://img.shields.io/badge/License-MIT-7C3AED?style=flat-square" alt="MIT License">
</p>

> **What this project explores:** One readable LinkML model gives the project
> a shared definition to compile into data promises, Silver quality checks,
> catalog descriptions and privacy rules, and typed Python models. Databricks
> Notebooks make the mechanics explorable; a tested Python wheel and bundle
> job make repeatable execution practical.
>
> **Live proof from one run:** All 4/4 automated tasks completed, including
> the notebook-to-wheel audit; 384 live Open-Meteo rows arrived; all three
> unusual orders and the -99.9°C fridge reading were quarantined; Auckland's
> valid +9.4°C reading appeared as a Gold alert; and the Silver privacy mask
> returned `ar***@kiwi-coffee.example`. All 109 data-contract checks passed
> with no failures. See the [public-safe verification receipt](docs/LIVE_VERIFICATION_RECEIPT.json).
> These results describe one run, not a service-level guarantee.
>
> **Fictional scenario & live weather note:** Kōwhai Coffee Co. and its cafe, order, fridge, and loyalty records are
> fictional teaching data. Weather is requested live from Open-Meteo for
> configured New Zealand store locations; if the request is unavailable, the
> ingestion code records use of its deterministic fallback series.

<p align="center">
  <img src="docs/infographics/pure_databricks_one_pager.png" alt="The Flat White Lakehouse executive one-pager" width="92%">
</p>

## Table of Contents

- [New Here? 60-Second Plain-English Guide](#new-here-60-second-plain-english-guide)
- [Why a Coffee Shop?](#why-a-coffee-shop)
- [Concepts & Portability Cheat Sheet](docs/CONCEPTS_AND_PORTABILITY.md)
- [Architecture Walkthrough](docs/ARCHITECTURE.md)
- [Dynamic System Walkthrough Video](#dynamic-system-walkthrough-video)
- [Live Databricks Verification](#live-databricks-verification)
- [Interactive Archify v3.0 Architecture Diagrams](#interactive-archify-v30-architecture-diagrams)
- [From Exploratory Databricks Notebooks to Production Python Wheels](#from-exploratory-databricks-notebooks-to-production-python-wheels)
- [Strict Layer Ownership Matrix](#strict-layer-ownership-matrix)
- [Build It Yourself (2-Min Local / 10-Min Databricks Free Edition)](#build-it-yourself-2-min-local--10-min-databricks-free-edition)
- [Documentation & Repository Map](#documentation--repository-map)
- [Build Log](#build-log)
- [License](#license)

## Why a Coffee Shop?

A coffee shop has orders, fridges, regulars, and weather: familiar things
that make data questions easy to picture.

The useful distinction is between **impossible data** and **important
data**. The LinkML model gives the milk-fridge probe a
physical range of **-15°C to +40°C**. A probe reading of **-99.9°C** is
outside that range, so it remains recorded in Bronze and is sent to Silver
Quarantine. It cannot distort an ordinary temperature average.

An Auckland reading of **+9.4°C** is physically possible, so it passes the
Silver contract. But it is too warm: Gold surfaces it as a cold-chain alert.
The first value is a broken-probe clue; the second may be a real food-safety
problem. A contract should help preserve that distinction, not erase it.

LinkML is the **build-time source of business meaning**, not an engine running
inside Spark. The checked-in model under `models/linkml/` describes shared
types, point-of-sale and fridge telemetry, loyalty and weather, and the
curated Gold mart. The `kowhai-compile` command generates the ODCS contracts,
pipeline expectations, Unity Catalog governance SQL, and Pydantic models.

<p align="center">
  <img src="docs/infographics/linkml_mechanics_explained.png" alt="How the LinkML model compiles into governed artifacts" width="92%">
</p>

<p align="center">
  <img src="docs/infographics/sensor_glitch_vs_warm_milk.png" alt="The -99.9°C probe is quarantined; a valid +9.4°C reading becomes a Gold alert" width="92%">
</p>

<p align="center">
  <img src="docs/infographics/glass_box_yaml_trace.png" alt="A trace from the source YAML through generated and deployed artifacts" width="92%">
</p>

Start with the [plain-English LinkML guide](docs/LEARNING_LINKML.md), then
follow the [architecture walkthrough](docs/ARCHITECTURE.md).

## Dynamic System Walkthrough Video

<p align="center">
  <a href="docs/media/flatwhite_lakehouse_walkthrough.mp4">
    <img src="docs/media/flatwhite_lakehouse_preview.gif" alt="The Flat White Lakehouse — 65s Dynamic Walkthrough Preview" width="100%" />
  </a>
</p>

[Watch the 65-second 1080p H.264 walkthrough](docs/media/flatwhite_lakehouse_walkthrough.mp4).
It pairs animated LinkML and quarantine explainers with moving Databricks
Job and Lakeflow Pipeline DAGs, Genie, and the Barista Cockpit Native App.

## Live Databricks Verification

The `kowhai-barista-cockpit` Databricks Native App is verified **RUNNING / ACTIVE**
with its green **LIVE · DATABRICKS** badge. Its **Café Pulse** tab shows live
shared cafe measures (`$818.00` net revenue and `105` paid orders) and live
Open-Meteo temperatures for Auckland (`+22.4°C`), Wellington (`+17.9°C`),
Christchurch (`+23.1°C`), and Queenstown (`+15.8°C`). The other tabs are
**Bad Data vs Real Alerts**, **Promise Checks**, and **Ask the Data**. These
are live snapshot values, not a service-level guarantee.

## Interactive Archify v3.0 Architecture Diagrams

Six interactive HTML sources with PNG previews. Open an HTML source for
its interactive Archify view; each node links to the source lines it
describes. The last three show the deployment process.

| Diagram | Preview | Interactive source |
|---|---|---|
| Platform architecture | ![Kōwhai platform architecture](docs/diagrams/images/kowhai-platform-architecture.png) | [Open interactive HTML](docs/diagrams/kowhai-platform-architecture.html) |
| LinkML compilation flow | ![Kōwhai LinkML compilation flow](docs/diagrams/images/kowhai-linkml-compilation-flow.png) | [Open interactive HTML](docs/diagrams/kowhai-linkml-compilation-flow.html) |
| Notebook-to-wheel deployment | ![Kōwhai notebooks to wheel and DAB](docs/diagrams/images/kowhai-notebooks-to-wheel-dab.png) | [Open interactive HTML](docs/diagrams/kowhai-notebooks-to-wheel-dab.html) |
| Release sequence: gates to running app | ![Kōwhai release sequence](docs/diagrams/images/kowhai-release-sequence.png) | [Open interactive HTML](docs/diagrams/kowhai-release-sequence.html) |
| Deploy script decisions and first-run bootstrap | ![deploy_databricks.sh decision flow](docs/diagrams/images/kowhai-deploy-script.png) | [Open interactive HTML](docs/diagrams/kowhai-deploy-script.html) |
| Orchestrator job: four tasks and their outputs | ![kowhai_e2e_orchestrator tasks](docs/diagrams/images/kowhai-orchestrator-job.png) | [Open interactive HTML](docs/diagrams/kowhai-orchestrator-job.html) |

## From Exploratory Databricks Notebooks to Production Python Wheels

The notebooks are an invitation to explore the system step by step. Once the
logic is clear, the package in `src/kowhai_lakehouse/` builds as a wheel and
the DAB bundle installs it for repeatable jobs. The four-task
`kowhai_e2e_orchestrator` joins notebook exploration, the Lakeflow pipeline,
and a packaged ODCS audit.

<p align="center">
  <img src="docs/infographics/notebooks_to_wheels_dab.png" alt="From Databricks Notebook exploration to a tested Python wheel deployed with DABs" width="92%">
</p>

| Notebook | What you learn or run | Place in the DAB workflow |
|---|---|---|
| [`01_learn_linkml_mechanics.py`](notebooks/01_learn_linkml_mechanics.py) | Explore the LinkML model and see how business fields become governed artifacts. | Interactive learning notebook; not a task in the four-task orchestrator. |
| [`02_bootstrap_and_ingest.py`](notebooks/02_bootstrap_and_ingest.py) | Create catalog schemas and landing Volume, then land the feeds. | Task 1: `bootstrap_and_ingest`. |
| [`03_apply_uc_governance_and_metrics.py`](notebooks/03_apply_uc_governance_and_metrics.py) | Apply generated catalog comments, the Silver email mask, and Metric Views. | Task 3: `apply_uc_governance_and_metrics`. |
| [`04_interactive_contract_audit.py`](notebooks/04_interactive_contract_audit.py) | Explore contract checks interactively using Spark. | Learning counterpart to Task 4, `verify_odcs_contracts_wheel`, which runs the packaged audit. |

The complete job is defined in
[`resources/jobs.yml`](resources/jobs.yml): Task 2 runs the
[`kowhai_coffee_medallion` Lakeflow pipeline](resources/pipelines.yml) between
ingestion and governance. The production audit task uses the wheel entry
point `kowhai-verify-contracts`.

## Strict Layer Ownership Matrix

Every layer has a clear job. Raw arrival, governed records, business
summaries, and operator-facing tools are not interchangeable.

| Layer or concern | Owns this responsibility | Databricks implementation |
|---|---|---|
| Source landing | Preserve incoming Open-Meteo responses and the three synthetic cafe feeds (POS, fridge telemetry, loyalty CDC). | Unity Catalog Volume at `<catalog>.bronze_coffee.raw_landing`. |
| Bronze | Keep the received records available with ingestion context; don't apply business interpretation here. | Auto Loader tables `<catalog>.bronze_coffee.bronze_weather_hourly`, `<catalog>.bronze_coffee.bronze_pos_orders`, `<catalog>.bronze_coffee.bronze_fridge_telemetry`, and `<catalog>.bronze_coffee.bronze_loyalty_cdc`. |
| Business meaning | Define shared types, constraints, annotations, and Gold model fields once. | LinkML YAML in `models/linkml/`; compiler package in `src/kowhai_lakehouse/`. |
| Silver | Apply generated expectations, preserve rejected records for investigation, reconcile member changes, and mask loyalty PII for Silver readers. | `<catalog>.silver_coffee.silver_orders`, `<catalog>.silver_coffee.silver_fridge_telemetry`, `<catalog>.silver_coffee.silver_loyalty_members`, `<catalog>.silver_coffee.silver_loyalty_members_history`, `<catalog>.silver_coffee.silver_weather_hourly`, `<catalog>.silver_coffee.quarantine_orders`, `<catalog>.silver_coffee.quarantine_fridge_telemetry`, and `<catalog>.silver_coffee.quarantine_weather_hourly`; Lakeflow Declarative Pipeline and AUTO CDC. |
| Gold | Shape trusted records into cafe operations and weather/sales summaries; keep valid cold-chain alerts visible. | `<catalog>.gold_coffee.gold_daily_store_weather_sales` and `<catalog>.gold_coffee.gold_fridge_cold_chain_alerts`, built as Spark materialized views. |
| Semantic layer | Give Genie and SQL users consistent measures and dimensions. | Unity Catalog Metric Views `<catalog>.gold_coffee.mv_daily_cafe_kpis` and `<catalog>.gold_coffee.mv_fridge_health_kpis`. |
| Contract audit | Run ODCS v3.1.0 checks against governed tables and record the results. | Databricks job task using the Python wheel and Spark; ledger in `<catalog>.governance_coffee.contract_audit_results`. |
| Operator experience | Explain cafe performance and support alert triage. | Databricks Genie Space and Barista Cockpit app resources; triage records go to `<catalog>.governance_coffee.operator_triage_log`. |

**Boundary rule:** Bronze records what arrived; Silver applies the model's
physical and governance rules; Gold presents operational meaning. The
architecture, tests, and generated artifacts are designed for 100% Pure
Databricks execution.

## Build It Yourself (2-Min Local / 10-Min Databricks Free Edition)

The local wrappers are included: `setup.sh` syncs dependencies and builds the
wheel; `run.sh --serve-app` launches the FastAPI demo. The deployment script
is also included. Workspace permissions, network access, quotas, and
first-time resource creation can change the elapsed time.

### Local learning path

```bash
./setup.sh
./run.sh
./run.sh --serve-app
```

### Deploy to your Databricks workspace

Authenticate the Databricks CLI to your workspace, then run:

```bash
./scripts/deploy_databricks.sh --deploy-app
```

The deployment helper validates and deploys the DAB bundle, runs the
four-task `kowhai_e2e_orchestrator`, then deploys the Barista Cockpit app.
If a table the Genie Space uses doesn't exist yet (on a new workspace, or
after adding a Genie table), it first runs the job from a temporary staged
copy to create it, then re-deploys the full bundle.
It can auto-detect a SQL Warehouse; pass `--profile`, `--warehouse-id`, or
`--catalog` if your workspace needs explicit values. See the
[deployment guide](docs/DEPLOYMENT_GUIDE.md) for setup notes and SQL
verification prompts. A successful command is not a substitute for checking
the live tables, masks, Metric Views, and audit ledger.

## Documentation & Repository Map

| Path | What's there |
|---|---|
| [`docs/LEARNING_LINKML.md`](docs/LEARNING_LINKML.md) | Friendly explanation of LinkML, compilation, physical validity, and the Silver boundary. |
| [`docs/CONCEPTS_AND_PORTABILITY.md`](docs/CONCEPTS_AND_PORTABILITY.md) | Plain-English roles for each Databricks component and examples of carrying the contract pattern to other domains. |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Pure-Databricks architecture from source feeds through Genie and the operator app. |
| [`docs/DEPLOYMENT_GUIDE.md`](docs/DEPLOYMENT_GUIDE.md) | Local and workspace deployment notes plus live verification queries. |
| [`docs/LINKEDIN_LAUNCH_KIT.md`](docs/LINKEDIN_LAUNCH_KIT.md) | Six-panel infographic storyboard and follow-up post prompts. |
| [`docs/VIDEO_STORYBOARD.md`](docs/VIDEO_STORYBOARD.md) | Capture-ready 65-second animation and live-workspace walkthrough plan. |
| [`LINKEDIN_POST.md`](LINKEDIN_POST.md) | Human-first project story with one-run live evidence. |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Local development workflow and contribution guardrails. |
| [`SECURITY.md`](SECURITY.md) | Vulnerability reporting, synthetic/live data boundaries, and governance notes. |
| [`models/linkml/`](models/linkml/) | Shared, POS/IoT, loyalty/weather, and enterprise LinkML schemas. |
| [`models/metric_views/`](models/metric_views/) | Unity Catalog Metric View definitions compiled into the governance SQL. |
| [`contracts/odcs/`](contracts/odcs/) | Six compiled ODCS v3.1.0 data contracts: four Silver tables and two Gold tables, each with a freshness promise. |
| [`generated/`](generated/) | Compiled expectations, governance SQL, JSON Schema, and Pydantic models. |
| [`notebooks/`](notebooks/) | Four Databricks notebooks for learning, ingestion, governance, and audit. |
| [`src/`](src/) | Python compiler, ingestion and contract tools, plus medallion pipeline code. |
| [`tests/`](tests/) | Compiler, contracts, ingestion, pipeline, bundle, hygiene, and app tests. |
| [`apps/barista-cockpit/`](apps/barista-cockpit/) | Databricks Native App and local FastAPI demo for the cafe operator experience. |
| [`resources/`](resources/) | DAB definitions for the pipeline, job, Genie Space, and app. |
| [`databricks.yml`](databricks.yml) | Bundle name, wheel build, catalog and warehouse variables, and deployment targets. |
| [`scripts/deploy_databricks.sh`](scripts/deploy_databricks.sh) | One-command workspace deploy and optional app deployment. |
| [`.github/workflows/ci.yml`](.github/workflows/ci.yml) | CI for lint, compilation, generated-artifact drift, the contract semver gate, wheel build, and tests. |
| [`docs/infographics/`](docs/infographics/) | Six visual learning assets, each with a source HTML page. |
| `docs/diagrams/` | Six interactive HTML sources, their Archify candidate JSON, and PNG previews. |
| [`docs/media/`](docs/media/) | Animated preview GIF and finished 65-second H.264 walkthrough. |

## Build Log

| Date | Milestone |
|---|---|
| 2026-12-07 | Began assembling the LinkML learning guide, architecture and deployment references, visual explainers, notebooks, ODCS contracts, and Databricks bundle. |
| 2026-12-07 | Delivered Waves 1–4: learning docs and diagrams, compiled contracts and tests, live-verified Databricks pipeline and Native App, and the 65-second walkthrough with animated preview. |
| 2026-12-18 | Made the LinkML model drive every artifact: six contracts with freshness checks, warn vs drop rules, cross-field and referential rules, a contract semver gate, and a safer deploy script. Live-verified (6/6 contracts, 179 checks) and added three deployment diagrams. |

## License

The project is licensed under MIT; see [`LICENSE`](LICENSE) and the `license`
field in [`pyproject.toml`](pyproject.toml).
