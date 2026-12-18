"""Light SQL helpers shared by the compiler, notebooks and contract verifier.

No LinkML import here, so Databricks notebooks and jobs can use it cheaply.
"""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path

from kowhai_lakehouse import resolve_project_root

CATALOG_PLACEHOLDER = "${catalog}"
GOVERNANCE_SQL_NAME = "uc_governance.sql"
_CATALOG_RE = re.compile(r"^[A-Za-z0-9_]+$")


def validate_catalog(name: str) -> str:
    """Return ``name`` if it is a safe Unity Catalog identifier, else raise ``ValueError``."""
    if not isinstance(name, str) or not _CATALOG_RE.match(name):
        raise ValueError(f"Invalid Unity Catalog name: {name!r}")
    return name


def split_sql_statements(sql: str) -> list[str]:
    """Split generated governance SQL into statements (quote- and ``$$``-aware)."""
    statements: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    in_dollar = False
    i = 0
    while i < len(sql):
        ch = sql[i]
        if quote is None and not in_dollar and sql.startswith("--", i):
            end = sql.find("\n", i)
            i = len(sql) if end == -1 else end + 1
            buf.append("\n")
            continue
        if quote is None and sql.startswith("$$", i):
            in_dollar = not in_dollar
            buf.append("$$")
            i += 2
            continue
        if not in_dollar:
            if quote is None and ch in "'\"":
                quote = ch
            elif quote is not None and ch == "\\":
                buf.append(sql[i : i + 2])
                i += 2
                continue
            elif quote is not None and ch == quote:
                quote = None
            elif quote is None and ch == ";":
                stmt = "".join(buf).strip()
                if stmt:
                    statements.append(stmt)
                buf = []
                i += 1
                continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def read_generated_text(name: str) -> str:
    """Read a compiled artefact: the copy packaged in the wheel, else ``<repo>/generated``."""
    packaged = resources.files("kowhai_lakehouse").joinpath("_generated", name)
    if packaged.is_file():
        return packaged.read_text(encoding="utf-8")
    local = Path(resolve_project_root()) / "generated" / name
    if local.is_file():
        return local.read_text(encoding="utf-8")
    raise FileNotFoundError(
        f"{name} not found in the wheel or in generated/. Run kowhai-compile and rebuild."
    )


def load_governance_sql(catalog: str) -> str:
    """Return ``generated/uc_governance.sql`` with the catalog placeholder filled in."""
    return read_generated_text(GOVERNANCE_SQL_NAME).replace(
        CATALOG_PLACEHOLDER, validate_catalog(catalog)
    )
