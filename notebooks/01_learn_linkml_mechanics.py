# Databricks notebook source
# MAGIC %md
# MAGIC # 01 — Learn LinkML Mechanics (Kōwhai Coffee Co.)
# MAGIC
# MAGIC This interactive notebook walks the **build-time** LinkML path:
# MAGIC one business YAML (`models/linkml/kowhai_enterprise.yaml`) compiled into
# MAGIC ODCS contracts, Spark Silver expectations, Pydantic models, and Unity Catalog
# MAGIC PII masks. LinkML is **not** a Spark runtime — it is a compiler for meaning.
# MAGIC
# MAGIC Progression: explore here in a Databricks Notebook → promote the same logic
# MAGIC into the tested `kowhai-contract-lakehouse` Python wheel deployed by DABs.

# COMMAND ----------

# MAGIC %md
# MAGIC ## 0. Catalog widget + imports

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
catalog = dbutils.widgets.get("catalog")
print(f"Using catalog={catalog}")

from pathlib import Path

from linkml_runtime.utils.schemaview import SchemaView

# Bundle working directory usually resolves to the deployed repo root.
candidates = [
    Path.cwd(),
    Path.cwd().parent,
    Path("/Workspace"),
]
schema_path = None
for root in candidates:
    hit = root / "models" / "linkml" / "kowhai_enterprise.yaml"
    if hit.exists():
        schema_path = hit
        break
    # Search one level deeper for .bundle/.../files layout
    for nested in root.glob("**/models/linkml/kowhai_enterprise.yaml"):
        schema_path = nested
        break
    if schema_path:
        break

if schema_path is None:
    print("WARN: kowhai_enterprise.yaml not found yet — t10 may still be writing models/.")
    print("Re-run this cell after Wave 1 model compile lands.")
else:
    print(f"Loading SchemaView from {schema_path}")
    sv = SchemaView(str(schema_path))
    print(f"Schema id: {sv.schema.id} | name: {sv.schema.name}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Classes & slots — the single source of truth
# MAGIC
# MAGIC A LinkML **slot** is one business field with type, range, constraints, and
# MAGIC annotations (description, PII, physical bounds). That one declaration is what
# MAGIC the compiler fans out into four governed layers.

# COMMAND ----------

if schema_path is None:
    print("Schema not available — skipping slot walkthrough.")
else:
    class_names = sorted(sv.all_classes().keys())
    print("Classes in kowhai_enterprise.yaml:")
    for name in class_names:
        print(f"  - {name}")

    # Prefer a fridge / order class if present; else first class with slots.
    focus = None
    for preferred in (
        "FridgeTelemetryReading",
        "FridgeReading",
        "PosOrder",
        "Order",
        "LoyaltyMember",
    ):
        if preferred in sv.all_classes():
            focus = preferred
            break
    if focus is None and class_names:
        focus = class_names[0]

    print(f"\nInspecting class: {focus}")
    induced = sv.induced_class(focus)
    for slot_name in induced.slots or []:
        slot = sv.induced_slot(slot_name, focus)
        print(
            f"  slot={slot_name:24} range={slot.range!s:16} "
            f"required={bool(slot.required)} "
            f"minimum_value={getattr(slot, 'minimum_value', None)} "
            f"maximum_value={getattr(slot, 'maximum_value', None)}"
        )

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. One slot → four compiled artefacts
# MAGIC
# MAGIC Teaching story: `milk_temp_c` is physically valid only in **-15°C .. +40°C**.
# MAGIC
# MAGIC | Layer | What the compiler emits |
# MAGIC | --- | --- |
# MAGIC | ODCS v3.1.0 | quality rule / schema property on the fridge contract |
# MAGIC | Spark Silver expectations | `EXPECT milk_temp_c BETWEEN -15 AND 40 ON VIOLATION DROP ROW` (quarantine path) |
# MAGIC | Pydantic | `Field(ge=-15, le=40)` on the generated model |
# MAGIC | Unity Catalog | column COMMENT + (for email) Silver-only dynamic mask |
# MAGIC
# MAGIC **-99.9°C** (unplugged thermistor) fails the physical contract → Silver Quarantine.
# MAGIC **+9.4°C** is *valid* data that still fires a Gold `COLD_CHAIN_ALERT` (> 5.0°C).

# COMMAND ----------

from IPython.display import Markdown, display

slot_name = "milk_temp_c"
examples = {
    "linkml_yaml": f"""```yaml
# models/linkml/kowhai_enterprise.yaml (illustrative)
slots:
  {slot_name}:
    description: Milk fridge probe temperature in Celsius
    range: float
    minimum_value: -15.0
    maximum_value: 40.0
    required: true
```""",
    "odcs": f"""```yaml
# contracts/odcs/... (compiled)
properties:
  - name: {slot_name}
    logicalType: number
    quality:
      - type: sql
        description: Physical probe range from LinkML
        query: "{slot_name} BETWEEN -15.0 AND 40.0"
```""",
    "spark_expectation": f"""```python
# generated Spark Silver expectation (illustrative)
df = (
    bronze_fridge
    .expect_or_drop("{slot_name} BETWEEN -15.0 AND 40.0")
)
# Violations (e.g. FRG-BAD-001 milk_temp_c=-99.9) land in quarantine_fridge_telemetry
```""",
    "pydantic": f"""```python
# generated/pydantic/... (illustrative)
from pydantic import BaseModel, Field

class FridgeTelemetryReading(BaseModel):
    {slot_name}: float = Field(ge=-15.0, le=40.0)
```""",
    "uc_mask": """```sql
-- Silver-only dynamic PII mask (customer_email), never on Bronze
CREATE OR REPLACE FUNCTION {catalog}.governance_coffee.mask_pii_email(email STRING)
RETURNS STRING
RETURN CASE
  WHEN is_account_group_member('kowhai_pii_readers') THEN email
  ELSE regexp_replace(email, '(^.).*(@.*$)', '$1***$2')
END;
```""".replace("{catalog}", catalog),
}

display(Markdown("### LinkML slot"))
display(Markdown(examples["linkml_yaml"]))
display(Markdown("### → ODCS contract rule"))
display(Markdown(examples["odcs"]))
display(Markdown("### → Spark Silver expectation + quarantine"))
display(Markdown(examples["spark_expectation"]))
display(Markdown("### → Pydantic Field"))
display(Markdown(examples["pydantic"]))
display(Markdown("### → UC PII mask (email example, Silver-only)"))
display(Markdown(examples["uc_mask"]))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Peek at compiled artefacts on the volume / workspace
# MAGIC
# MAGIC After `kowhai-compile` (Python wheel / CI), these paths should exist:

# COMMAND ----------

project_roots = [Path.cwd(), *Path.cwd().glob("**/generated")]
markers = [
    "generated/odcs",
    "contracts/odcs",
    "generated/pydantic",
    "generated/uc_governance.sql",
    "generated/ldp_expectations.json",
]
print("Compiled artefact probe:")
seen = set()
for root in [Path.cwd(), Path.cwd().parent]:
    for marker in markers:
        p = root / marker
        if p.exists() and str(p) not in seen:
            seen.add(str(p))
            print(f"  ✓ {p}")
if not seen:
    print("  (none yet — run kowhai-compile / wait for Wave 1 compiler output)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Takeaway
# MAGIC
# MAGIC - **Bronze** keeps raw truth (including poison pills) untouched.
# MAGIC - **LinkML governs the Silver boundary** — bad physics go to Quarantine.
# MAGIC - **Gold** alerts on *valid* but operationally bad milk temps (9.4°C).
# MAGIC - Next: notebook `02_bootstrap_and_ingest` lands the real feeds; later the
# MAGIC   same verification logic graduates into the `kowhai-verify-contracts` wheel task.
# MAGIC
# MAGIC Serverless-safe: this notebook never calls `SystemExit`.
