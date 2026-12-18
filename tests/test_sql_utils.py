"""Light SQL helpers used by notebooks and the verifier (no LinkML import)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from kowhai_lakehouse.sql_utils import (
    load_governance_sql,
    split_sql_statements,
    validate_catalog,
)

ROOT = Path(__file__).resolve().parents[1]


def test_split_respects_quotes_comments_and_dollar_blocks() -> None:
    sql = (
        "-- a comment; with a semicolon\n"
        "COMMENT ON TABLE t IS 'a; b';\n"
        "CREATE VIEW v AS $$\nx: 'y; z'\n$$;\n"
        "SELECT 1"
    )
    assert split_sql_statements(sql) == [
        "COMMENT ON TABLE t IS 'a; b'",
        "CREATE VIEW v AS $$\nx: 'y; z'\n$$",
        "SELECT 1",
    ]


@pytest.mark.parametrize("name", ["workspace", "kowhai_prod", "Cat01"])
def test_validate_catalog_accepts_identifiers(name: str) -> None:
    assert validate_catalog(name) == name


@pytest.mark.parametrize("name", ["", "a.b", "x; DROP", "cat-1", "a b"])
def test_validate_catalog_rejects_unsafe(name: str) -> None:
    with pytest.raises(ValueError):
        validate_catalog(name)


def test_load_governance_sql_substitutes_catalog() -> None:
    sql = load_governance_sql("kowhai_dev")
    assert "${catalog}" not in sql
    assert "kowhai_dev.governance_coffee.mask_pii_email" in sql
    with pytest.raises(ValueError):
        load_governance_sql("bad;name")


def test_sql_utils_does_not_import_linkml() -> None:
    assert "linkml" not in Path(sys.modules[split_sql_statements.__module__].__file__).read_text()


def test_wheel_packages_governance_sql() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"generated/uc_governance.sql" = "kowhai_lakehouse/_generated/uc_governance.sql"' in (
        pyproject
    )
