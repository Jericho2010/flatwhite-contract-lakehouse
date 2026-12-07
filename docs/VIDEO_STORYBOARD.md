---
format: 1920x1080
duration: 65s
message: "A familiar coffee-shop story makes LinkML and data contracts click."
arc: "Hook → Meaning → Aha → Live proof → Operator experience → Invitation"
audience: "Data practitioners curious about LinkML, contracts, and Databricks"
---

# The Flat White Lakehouse — 65-second walkthrough

**Use:** capture-ready handoff for t10 (animation) and t7 (live workspace/app
capture). The finished cut is exactly 65 seconds, 1920×1080. The first three
acts are motion graphics; Acts 4–5 use real, moving browser recordings. No
static screenshots, fabricated query answers, or invented success states.

## Direction for the whole cut

- Keep overlays to a few large words; hold each main phrase long enough to
  read in about two seconds. Narration carries the explanation.
- Use a warm cafe palette against clean, high-contrast type. Let the model
  and real UI be the hero; avoid decorative code that is not in the repo.
- Match-cut animated tiles into the live browser in Act 4, then into the
  Databricks App in Act 5. Screen recordings must visibly move: cursor,
  navigation, click, and real response.
- Capture at 1920×1080 with a steady cursor and browser zoom that leaves
  object names legible. Hide personal account details and never expose
  unmasked customer email.
- Use live Open-Meteo values only when the capture confirms a live response.
  Label the capture time/source; do not present the deterministic fallback as
  live weather.
- Capture only real run statuses and responses. If a live job, mask, Genie
  answer, or triage write-back has not succeeded, do not paint on a green
  result or substitute a mock.

## Act 1 — Animated Hook (0–9s)

**Voiceover:** “Why did my last data contract post lose everyone? Shipping
jargon. Let's try a flat white instead.”

| Time | Picture and motion | Exact on-screen copy |
|---|---|---|
| 0–2s | A stack of dense shipping-container labels clatters into frame. The labels fold into a takeaway coffee cup; a flat white pours in one smooth match-cut. | **Shipping jargon?** |
| 2–5s | Cup lands on a cafe counter. Four location pins pop in, then settle into a simple Aotearoa map: Auckland, Wellington, Christchurch, Queenstown. | **Try a flat white.** |
| 5–9s | Four cafe tiles slide into a row. Each receives an Open-Meteo weather value from the live capture, with a small source/time stamp. A warm-weather tile nudges an iced-coffee icon. | **Four cafes. Real weather.** |

**Animation notes:** Keep the map stylized and uncluttered. Use the actual
four store labels `KC-AKL-01`, `KC-WLG-01`, `KC-CHC-01`, and `KC-ZQN-01` in
small secondary type. Do not invent weather values; if Open-Meteo is
unavailable, omit the live-value treatment rather than calling fallback data
live.

## Act 2 — LinkML Mechanics (9–21s)

**Voiceover:** “LinkML is NOT a runtime service. It is a build-time compiler
for meaning.”

| Time | Picture and motion | Exact on-screen copy |
|---|---|---|
| 9–12s | A clean editor view draws in a ten-line excerpt from `models/linkml/kowhai_enterprise.yaml`. Highlight its imports: shared types, POS/IoT, loyalty/weather; frame it as the umbrella schema, not a file containing every imported field. | **One model.** |
| 12–14s | A connector follows the imported fridge rule to the `FridgeTelemetry.milk_temp_c` range in `models/linkml/kowhai_pos_iot.yaml`; briefly tag the PII field in `LoyaltyMember` as coming from the imported loyalty/weather schema. | **Business meaning, in Git.** |
| 14–21s | The model fans into four real artifact cards. Each card resolves to its checked-in output, not a generic icon. | **Compile once. Govern four ways.** |

**Artifact labels (show all four):**

1. **ODCS v3.1.0** — `contracts/odcs/`
2. **Spark Silver expectations** — `generated/ldp_expectations.json`
3. **Unity Catalog comments + Silver PII mask** — `generated/uc_governance.sql`
4. **Pydantic v2 models** — `generated/pydantic_models.py`

**Animation notes:** Keep YAML legible; reveal the excerpt in short groups
and hold the completed excerpt before it fans out. Show `-15.0` and `40.0`
only beside the imported `milk_temp_c` field. Use actual lines from the
enterprise schema, and label that physical bound as coming from its imported
POS/IoT schema. The model is compiled at build-time; do not animate it as a
service listening to Spark rows.

## Act 3 — Milk-Fridge Aha! (21–33s)

**Voiceover:** “Bronze keeps what arrived. The unplugged probe reads minus
99.9 degrees, and the till glitch is minus 45 dollars; both are quarantined.
But plus 9.4 degrees is valid — and a real cold-chain alert.”

| Time | Picture and motion | Exact on-screen copy |
|---|---|---|
| 21–23s | Raw POS and fridge events stream intact into Bronze. A stamped “received” card stays visible behind the Silver gate. | **Bronze keeps the receipt.** |
| 23–27s | The gate checks two real synthetic exceptions. `FRG-BAD-001` shows `milk_temp_c: -99.9`; `ORD-BAD-001` shows `order_total_nzd: -45.00`. Both bounce into their named Silver quarantine lanes. | **Impossible? Quarantine.** |
| 27–30s | Close on the two quarantine labels: `silver_coffee.quarantine_fridge_telemetry` and `silver_coffee.quarantine_orders`. Neither value enters the clean Silver stream. | **Evidence stays. Averages stay clean.** |
| 30–33s | `FRG-ALERT-001` at `+9.4°C` passes the physical `-15..+40°C` gate. It reaches `gold_coffee.gold_fridge_cold_chain_alerts`; an amber alert pulses once. | **Valid data. Real alert.** |

**Animation notes:** Make the logic visually unambiguous: `-99.9°C` is
outside the physical range; `+9.4°C` is inside it but exceeds the `>5.0°C`
business alert threshold. Do not send the warm reading to quarantine.

## Act 4 — Live Databricks Tour (33–48s)

**Voiceover:** “Now follow the same meaning through the real Databricks
workflow.”

| Time | Real moving capture and click choreography | Exact on-screen copy |
|---|---|---|
| 33–38s | In the Databricks workspace, open **Jobs & Pipelines → `kowhai_e2e_orchestrator` → latest run**. Move across the actual DAG in order: `bootstrap_and_ingest` notebook → `run_coffee_medallion_pipeline` → `apply_uc_governance_and_metrics` notebook → `verify_odcs_contracts_wheel`. Pause on the wheel task’s real run details. | **Notebook → pipeline → wheel** |
| 38–43s | Open **Lakeflow Declarative Pipelines → `kowhai_coffee_medallion`**. Fit the live graph to view, click `silver_coffee.silver_fridge_telemetry`, then click `silver_coffee.quarantine_fridge_telemetry` and show its actual expectations/flow details. | **Silver decides. Quarantine explains.** |
| 43–48s | Open Unity Catalog’s Silver loyalty table and reveal the `customer_email` column’s actual mask binding without showing an unmasked value. Switch to the real Genie Space, enter and submit: “Compare net revenue and average temperature by city.” Hold on Genie’s actual response. | **Masked by policy. Answered by Genie.** |

**Capture notes for t7:** Record the browser continuously at full resolution,
with real pointer movement and real page transitions. Use the run’s actual
status and wait for the real Genie response; trim only dead navigation time,
never replace the answer with a designed fake. If any element is not ready in
the target workspace, leave it out and report the gap rather than implying it
was verified.

## Act 5 — Live Barista Cockpit (48–60s)

**Voiceover:** “And the same governed data becomes something a cafe operator
can actually use.”

| Time | Real moving capture and click choreography | Exact on-screen copy |
|---|---|---|
| 48–51s | Open the running `kowhai-barista-cockpit` Databricks App. Move from **Live Weather** to **Cafe Pulse**; let the actual cafe/weather view finish loading. | **Weather meets cafe pulse.** |
| 51–54s | Click **LinkML Glass-Box**, then **Quarantine**. Select the synthetic `FRG-BAD-001` exception and show its rule/reason beside the valid warm alert, if the app presents both. | **See why a row moved.** |
| 54–57s | In the app, select a seeded synthetic exception, choose a real available disposition, enter a short note, and submit the Barista Triage write-back. Hold on the app’s actual confirmation/ledger update. | **Triage. Write back.** |
| 57–60s | Switch to the app’s Genie interaction. Ask the same coffee/weather question and show the actual answer appearing in the app. | **Ask the data.** |

**Capture notes for t7:** This must be the running Databricks App, not a local
browser mock. Use synthetic records only. Show the real submit action and
confirmation; if the triage write-back has not persisted, do not imply it
has. Keep the transition moving, but leave enough frames to read the selected
exception and status.

## Act 6 — Exploratory Outro (60–65s)

**Voiceover and end-card copy:** “One LinkML model. One hundred percent Pure
Databricks. Zero DuckDB. Clone it and run on Free Edition.”

| Time | Picture and motion | Exact on-screen copy |
|---|---|---|
| 60–62s | The four generated artifact cards fold into one YAML page; the page becomes a simple coffee-cup mark. | **One LinkML model.** |
| 62–65s | Hold a high-contrast end card. Stack the platform promise, invitation, and repository URL; keep the URL visible for the full three seconds. | **100% Pure Databricks. Zero DuckDB.**<br>**Clone it & run on Free Edition.**<br>`https://github.com/Jericho2010/flatwhite-contract-lakehouse` |

## Final capture checklist

- Runtime: 65 seconds total; 1920×1080 throughout.
- Acts 1–3 are animated; Acts 4–5 show moving live browser/app footage.
- The weather tile is from an identified live Open-Meteo capture, never the
  fallback series presented as live.
- The `-99.9°C` and `-$45.00` records route to Silver quarantine; `+9.4°C`
  passes Silver and appears in Gold as a cold-chain alert.
- Show the actual four-task Job DAG, Lakeflow expectations, UC mask binding,
  Genie response, app tab changes, and triage write-back.
- All query responses, success indicators, and write-backs come from the
  target workspace. Do not expose credentials, personal workspace details,
  or unmasked customer data.
- Keep each animated overlay short and readable; let the live UI remain
  legible rather than covering it with explanatory text.
