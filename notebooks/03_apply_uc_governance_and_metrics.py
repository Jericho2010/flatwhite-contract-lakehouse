# Databricks notebook source
# MAGIC %md
# MAGIC # 03 — Apply UC Governance & Metric Views (DAB Job Task 3)
# MAGIC
# MAGIC Executes compiled `generated/uc_governance.sql` (substituting `${catalog}`) to apply:
# MAGIC - LinkML-derived Unity Catalog table/column comments
# MAGIC - Silver-only `mask_pii_email` dynamic PII mask
# MAGIC - UC Metric Views `gold_coffee.mv_daily_cafe_kpis` & `gold_coffee.mv_fridge_health_kpis`

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
catalog = dbutils.widgets.get("catalog")

from kowhai_lakehouse.sql_utils import load_governance_sql, split_sql_statements, validate_catalog

validate_catalog(catalog)

print(f"[governance] catalog={catalog}")

# COMMAND ----------

import re

# The compiled SQL is packaged in the wheel, so this works without the repo on the path.
raw_sql = load_governance_sql(catalog)
print(f"[governance] Loaded uc_governance.sql ({len(raw_sql)} chars)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Split & execute statements
# MAGIC Every statement is idempotent (CREATE OR REPLACE / IF NOT EXISTS / SET MASK / COMMENT),
# MAGIC so a re-run is safe. Any failure fails this task, after every statement has been tried.

# COMMAND ----------

statements = split_sql_statements(raw_sql)
print(f"[governance] Executing {len(statements)} SQL statements...")

failures: list[str] = []
for idx, stmt in enumerate(statements, start=1):
    preview = re.sub(r"\s+", " ", stmt)[:120]
    try:
        spark.sql(stmt)
        print(f"  [{idx}/{len(statements)}] OK  {preview}")
    except Exception as exc:  # noqa: BLE001 — collected and raised below
        failures.append(f"[{idx}] {preview} -> {exc}")
        print(f"  [{idx}/{len(statements)}] ERR {preview}\n       → {exc}")

print(f"[governance] Applied {len(statements) - len(failures)}/{len(statements)} statements.")
if failures:
    raise RuntimeError(
        f"{len(failures)} governance statement(s) failed:\n" + "\n".join(failures)
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ## Sanity: Metric Views present?

# COMMAND ----------

metric_views = ("mv_daily_cafe_kpis", "mv_fridge_health_kpis")
missing = [
    mv for mv in metric_views if not spark.catalog.tableExists(f"{catalog}.gold_coffee.{mv}")
]
for mv in metric_views:
    print(f"  {'✗' if mv in missing else '✓'} {catalog}.gold_coffee.{mv}")
if missing:
    raise RuntimeError(f"Metric Views missing after governance: {', '.join(missing)}")

print("[governance] Done. Next: pure-Spark ODCS wheel verification task.")
# Serverless-safe: never raise SystemExit(0)
