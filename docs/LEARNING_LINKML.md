# LinkML, contracts, and the Silver boundary

## The short version

LinkML is a way to describe the meaning and shape of data in a readable,
version-controlled YAML model. In this project, that model is the source for a
small compiler that turns the same business rules into several things the
lakehouse can use.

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

The following YAML is a teaching excerpt. The project's compiler conventions
may add identifiers, mappings, and metadata around it.

```yaml
id: https://kowhai.example/models/cold-chain
name: cold_chain
prefixes:
  linkml: https://w3id.org/linkml/
  kohwai: https://kowhai.example/
default_prefix: kohwai
imports:
  - linkml:types

classes:
  MilkFridgeReading:
    description: A temperature reported by a cafe milk-fridge probe.
    attributes:
      reading_id:
        identifier: true
        range: string
        required: true
      cafe_id:
        range: string
        required: true
      captured_at:
        range: datetime
        required: true
      temperature_c:
        description: Probe temperature in degrees Celsius.
        range: decimal
        minimum_value: -15
        maximum_value: 40
        required: true
      contact_email:
        range: string
        annotations:
          pii:
            tag: pii
            value: direct_identifier
```

In plain language, this says a reading has an ID, cafe, timestamp, and
temperature. The temperature must be between -15 and +40 inclusive. An email
is a direct identifier and should receive the configured PII treatment.

### Example compiled Silver expectation

The compiler can turn the physical limit into a Databricks pipeline
expectation. This is illustrative SQL: a real pipeline also needs its source,
target, and quarantine routing.

```sql
CONSTRAINT temperature_in_physical_range
EXPECT (temperature_c >= -15 AND temperature_c <= 40)
ON VIOLATION DROP ROW
```

In a two-output pipeline, the accepted Silver table contains readings in the
physical range; a companion quarantine flow captures out-of-range readings
with their original payload and a reason such as
`temperature_out_of_physical_range`. `DROP ROW` here means “do not put it in
this accepted table,” not “erase the evidence from the Bronze source.”

### Example compiled ODCS contract

The contract makes the promise visible to producers and consumers as well as
to the pipeline. This abbreviated ODCS v3.1.0 example shows the same field
range; it is not a complete deployable contract.

```yaml
apiVersion: v3.1.0
kind: DataContract
id: kohwai.cold-chain.readings
info:
  title: Cafe cold-chain readings
  version: 1.0.0
models:
  MilkFridgeReading:
    properties:
      reading_id:
        type: string
        required: true
      temperature_c:
        type: number
        required: true
        quality:
          - type: library
            metric: valid-temperature-range
            description: Value is between -15 and 40 degrees Celsius.
```

The production compiler should validate its generated contract against the
ODCS version it targets. The example is here to make the translation
understandable, not to replace that validation.

### Example Unity Catalog PII mask

The model's PII annotation can inform generated Unity Catalog metadata and a
mask on the **Silver** column. Readers in the approved group see the email;
other readers see a redacted value. Exact group names and grants belong to
workspace configuration.

```sql
CREATE OR REPLACE FUNCTION catalog_name.governance.mask_email(value STRING)
RETURNS STRING
RETURN CASE
  WHEN is_account_group_member('kohwai_pii_readers') THEN value
  ELSE 'REDACTED'
END;

ALTER TABLE catalog_name.silver.milk_fridge_readings
  ALTER COLUMN contact_email
  SET MASK catalog_name.governance.mask_email;
```

Masking is not a reason to put secrets in the model or to expose raw Bronze
widely. Restrict Bronze access separately, keep only the necessary personal
data, and test the actual workspace's identity and group configuration.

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
