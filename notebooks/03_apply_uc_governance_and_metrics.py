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

if not catalog or not catalog.replace("_", "").isalnum():
    raise ValueError(f"Invalid Unity Catalog name: {catalog!r}")

print(f"[governance] catalog={catalog}")

# COMMAND ----------

import re
from pathlib import Path

candidates = [
    Path.cwd() / "generated" / "uc_governance.sql",
    Path.cwd().parent / "generated" / "uc_governance.sql",
]
sql_path = None
for path in candidates:
    if path.exists():
        sql_path = path
        break
if sql_path is None:
    for nested in Path.cwd().glob("**/generated/uc_governance.sql"):
        sql_path = nested
        break

if sql_path is None:
    raise FileNotFoundError(
        "generated/uc_governance.sql not found. Run kowhai-compile before this task."
    )

raw_sql = sql_path.read_text(encoding="utf-8").replace("${catalog}", catalog)
print(f"[governance] Loaded {sql_path} ({len(raw_sql)} chars)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Split & execute SQL batches
# MAGIC
# MAGIC Splits on semicolons outside of dollar-quoted Metric View bodies (`$$ ... $$`).

# COMMAND ----------

def split_sql_batches(script: str) -> list[str]:
    """Split a SQL script into executable batches, respecting $$ dollar quotes."""
    batches: list[str] = []
    buf: list[str] = []
    in_dollar = False
    i = 0
    while i < len(script):
        if script.startswith("$$", i):
            in_dollar = not in_dollar
            buf.append("$$")
            i += 2
            continue
        ch = script[i]
        if ch == ";" and not in_dollar:
            stmt = "".join(buf).strip()
            if stmt:
                batches.append(stmt)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        batches.append(tail)
    return batches


batches = split_sql_batches(raw_sql)
print(f"[governance] Executing {len(batches)} SQL batches...")

ok = 0
for idx, stmt in enumerate(batches, start=1):
    preview = re.sub(r"\s+", " ", stmt)[:120]
    try:
        spark.sql(stmt)
        ok += 1
        print(f"  [{idx}/{len(batches)}] OK  {preview}")
    except Exception as exc:  # noqa: BLE001 — surface & continue for idempotent re-runs
        print(f"  [{idx}/{len(batches)}] ERR {preview}\n       → {exc}")

print(f"[governance] Applied {ok}/{len(batches)} statements.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Sanity: Metric Views present?

# COMMAND ----------

for mv in (
    f"{catalog}.gold_coffee.mv_daily_cafe_kpis",
    f"{catalog}.gold_coffee.mv_fridge_health_kpis",
):
    try:
        rows = spark.sql(f"SHOW VIEWS IN {catalog}.gold_coffee").collect()
        names = {r.viewName if hasattr(r, "viewName") else r[0] for r in rows}
        short = mv.split(".")[-1]
        print(f"  {'✓' if short in names else '?'} {mv} (seen_in_schema={short in names})")
    except Exception as exc:  # noqa: BLE001
        print(f"  ! could not list views for {mv}: {exc}")

print("[governance] Done. Next: pure-Spark ODCS wheel verification task.")
# Serverless-safe: never raise SystemExit(0)
