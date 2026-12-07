---
format: 1920x1080
duration: 65s
message: "A cafe fridge story makes data promises and LinkML easy to picture."
arc: "Everyday question → One rulebook → Two readings → Live proof → Useful app → Invitation"
audience: "Curious readers who may be new to data contracts and Databricks"
---

# The Flat White Lakehouse — 65-second walkthrough

**Purpose:** A cold-reader story for t10's animation and t7's live workspace
capture. Acts 1–3 are animation; Acts 4–5 use real, moving browser
recordings. No still screenshots, invented answers, or painted success
states.

## Visual direction

- Use **Midnight Navy-Slate** with **Daylight Porcelain** panels, **Cobalt
  Indigo** for the shared rulebook, and **Emerald Teal** for accepted data.
- Use **Plus Jakarta Sans** for large headlines and **Inter** for supporting
  text. Keep code in a clear monospace face.
- Use rose for impossible readings sent to quarantine and amber only for a
  believable operational alert.
- Keep each headline short enough to read in two seconds. Narration carries
  the explanation.
- Match-cut the animated rulebook into the real workspace, then into the
  running Barista Cockpit app.
- Capture at 1920×1080 with readable browser zoom and visible pointer
  movement. Hide personal account details and never reveal an unmasked email.
- Show live weather only when the capture confirms it came from Open-Meteo.
  If the live request is unavailable, do not label fallback values as live.

## Act 1 — The morning fridge question (0–9s)

**Voiceover:** “Is this milk safe to serve? Or is the sensor just broken?
Four cafes. Real weather. One answer.”

| Time | Picture and motion | Exact on-screen copy |
|---|---|---|
| 0–3s | A cafe manager's morning fridge report slides onto a counter. Two readings appear, one at a time: `-99.9°C`, then `+9.4°C`. | **Is this milk safe?** |
| 3–6s | The first reading jitters like a faulty thermometer. The second stays steady; an amber edge suggests a real concern, not a sensor error. | **Or is the sensor broken?** |
| 6–9s | Pull back to four cafe cards across an Aotearoa map. Live weather values appear with an Open-Meteo source label. | **4 cafes. Real weather. One answer.** |

**Animation notes:** Use the real store labels `KC-AKL-01`, `KC-WLG-01`,
`KC-CHC-01`, and `KC-ZQN-01` as small details. Do not invent weather values;
omit the live-value treatment if the source cannot be confirmed.

## Act 2 — One readable rulebook (9–21s)

**Voiceover:** “A data contract is a clear promise about what information
should look like. LinkML lets us write that rulebook once and turn it into
the checks and guidance the system needs.”

| Time | Picture and motion | Exact on-screen copy |
|---|---|---|
| 9–12s | Ten legible lines from `models/linkml/kowhai_enterprise.yaml` appear on a Daylight Porcelain editor card. | **One readable rulebook.** |
| 12–15s | Cobalt Indigo traces the fridge-reading rule from the enterprise model to its imported field definition. The `-15..+40°C` physical range is highlighted. | **Write the meaning once.** |
| 15–21s | The rulebook fans out into four real, labeled outputs. Each card resolves to its checked-in file. | **Checks. Privacy. Descriptions. Python.** |

**Show these four outputs:**

1. **Data promises** — ODCS v3.1.0 contracts in `contracts/odcs/`
2. **Silver checks** — `generated/ldp_expectations.json`
3. **Table descriptions + email privacy** — `generated/uc_governance.sql`
4. **Typed Python models** — `generated/pydantic_models.py`

**Animation notes:** The umbrella model imports shared and domain schemas;
show the actual import lines from the enterprise file, then trace the
`milk_temp_c` bound to its definition in the imported fridge schema. The
rulebook is compiled before data processing; do not animate it as a service
watching individual rows.

## Act 3 — Two readings, two outcomes (21–33s)

**Voiceover:** “The receiving dock keeps what arrived. The impossible
minus-99.9 reading is set aside with its reason. Plus 9.4 is believable, so
it passes the physical check and raises a real alert.”

| Time | Picture and motion | Exact on-screen copy |
|---|---|---|
| 21–24s | Cafe orders and fridge readings land intact on the receiving-dock station. The original report remains visible behind the next station. | **Keep what arrived.** |
| 24–28s | A rulebook gate checks `FRG-BAD-001: -99.9°C` and `ORD-BAD-001: -$45.00`. Both move to a rose quarantine shelf with a short reason. | **Impossible? Set it aside.** |
| 28–30s | The original event cards remain linked to the quarantine entries. | **Keep the evidence.** |
| 30–33s | `FRG-ALERT-001: +9.4°C` passes the physical range check and reaches a Gold alert card with an amber pulse. | **Believable. Still a warning.** |

**Animation notes:** Make the three stations clear: Bronze is the receiving
dock, Silver is the rulebook gate, and Gold is the counter with trusted
numbers and alerts. The `-99.9°C` probe is outside the `-15..+40°C` physical
range; `+9.4°C` is inside it but exceeds the `>5.0°C` alert threshold. Do not
send the warm reading to quarantine.

## Act 4 — See it running (33–48s)

**Voiceover:** “The same rules guide a real workflow: it runs, checks the
records, and lets people ask questions in plain English.”

| Time | Real moving capture and click choreography | Exact on-screen copy |
|---|---|---|
| 33–38s | Open **Jobs & Pipelines → `kowhai_e2e_orchestrator` → latest run**. Move across the real four-task flow: `bootstrap_and_ingest` notebook → `run_coffee_medallion_pipeline` → `apply_uc_governance_and_metrics` notebook → `verify_odcs_contracts_wheel`. Pause on the actual wheel task result. | **Explore. Run. Check.** |
| 38–43s | Open **Lakeflow Declarative Pipelines → `kowhai_coffee_medallion`**. Fit the live graph in view, click `silver_coffee.silver_fridge_telemetry`, then `silver_coffee.quarantine_fridge_telemetry`; show the real rule and flow details. | **See why a record moved.** |
| 43–48s | Open the Silver loyalty table and reveal the `customer_email` mask binding without showing a clear-text address. Open the real Genie Space and submit: “Compare cafe sales and fridge alerts by city.” Hold on the actual answer. | **Private by policy. Questions in plain English.** |

**Capture notes for t7:** Record continuous browser movement and wait for each
real page and response. Use the actual run status and Genie answer. If a
workspace item is unavailable, leave it out and report the gap rather than
substituting a designed result.

## Act 5 — A cafe operator's view (48–60s)

**Voiceover:** “The Barista Cockpit puts the same governed information into
an app a cafe operator can use.”

| Time | Real moving capture and click choreography | Exact on-screen copy |
|---|---|---|
| 48–51s | Open the running `kowhai-barista-cockpit` Databricks App. Let **Café Pulse** load and show its real cafe and weather measures. | **How are the cafes doing?** |
| 51–54s | Click **Bad Data vs Real Alerts**. Select the synthetic `FRG-BAD-001` exception and show its explanation beside the valid warm-fridge alert. | **A fault or a real warning?** |
| 54–57s | Click **Promise Checks**. Open a real check result and, if the live app is ready, submit a triage note for a seeded synthetic exception. Hold on the actual confirmation. | **Check. Explain. Follow up.** |
| 57–60s | Click **Ask the Data**. Ask a short cafe-and-weather question and show the actual answer arriving. | **Ask in your own words.** |

**Capture notes for t7:** This is the running Databricks App, not a local
demo. Use synthetic records only. Show a real triage confirmation only if
the write-back persisted. Leave each tab label visible long enough to read.

## Act 6 — Invitation (60–65s)

**Voiceover and end card:** “One rulebook. Clean data. Real alerts. Built on
Databricks Free Edition. Clone it.”

| Time | Picture and motion | Exact on-screen copy |
|---|---|---|
| 60–62s | The four output cards fold back into the single rulebook; a simple cafe mark appears. | **One rulebook. Clean data. Real alerts.** |
| 62–65s | Hold a high-contrast end card with the invitation and public repository address. | **Built on Databricks Free Edition. Clone it.**<br>`github.com/Jericho2010/flatwhite-contract-lakehouse` |

## Final capture checklist

- Runtime is exactly 65 seconds at 1920×1080.
- Acts 1–3 are animated; Acts 4–5 use moving live browser and app footage.
- Keep the `-99.9°C` reading in quarantine and show the `+9.4°C` reading as
  a Gold alert.
- Show the actual four-task job, Silver and quarantine details, email mask,
  Genie response, four Barista Cockpit tabs, and any successful triage
  write-back.
- All query responses, success indicators, and write-backs come from the
  target workspace. Do not show credentials, private workspace details, or
  unmasked customer data.
- Keep labels readable and let the live interface remain visible.
