# Contributing

Thanks for helping brew The Flat White Lakehouse.

## Ground rules

1. **LinkML is the single source of truth.** Change `models/linkml/*.yaml`, then run
   `uv run kowhai-compile`. Never hand-edit `contracts/odcs/` or `generated/`. CI fails
   if they drift from the model.
2. **100% Databricks.** No DuckDB, no Mermaid. Contracts are verified with PySpark on
   Databricks Serverless (`kowhai-verify-contracts`).
3. **Spark RLIKE patterns are double-escaped.** A LinkML pattern `\s` becomes `'\\s'` in
   Spark SQL text and `"\\\\s"` inside JSON. The compiler does this for you.
4. **Warm milk is valid data.** `milk_temp_c > 5.0` is a Gold cold-chain alert, not a
   contract violation. Contract bounds describe what the sensor can physically report.

## Local workflow

```bash
./setup.sh          # uv sync + guard against duckdb + uv build --wheel
./run.sh            # ruff, compile, ODCS validation, build, pytest, drift check
```

## Pull requests

- Keep each PR to one change and explain *why* in the description.
- Commit regenerated `contracts/` and `generated/` in the same PR as the model change.
- `./run.sh` must pass.
