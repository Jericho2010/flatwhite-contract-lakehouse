# How one readable rulebook protects cafe data

## The short version

Imagine two fridge readings: **-99.9°C** is outside the sensor's physical
range and likely means the probe is broken; **+9.4°C** is physically
possible, but may be a real warning about warm milk. A good system must keep
the first from distorting reports without hiding the second.

A **data contract** is a clear, testable promise about how information should
look and which values are believable. **LinkML** is a readable, versioned
rulebook for those promises. In this project, a small compiler turns that
rulebook into several things the data system and its users can share.

LinkML is **not** a service running inside Spark, and it does not watch every
row as it arrives. It is a **build-time compiler input**: write the meaning
once, then generate and review the artifacts before deployment. The compiler
in this project is the glue between LinkML and the target formats; LinkML
itself does not magically emit every Databricks object.

The four governed outputs are:

1. An ODCS v3.1.0 data contract for the shape and quality promises.
2. Spark Silver expectations for accepting or quarantining records.
3. Unity Catalog descriptions and PII column-mask definitions.
4. Pydantic models for typed validation at Python boundaries.

The key idea is not “one file means no code.” It is “one reviewed business
definition means fewer places for the same rule to quietly disagree.”

## Why leave Bronze alone?

Bronze is the record of what arrived. Keep it raw, append-only, and as faithful
to the source as practical. If ingestion silently repairs, rejects, or drops a
bad value, it becomes much harder to explain what happened upstream.

Silver is the deliberate boundary where raw events become usable records.
Here, the LinkML rules can accept a row, send it to quarantine with a reason,
or preserve a valid-but-important condition for downstream action. That gives
us both an honest history and trustworthy inputs to business reporting.

### The milk-fridge story

Imagine a cafe's probe sends **-99.9°C** because its cable was unplugged. The
LinkML physical range for a fridge reading is **-15°C to +40°C**. That probe
value is outside the range, so Silver routes the event to quarantine. It never
pulls a temperature average into nonsense.

Now imagine the Auckland milk fridge reads **+9.4°C**. That value is inside the
physical range, so it is valid data and passes Silver. But it is too warm for
safe cold-chain operation. Gold can count it as a real food-safety alert.

That distinction is the “aha”: **valid data is not always safe or good news**.
The physical contract catches impossible readings; business logic raises an
alert for a possible real-world problem. Silently dropping +9.4°C would hide
the very event the team needs to investigate.

## One small model, several useful outputs

The umbrella model at `models/linkml/kowhai_enterprise.yaml` imports shared
types and domain schemas. These excerpts use the actual class and field names:
`FridgeTelemetry` is defined in `kowhai_pos_iot.yaml`; `LoyaltyMember` is
defined in `kowhai_loyalty_weather.yaml`.

```yaml
classes:
  FridgeTelemetry:
    attributes:
      reading_id:
        identifier: true
        range: string
        required: true
      store_id:
        range: string
        required: true
      milk_temp_c:
        range: float
        minimum_value: -15.0
        maximum_value: 40.0
        required: true
  LoyaltyMember:
    attributes:
      customer_email:
        range: string
        required: true
        annotations:
          pii: "true"
          pii_category: email
          classification: confidential
```

The full schema also defines the timestamp, fridge ID, and other fields. In
plain language, its `milk_temp_c` must be between -15 and +40 inclusive.
`customer_email` is confidential PII and receives the configured catalog mask.

### Example compiled Spark SQL expectations

The compiler emits Spark SQL predicates in
`generated/ldp_expectations.json`. The Silver pipeline applies the rules with
`dp.expect_all_or_drop`; a separate flow writes the rejected readings to
`silver_coffee.quarantine_fridge_telemetry`.

```json
{
  "silver_coffee.silver_fridge_telemetry": {
    "rules": [
      {
        "name": "milk_temp_c_min_bound",
        "sql": "milk_temp_c >= -15.0"
      },
      {
        "name": "milk_temp_c_max_bound",
        "sql": "milk_temp_c <= 40.0"
      }
    ]
  }
}
```

Both expressions must pass for a row to enter
`silver_coffee.silver_fridge_telemetry`. The pipeline's
`quarantine_fridge_telemetry` table keeps out-of-range readings with their raw
record and violated-rule reason; Bronze remains the arrival record.

### Example compiled ODCS contract

The contract makes the promise visible to producers and consumers as well as
to the pipeline. This abbreviated excerpt follows the generated ODCS
v3.1.0 structure and names for the fridge table.

```yaml
apiVersion: v3.1.0
kind: DataContract
id: kowhai-silver-fridge-telemetry
servers:
  - server: databricks_workspace
    type: databricks
    catalog: workspace
    schema: silver_coffee
schema:
  - name: silver_fridge_telemetry
    physicalName: silver_fridge_telemetry
    physicalType: table
    properties:
      - name: milk_temp_c
        logicalType: number
        physicalType: DOUBLE
        required: true
        logicalTypeOptions:
          minimum: -15.0
          maximum: 40.0
```

The complete generated version, including every field and SQL quality rule,
lives at `contracts/odcs/silver_fridge_telemetry.odcs.yaml`.

### Example Unity Catalog PII mask

The model's PII annotation can inform generated Unity Catalog metadata and a
mask on the **Silver** column. Readers in the approved group see the email;
other readers see a redacted value. Exact group names and grants belong to
workspace configuration.

```sql
ALTER TABLE ${catalog}.silver_coffee.silver_loyalty_members
  ALTER COLUMN customer_email
  SET MASK ${catalog}.governance_coffee.mask_pii_email;

ALTER TABLE ${catalog}.silver_coffee.silver_loyalty_members_history
  ALTER COLUMN customer_email
  SET MASK ${catalog}.governance_coffee.mask_pii_email;
```

The generated function is
`${catalog}.governance_coffee.mask_pii_email`; it returns full email to the
`kowhai_pii_readers` group and a masked form to other readers. The mask is
applied to Silver's current and SCD2 history tables, never to Bronze. Restrict
Bronze access separately and test the actual workspace's group configuration.

The same model can also produce a Pydantic representation for Python code.
That is useful when an API, test, or ingestion adapter needs a typed object
before a row reaches Spark; Spark still applies its own Silver boundary.

## From notebook learning to a deployable wheel

Databricks Notebooks are a friendly place to explore a feed, sketch a
transformation, and see whether the rule makes sense against real examples.
They are excellent learning tools, but a notebook cell is not automatically
a tested, versioned deployment unit.

Once the behavior is understood, move reusable logic into a Python package:
add focused tests, build a wheel, and let Databricks Asset Bundles (DABs)
install and run that wheel in a job. Keep notebook exploration for questions;
use the wheel for repeatable jobs, reviewable releases, and CI. The transition
is a progression, not a choice between notebooks and “real” engineering.

## Take these three questions with you

- What is the raw fact, and what should the Silver boundary decide about it?
- Is a value physically impossible, or is it valid evidence of a real
  operational problem?
- If the rule changes, can we find and regenerate every place that depends on
  it?

If those questions have clear answers, the YAML is doing useful work.
