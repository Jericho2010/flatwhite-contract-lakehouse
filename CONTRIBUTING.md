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
4. **A warm reading can be valid data.** `milk_temp_c > 5.0` is a Gold
   cold-chain alert, not a physical-contract violation. The contract bounds
   describe what the sensor can report.

## Local workflow

```bash
./setup.sh          # sync dependencies and build the wheel
./run.sh            # ruff, compile, ODCS validation, build, pytest, drift check
```

## Pull requests

- Keep each PR to one change and explain *why* in the description.
- Commit regenerated `contracts/` and `generated/` in the same PR as the model change.
- `./run.sh` must pass.
