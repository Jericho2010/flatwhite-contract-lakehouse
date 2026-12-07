# Security Policy

The Flat White Lakehouse is a reference project. Kōwhai Coffee Co. is
fictional; its cafe feeds are synthetic, while weather is fetched from
Open-Meteo with a deterministic fallback when the live service is
unavailable. The project still follows careful data and access practices.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's **private vulnerability reporting**
(Security tab -> "Report a vulnerability") with steps to reproduce and the affected files.
We aim to acknowledge reports within 5 working days.

## Supported versions

Only the latest commit on `main` is supported.

## Data handling and secrets

- **No real personal information (PII).** POS, fridge, and loyalty records
  are generated synthetically by `kowhai-ingest`; weather is fetched from
  Open-Meteo or generated from its deterministic offline fallback.
- **Personal information is declared in the model.** The LinkML
  `LoyaltyMember.customer_email` slot, annotated `pii: "true"`, compiles to
  the Unity Catalog column mask
  `governance_coffee.mask_pii_email` on `silver_loyalty_members` and
  `silver_loyalty_members_history`. Only members of the `kowhai_pii_readers`
  account group see clear text.
- **No credentials in the repo.** Databricks auth comes from the Databricks CLI profile or
  environment (`DATABRICKS_HOST`, OAuth). `.env*` and `.databricks/` are git-ignored.
- **Catalog names are validated** (`^[A-Za-z0-9_]+$`) before they are put into SQL.
- **Dependencies:** versions are pinned in `uv.lock`, and CI checks the
  dependency set and project tests.
