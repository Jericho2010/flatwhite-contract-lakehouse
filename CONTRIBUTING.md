# Contributing

Thanks for helping make The Flat White Lakehouse easier to learn from and
more reliable to run.

## Project principles

1. **Keep the rulebook in LinkML.** Change `models/linkml/*.yaml`, then run
   `uv run kowhai-compile`. Never hand-edit `contracts/odcs/` or `generated/`;
   CI checks that generated files match the model.
2. **Run live table checks with Databricks Spark.** The
   `kowhai-verify-contracts` command checks the deployed tables in the
   workspace.
3. **Let the compiler escape patterns.** A LinkML pattern `\s` becomes `'\\s'`
   in Spark SQL text and `"\\\\s"` inside JSON.
4. **A warm reading can be valid data.** Milk above the cold-chain threshold
   (`cold_chain_threshold_c` in `kowhai_common.yaml`) is a Gold alert, not a
   physical-contract violation. The contract bounds describe what the sensor
   can report.
5. **Version every contract change.** Each contracted class has a
   `contract_version` annotation. When a change alters a contract, raise it:

   | Change | Bump |
   |---|---|
   | Remove a table or column; change a column's type, `required`, key, pattern or bounds | major (`2.0.0`) |
   | Add a table, column, quality rule, relationship or SLA, or change one of them | minor (`1.1.0`) |
   | Reword a description only | patch (`1.0.1`) |

   `uv run kowhai-contract-diff --base-ref origin/main` reports what each
   contract needs; CI and `./run.sh` fail when a bump is missing.

## Local workflow

```bash
./setup.sh          # sync dependencies and build the wheel
./run.sh            # ruff, compile, ODCS validation, semver gate, build, pytest, drift check
```

## Pull requests

- Keep each PR to one change and explain *why* in the description.
- Commit regenerated `contracts/`, `generated/` and `apps/barista-cockpit/generated/` in the
  same PR as the model change.
- `./run.sh` must pass.
