<p align="center">
  <img src="docs/infographics/kowhai_hero_banner.png" alt="The Flat White Lakehouse — Kōwhai Coffee Co." width="100%">
</p>

<h1 align="center">The Flat White Lakehouse</h1>
<p align="center"><strong>Learning LinkML &amp; Data Contracts on 100% Pure Databricks (Kōwhai Coffee Co.)</strong></p>

<p align="center">
  <a href="./.github/workflows/ci.yml"><img src="https://img.shields.io/badge/GitHub_Actions-CI-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="GitHub Actions CI"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/uv-managed-DE5FE9?style=flat-square" alt="uv">
  <img src="https://img.shields.io/badge/LinkML-schema-168B75?style=flat-square" alt="LinkML">
  <img src="https://img.shields.io/badge/ODCS-v3.1.0-52606D?style=flat-square" alt="ODCS v3.1.0">
  <img src="https://img.shields.io/badge/Pure_Databricks-LDP_%2B_DABs_%2B_Genie_%2B_Apps-EF3E2F?style=flat-square&logo=databricks&logoColor=white" alt="Pure Databricks: LDP, DABs, Genie, Apps">
  <img src="https://img.shields.io/badge/Zero-DuckDB-2F855A?style=flat-square" alt="Zero DuckDB">
  <img src="https://img.shields.io/badge/License-MIT-7C3AED?style=flat-square" alt="MIT License">
</p>

> **What this lab proves:** One readable LinkML model can give a data team a shared definition to
> compile into ODCS contracts, Silver expectations, Unity Catalog governance,
> and typed Python models. Databricks Notebooks make the mechanics
> explorable; a tested Python wheel and DAB job make repeatable execution
> practical.
>
> **Evidence boundary:** **[PENDING LIVE VERIFICATION]** No live workspace result, row count,
> contract pass rate, or deployment claim is asserted here. Populate this
> callout only after the Wave 3 live checks have completed.
>
> **Fictional scenario & live weather note:** Kōwhai Coffee Co. and its cafe, order, fridge, and loyalty records are
> fictional teaching data. Weather is requested live from Open-Meteo for
> configured New Zealand store locations; it is not synthetic cafe data.

<p align="center">
  <img src="docs/infographics/pure_databricks_one_pager.png" alt="The Flat White Lakehouse executive one-pager" width="92%">
</p>

## Table of Contents

- [Why a Coffee Shop? (And What Finally Made LinkML Click)](#why-a-coffee-shop-and-what-finally-made-linkml-click)
- [Dynamic System Walkthrough Video](#dynamic-system-walkthrough-video)
- [Interactive Archify v3.0 Architecture Diagrams](#interactive-archify-v30-architecture-diagrams)
- [From Exploratory Databricks Notebooks to Production Python Wheels](#from-exploratory-databricks-notebooks-to-production-python-wheels)
- [Strict Layer Ownership Matrix](#strict-layer-ownership-matrix)
- [Build It Yourself (2-Min Local / 10-Min Databricks Free Edition)](#build-it-yourself-2-min-local--10-min-databricks-free-edition)
- [Documentation & Repository Map](#documentation--repository-map)
- [Build Log](#build-log)
- [License](#license)

## Why a Coffee Shop? (And What Finally Made LinkML Click)

Shipping standards are fascinating, but you shouldn't need to know about
containers to understand a data contract. A coffee shop has orders, fridges,
regulars, and weather: familiar things with real data questions.

The part that finally clicked for me was the difference between **impossible
data** and **important data**. The LinkML model gives the milk-fridge probe a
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

The preview and walkthrough are planned Wave 4 assets. Their links are shown
here so the README has a stable home for them; the files are not in this
checkout yet.

[Preview GIF](docs/media/flatwhite_lakehouse_preview.gif) ·
[Walkthrough MP4](docs/media/flatwhite_lakehouse_walkthrough.mp4)

## Interactive Archify v3.0 Architecture Diagrams

Interactive diagrams and their PNG previews are planned companion assets.
They are not present in this checkout yet.

| Diagram | Preview | Interactive source |
|---|---|---|
| Platform architecture | ![Kōwhai platform architecture](docs/diagrams/images/kowhai-platform-architecture.png) | [Open interactive HTML](docs/diagrams/kowhai-platform-architecture.html) |
| LinkML compilation flow | ![Kōwhai LinkML compilation flow](docs/diagrams/images/kowhai-linkml-compilation-flow.png) | [Open interactive HTML](docs/diagrams/kowhai-linkml-compilation-flow.html) |
| Notebook-to-wheel deployment | ![Kōwhai notebooks to wheel and DAB](docs/diagrams/images/kowhai-notebooks-to-wheel-dab.png) | [Open interactive HTML](docs/diagrams/kowhai-notebooks-to-wheel-dab.html) |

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
| Source landing | Preserve incoming Open-Meteo responses and the three synthetic cafe feeds for ingestion. | Unity Catalog Volume under `bronze_coffee.raw_landing`. |
| Bronze | Keep the received records available with ingestion context; don't apply business interpretation here. | Auto Loader and Bronze Delta tables in `bronze_coffee`. |
| Business meaning | Define shared types, constraints, annotations, and Gold model fields once. | LinkML YAML in `models/linkml/`; compiler package in `src/kowhai_lakehouse/`. |
| Silver | Apply generated expectations, preserve rejected records for investigation, reconcile member changes, and mask loyalty PII for Silver readers. | Lakeflow Declarative Pipeline, Delta tables in `silver_coffee`, quarantine outputs, AUTO CDC, and Unity Catalog column mask. |
| Gold | Shape trusted records into cafe operations and weather/sales summaries; keep valid cold-chain alerts visible. | Spark transformations and Gold materialized views in `gold_coffee`. |
| Semantic layer | Give Genie and SQL users consistent measures and dimensions. | Unity Catalog Metric Views. |
| Contract audit | Run ODCS v3.1.0 checks against governed tables and record the results. | Databricks job task using the Python wheel and Spark; ledger in `governance_coffee.contract_audit_results`. |
| Operator experience | Explain cafe performance and support alert triage. | Databricks Genie Space and Barista Cockpit app resources. |

**Boundary rule:** Bronze records what arrived; Silver applies the model's
physical and governance rules; Gold presents operational meaning. The
architecture, tests, and generated artifacts are designed for 100% Pure
Databricks execution.

## Build It Yourself (2-Min Local / 10-Min Databricks Free Edition)

These are the target quick-start commands. **At the time this README was
written, `setup.sh` and `run.sh` were not yet present in the checkout**, so
the first three commands below are placeholders for the launch wrappers, not
verified commands. The deployment script is present; workspace permissions,
network access, quotas, and first-time resource creation can change the
elapsed time.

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
It can auto-detect a SQL Warehouse; pass `--profile`, `--warehouse-id`, or
`--catalog` if your workspace needs explicit values. See the
[deployment guide](docs/DEPLOYMENT_GUIDE.md) for setup notes and SQL
verification prompts. A successful command is not a substitute for checking
the live tables, masks, Metric Views, and audit ledger.

## Documentation & Repository Map

| Path | What's there |
|---|---|
| [`docs/LEARNING_LINKML.md`](docs/LEARNING_LINKML.md) | Friendly explanation of LinkML, compilation, physical validity, and the Silver boundary. |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Pure-Databricks architecture from source feeds through Genie and the operator app. |
| [`docs/DEPLOYMENT_GUIDE.md`](docs/DEPLOYMENT_GUIDE.md) | Local and workspace deployment notes plus live verification queries. |
| [`docs/LINKEDIN_LAUNCH_KIT.md`](docs/LINKEDIN_LAUNCH_KIT.md) | Six-panel infographic storyboard and follow-up post prompts. |
| [`LINKEDIN_POST.md`](LINKEDIN_POST.md) | Human-first project story with a live-verification placeholder. |
| [`models/linkml/`](models/linkml/) | Shared, POS/IoT, loyalty/weather, and enterprise LinkML schemas. |
| [`contracts/odcs/`](contracts/odcs/) | Compiled ODCS v3.1.0 Silver and Gold data contracts. |
| [`generated/`](generated/) | Compiled expectations, governance SQL, JSON Schema, and Pydantic models. |
| [`notebooks/`](notebooks/) | Four Databricks notebooks for learning, ingestion, governance, and audit. |
| [`src/`](src/) | Python compiler, ingestion and contract tools, plus medallion pipeline code. |
| [`resources/`](resources/) | DAB definitions for the pipeline, job, Genie Space, and app. |
| [`databricks.yml`](databricks.yml) | Bundle name, wheel build, catalog and warehouse variables, and deployment targets. |
| [`scripts/deploy_databricks.sh`](scripts/deploy_databricks.sh) | One-command workspace deploy and optional app deployment. |
| [`.github/workflows/ci.yml`](.github/workflows/ci.yml) | CI for lint, compilation, generated-artifact drift, wheel build, and tests. |
| [`docs/infographics/`](docs/infographics/) | Six current visual learning assets and their source pages. |
| `docs/diagrams/` and `docs/media/` | Planned interactive diagrams and walkthrough video assets; not present yet. |

## Build Log

| Date | Milestone |
|---|---|
| 2026-12-07 | Began assembling the LinkML learning guide, architecture and deployment references, visual explainers, notebooks, ODCS contracts, and Databricks bundle. Live workspace verification remains pending. |

## License

The project metadata declares the MIT License. See the `license` field in
[`pyproject.toml`](pyproject.toml).
