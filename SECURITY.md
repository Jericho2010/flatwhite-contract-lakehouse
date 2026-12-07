# Security Policy

The Flat White Lakehouse is a reference project. Kōwhai Coffee Co. is fictional and
every record in it is synthetic. It still follows production habits.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's **private vulnerability reporting**
(Security tab -> "Report a vulnerability") with steps to reproduce and the affected files.
We aim to acknowledge reports within 5 working days.

## Supported versions

Only the latest commit on `main` is supported.

## Data handling and secrets

- **No real PII.** All landing data is generated synthetically by `kowhai-ingest`.
- **PII is declared in the model.** LinkML slots annotated `pii: "true"` (for example
  `LoyaltyMember.customer_email`) compile to a Unity Catalog column mask
  (`governance_coffee.mask_pii_email`) on the Silver tables. Only members of the
  `kowhai_pii_readers` account group see clear text.
- **No credentials in the repo.** Databricks auth comes from the Databricks CLI profile or
  environment (`DATABRICKS_HOST`, OAuth). `.env*` and `.databricks/` are git-ignored.
- **Catalog names are validated** (`^[A-Za-z0-9_]+$`) before they are put into SQL.
- **Supply chain:** dependencies are pinned in `uv.lock`. CI fails if DuckDB enters the lockfile.
