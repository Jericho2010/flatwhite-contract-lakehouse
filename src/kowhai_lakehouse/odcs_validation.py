"""Offline ODCS v3.1.0 lint for contracts/odcs/*.odcs.yaml.

Validates every contract three ways:

1. JSON Schema: the official ODCS schema bundled with ``open-data-contract-standard``.
2. Pydantic: ``open_data_contract_standard.model.OpenDataContractStandard``.
3. Kōwhai house rules: apiVersion v3.1.0, Databricks server, unqualified physicalName,
   SQL quality rules that are ``SELECT COUNT(*) ...`` with ``mustBe: 0`` and severity
   ``error`` or ``warning``, and that double-escape regex backslashes for Spark RLIKE.

Live table checks run with Databricks Spark.
"""

from __future__ import annotations

import argparse
import json
import re
from importlib import resources
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft201909Validator
from open_data_contract_standard.model import OpenDataContractStandard

from kowhai_lakehouse import resolve_project_root

_RLIKE_LITERAL = re.compile(r"RLIKE\s+'((?:[^'\\]|\\.)*)'")
_SINGLE_BACKSLASH_ESCAPE = re.compile(r"(?<!\\)\\(?![\\'])")


def load_odcs_json_schema() -> dict[str, Any]:
    text = resources.files("open_data_contract_standard").joinpath("schema.json").read_text(
        encoding="utf-8"
    )
    return json.loads(text)


def _house_rule_errors(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if doc.get("apiVersion") != "v3.1.0":
        errors.append(f"apiVersion must be v3.1.0, got {doc.get('apiVersion')!r}")
    if doc.get("kind") != "DataContract":
        errors.append("kind must be DataContract")
    servers = doc.get("servers") or []
    if not any(s.get("type") == "databricks" for s in servers):
        errors.append("at least one server of type 'databricks' is required")
    for server in servers:
        if not server.get("catalog") or not server.get("schema"):
            errors.append(f"server {server.get('server')!r} needs catalog and schema")
    for obj in doc.get("schema") or []:
        physical = str(obj.get("physicalName", ""))
        if not physical or "." in physical:
            errors.append(f"physicalName must be unqualified, got {physical!r}")
        for rule in obj.get("quality") or []:
            if rule.get("type") != "sql":
                continue
            query = str(rule.get("query", ""))
            if not query.upper().startswith("SELECT "):
                errors.append(f"{rule.get('name')}: SQL quality query must be a SELECT")
            if rule.get("mustBe") != 0:
                errors.append(f"{rule.get('name')}: mustBe must be 0")
            if rule.get("severity", "error") not in ("error", "warning"):
                errors.append(f"{rule.get('name')}: severity must be error or warning")
            for literal in _RLIKE_LITERAL.findall(query):
                if _SINGLE_BACKSLASH_ESCAPE.search(literal):
                    errors.append(
                        f"{rule.get('name')}: RLIKE regex backslashes must be double-escaped "
                        f"for Spark SQL: {literal!r}"
                    )
    return errors


def validate_contract(path: Path, schema: dict[str, Any] | None = None) -> list[str]:
    """Return a list of human-readable errors for one ODCS contract (empty means valid)."""
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        return ["contract is not a YAML mapping"]
    validator = Draft201909Validator(schema or load_odcs_json_schema())
    errors = [
        f"schema: /{'/'.join(str(p) for p in err.absolute_path)}: {err.message}"
        for err in sorted(validator.iter_errors(doc), key=lambda e: list(e.absolute_path))
    ]
    try:
        OpenDataContractStandard.model_validate(doc)
    except Exception as exc:  # pydantic.ValidationError
        errors.append(f"pydantic: {exc}")
    errors.extend(_house_rule_errors(doc))
    return errors


def validate_all(contracts_dir: Path) -> dict[str, list[str]]:
    schema = load_odcs_json_schema()
    files = sorted(contracts_dir.glob("*.odcs.yaml"))
    if not files:
        raise FileNotFoundError(f"No *.odcs.yaml contracts found in {contracts_dir}")
    return {p.name: validate_contract(p, schema) for p in files}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate ODCS v3.1.0 contracts offline.")
    parser.add_argument(
        "--contracts-dir",
        type=Path,
        default=None,
        help="Directory of *.odcs.yaml files (default: <repo>/contracts/odcs).",
    )
    args = parser.parse_args(argv)
    contracts_dir = args.contracts_dir or resolve_project_root() / "contracts" / "odcs"
    results = validate_all(contracts_dir)
    failed = 0
    for name, errors in results.items():
        status = "OK" if not errors else f"FAIL ({len(errors)} errors)"
        print(f"[odcs-lint] {name}: {status}")
        for err in errors:
            print(f"    - {err}")
        failed += bool(errors)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
