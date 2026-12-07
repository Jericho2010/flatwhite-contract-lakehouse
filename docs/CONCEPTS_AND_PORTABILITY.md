# Concepts and portability: the quick cheat sheet

Start with the cafe problem: keep the original fridge reading, set aside an
impossible value such as **-99.9°C**, and still alert someone about a
believable **+9.4°C** reading. A **data contract** is the testable promise
that helps make that distinction. LinkML is the readable rulebook that
describes the promise; the other pieces each help apply or use it.

The Flat White Lakehouse has several parts because each answers a different
question. They work together, but they are not interchangeable.

## What each piece does

| Piece | The question it answers | In this lakehouse |
|---|---|---|
| **LinkML** | What do our fields mean, and what values make sense? | Versioned YAML describes cafe events, physical limits, PII annotations, and business terms. It is the build-time source of meaning, not a service running in Spark. |
| **ODCS v3.1.0** | What is this data product promising to its users? | A standard-shaped contract describes a table's schema, ownership, and quality checks so producers and consumers can review the same expectations. The project compiler builds these files from LinkML. |
| **Lakeflow Declarative Pipelines** | How do incoming records become governed tables? | Databricks processes Bronze into Silver and Gold. Generated Silver expectations separate acceptable records from quarantine; CDC flows reconcile changing member data. |
| **Unity Catalog Metric Views** | What do shared business measures mean? | Governed measures and dimensions give SQL users and downstream tools consistent definitions for cafe and fridge KPIs. They describe analytics, not row-level validity. |
| **Genie** | Can someone ask a governed data question in ordinary language? | A Genie Space uses the catalog's governed tables and semantic definitions to answer questions such as how sales and weather vary by city. |
| **Databricks Apps** | How can an operator see and act on the data? | The Barista Cockpit presents cafe status, weather, contract explanations, quarantine, and triage without asking an operator to write SQL. |
| **DABs: notebooks to wheel** | How does exploration become a repeatable deployment? | Notebooks make the steps interactive. Reusable Python logic is tested and packaged as a wheel; a Databricks Asset Bundle declares and deploys the job that runs the notebook and wheel tasks. |

### A simple mental model

**LinkML defines meaning.** The compiler turns that meaning into reviewable
artifacts, including ODCS contracts and pipeline expectations. **Lakeflow
executes the data work.** **Unity Catalog governs access and shared
definitions.** **Genie and Apps make governed data useful to people.** **DABs
package the workflow so it can be deployed again.**

An ODCS contract does not run the pipeline. A Metric View does not quarantine
bad sensor readings. Genie does not replace a tested business definition. Each
piece has a clear job.

## Carry the pattern to another domain

The reusable part is the pattern: preserve what arrived, define business
meaning, validate at the governed boundary, keep rejected evidence, and alert
on valid-but-important events. Changing `models/linkml/*.yaml` is the natural
starting point because it changes the fields and rules the compiler
generates. It does **not** magically turn cafe feeds into hospital, bank, or
grid feeds. A real transplant also maps the new source data and adapts
domain-specific transformations, Gold measures, access policies, and user
experiences.

| Domain | Example of a contract failure to quarantine | Example of valid data that should remain visible |
|---|---|---|
| **Healthcare** | A broken SpO2 probe emits a value outside the instrument's agreed physical range. | A plausible ward vital crosses a clinician-defined escalation policy and becomes a clinical alert, not a malformed-data rejection. |
| **Banking** | A negative fee is rejected when the source contract says fees cannot be negative; preserve the event for investigation rather than silently deleting it. | A structurally valid but suspicious transaction remains available to trigger a fraud alert. |
| **Energy grid** | A meter reports `-999 V`, outside its declared measurement range, so it is quarantined as a likely sensor fault. | A plausible peak-load or outage signal remains in the governed data and raises an operations alert. |
| **E-commerce** | An impossible negative item count or malformed currency value fails the order contract and is quarantined. | A valid low-stock or late-delivery event remains visible as an operational alert. |

These are teaching examples, not clinical, financial, or engineering
threshold recommendations. Domain experts must define the ranges, policies,
and response actions before deployment.
