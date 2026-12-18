# Databricks notebook source
# MAGIC %md
# MAGIC # 02 — Bootstrap UC + Land Kōwhai Feeds (DAB Job Task 1)
# MAGIC
# MAGIC Creates medallion schemas and the Bronze landing Volume,
# MAGIC then runs `kowhai_lakehouse.ingestion.generate_and_land_all` with live Open-Meteo.

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
catalog = dbutils.widgets.get("catalog")

from kowhai_lakehouse.sql_utils import validate_catalog

validate_catalog(catalog)

print(f"[bootstrap] catalog={catalog}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Schemas + Volume

# COMMAND ----------

schemas = (
    "bronze_coffee",
    "silver_coffee",
    "gold_coffee",
    "governance_coffee",
)

for schema in schemas:
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")
    print(f"  schema ready: {catalog}.{schema}")

spark.sql(f"CREATE VOLUME IF NOT EXISTS {catalog}.bronze_coffee.raw_landing")
print(f"  volume ready: {catalog}.bronze_coffee.raw_landing")

# The governance tables (contract_audit_results, operator_triage_log) are compiled from
# models/linkml/kowhai_governance.yaml into uc_governance.sql and created by task 3.

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Generate & land all feeds into the UC Volume

# COMMAND ----------

from kowhai_lakehouse.ingestion import generate_and_land_all

landing_path = f"/Volumes/{catalog}/bronze_coffee/raw_landing"
# Clear prior JSONL so Auto Loader / full-refresh always sees a fresh land.
for rel in (
    "weather/weather_hourly.jsonl",
    "pos_orders/orders.jsonl",
    "fridge_telemetry/readings.jsonl",
    "loyalty_cdc/events.jsonl",
):
    try:
        dbutils.fs.rm(f"{landing_path}/{rel}")
    except Exception as exc:  # noqa: BLE001 — first-run volume may be empty
        print(f"  (skip rm {rel}: {exc})")

summary = generate_and_land_all(
    landing_path,
    seed=42,
    fetch_live_weather=True,
)

display(summary)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Quick volume listing (sanity)

# COMMAND ----------

for rel in (
    "weather/weather_hourly.jsonl",
    "pos_orders/orders.jsonl",
    "fridge_telemetry/readings.jsonl",
    "loyalty_cdc/events.jsonl",
):
    full = f"{landing_path}/{rel}"
    try:
        n = len(dbutils.fs.head(full, 1024).splitlines())
        print(f"  ✓ {rel} (head lines≈{n})")
    except Exception as exc:  # noqa: BLE001 — notebook sanity only
        print(f"  ✗ {rel}: {exc}")

print("[bootstrap] Done. Next: Lakeflow pipeline kowhai_coffee_medallion.")
# Serverless-safe: never raise SystemExit(0)
