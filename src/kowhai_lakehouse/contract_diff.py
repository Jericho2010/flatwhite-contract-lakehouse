"""Contract semver gate: a contract change must bump ``version`` at least as far as it needs.

Compares every ``contracts/odcs/*.odcs.yaml`` with the same file at a git base ref
(e.g. ``origin/main``) and classifies the change from a consumer's point of view:

* **major**: a table or column is removed, or a column's type, ``required``, key or
  constraints (pattern, minimum, maximum) change; the contract id or servers change.
* **minor**: a table, column, quality rule, relationship or SLA is added or changed.
* **patch**: only descriptive text changes.

The new version must be a bump of at least that level, and must never go backwards. A
version is set in the LinkML model with the ``contract_version`` class annotation.

CLI: ``kowhai-contract-diff --base-ref origin/main``. Exit code 1 when a bump is missing.
"""

from __future__ import annotations

import argparse
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from kowhai_lakehouse import resolve_project_root

LEVELS = ("none", "patch", "minor", "major")
_SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")

# Column fields whose change can break a consumer.
_MAJOR_PROPERTY_FIELDS = (
    "logicalType",
    "physicalType",
    "required",
    "primaryKey",
    "primaryKeyPosition",
    "unique",
    "logicalTypeOptions",
)
# Column fields that add or change guarantees without breaking readers.
_MINOR_PROPERTY_FIELDS = ("relationships", "tags", "classification", "customProperties")
_MAJOR_TOP_FIELDS = ("id", "kind", "apiVersion", "servers")
_MINOR_TOP_FIELDS = ("slaProperties", "status")
_IGNORED_TOP_FIELDS = ("version", "schema")


@dataclass
class Change:
    level: str = "none"
    reasons: list[str] = field(default_factory=list)

    def add(self, level: str, reason: str) -> None:
        self.reasons.append(f"{level}: {reason}")
        if LEVELS.index(level) > LEVELS.index(self.level):
            self.level = level


def parse_version(value: Any) -> tuple[int, int, int]:
    match = _SEMVER.match(str(value or ""))
    if not match:
        raise ValueError(f"contract version must be MAJOR.MINOR.PATCH, got {value!r}")
    return int(match[1]), int(match[2]), int(match[3])


def bump_level(old: str, new: str) -> str:
    """Level of the bump from ``old`` to ``new`` ('none' if equal); raises if it goes back."""
    o, n = parse_version(old), parse_version(new)
    if n < o:
        raise ValueError(f"version goes backwards: {old} -> {new}")
    if n == o:
        return "none"
    if n[0] > o[0]:
        return "major"
    if n[1] > o[1]:
        return "minor" if n[0] == o[0] else "major"
    return "patch"


def _by_name(items: list[Any] | None) -> dict[str, dict[str, Any]]:
    return {str(i.get("name")): i for i in items or [] if isinstance(i, dict)}


def _compare_properties(change: Change, table: str, old: dict, new: dict) -> None:
    old_props, new_props = _by_name(old.get("properties")), _by_name(new.get("properties"))
    for name in sorted(old_props.keys() - new_props.keys()):
        change.add("major", f"{table}.{name} removed")
    for name in sorted(new_props.keys() - old_props.keys()):
        change.add("minor", f"{table}.{name} added")
    for name in sorted(old_props.keys() & new_props.keys()):
        a, b = old_props[name], new_props[name]
        for key in _MAJOR_PROPERTY_FIELDS:
            if a.get(key) != b.get(key):
                change.add("major", f"{table}.{name} {key} {a.get(key)!r} -> {b.get(key)!r}")
        for key in _MINOR_PROPERTY_FIELDS:
            if a.get(key) != b.get(key):
                change.add("minor", f"{table}.{name} {key} changed")
        known = {"name", *_MAJOR_PROPERTY_FIELDS, *_MINOR_PROPERTY_FIELDS}
        if {k: v for k, v in a.items() if k not in known} != {
            k: v for k, v in b.items() if k not in known
        }:
            change.add("patch", f"{table}.{name} description or text changed")


def _compare_quality(change: Change, table: str, old: dict, new: dict) -> None:
    old_q, new_q = _by_name(old.get("quality")), _by_name(new.get("quality"))
    for name in sorted(old_q.keys() - new_q.keys()):
        change.add("minor", f"{table} quality rule {name} removed")
    for name in sorted(new_q.keys() - old_q.keys()):
        change.add("minor", f"{table} quality rule {name} added")
    for name in sorted(old_q.keys() & new_q.keys()):
        a, b = old_q[name], new_q[name]
        rule_keys = ("type", "query", "mustBe", "severity")
        if any(a.get(k) != b.get(k) for k in rule_keys):
            change.add("minor", f"{table} quality rule {name} changed")
        elif a != b:
            change.add("patch", f"{table} quality rule {name} description changed")


def classify(old: dict[str, Any], new: dict[str, Any]) -> Change:
    """The smallest semver bump the change from ``old`` to ``new`` needs, with reasons."""
    change = Change()
    for key in _MAJOR_TOP_FIELDS:
        if old.get(key) != new.get(key):
            change.add("major", f"{key} changed")
    for key in _MINOR_TOP_FIELDS:
        if old.get(key) != new.get(key):
            change.add("minor", f"{key} changed")
    known = {*_MAJOR_TOP_FIELDS, *_MINOR_TOP_FIELDS, *_IGNORED_TOP_FIELDS}
    for key in sorted((old.keys() | new.keys()) - known):
        if old.get(key) != new.get(key):
            change.add("patch", f"{key} changed")

    old_objs, new_objs = _by_name(old.get("schema")), _by_name(new.get("schema"))
    for name in sorted(old_objs.keys() - new_objs.keys()):
        change.add("major", f"table {name} removed")
    for name in sorted(new_objs.keys() - old_objs.keys()):
        change.add("minor", f"table {name} added")
    for name in sorted(old_objs.keys() & new_objs.keys()):
        a, b = old_objs[name], new_objs[name]
        for key in ("physicalName", "physicalType"):
            if a.get(key) != b.get(key):
                change.add("major", f"table {name} {key} {a.get(key)!r} -> {b.get(key)!r}")
        _compare_properties(change, name, a, b)
        _compare_quality(change, name, a, b)
        rest = {"name", "physicalName", "physicalType", "properties", "quality"}
        if {k: v for k, v in a.items() if k not in rest} != {
            k: v for k, v in b.items() if k not in rest
        }:
            change.add("patch", f"table {name} description changed")
    return change


def check_contract(old: dict[str, Any] | None, new: dict[str, Any]) -> tuple[bool, str]:
    """``(ok, message)`` for one contract against its base version (None = new contract)."""
    new_version = str(new.get("version"))
    if old is None:
        parse_version(new_version)
        return True, f"new contract at {new_version}"
    old_version = str(old.get("version"))
    change = classify(old, new)
    try:
        bumped = bump_level(old_version, new_version)
    except ValueError as exc:
        return False, str(exc)
    head = f"{old_version} -> {new_version}, change needs {change.level}"
    detail = "".join(f"\n      - {r}" for r in change.reasons)
    if LEVELS.index(bumped) < LEVELS.index(change.level):
        return False, f"{head} but the version bump is {bumped}{detail}"
    return True, f"{head}{detail}"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    ).stdout


def load_base_contracts(root: Path, base_ref: str, contracts_rel: str) -> dict[str, dict]:
    """``{file_name: contract}`` for every contract at ``base_ref``."""
    _git(root, "rev-parse", "--verify", f"{base_ref}^{{commit}}")
    names = _git(root, "ls-tree", "--name-only", base_ref, f"{contracts_rel}/").splitlines()
    out: dict[str, dict] = {}
    for path in names:
        if path.endswith(".odcs.yaml"):
            out[Path(path).name] = yaml.safe_load(_git(root, "show", f"{base_ref}:{path}"))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fail when a contract change lacks a semver bump.")
    parser.add_argument("--base-ref", required=True, help="Git ref to compare with.")
    parser.add_argument(
        "--allow-removal", action="store_true", help="Allow a contract file to be deleted."
    )
    args = parser.parse_args(argv)

    root = resolve_project_root()
    contracts_dir = root / "contracts" / "odcs"
    base = load_base_contracts(root, args.base_ref, "contracts/odcs")
    current = {
        p.name: yaml.safe_load(p.read_text(encoding="utf-8"))
        for p in sorted(contracts_dir.glob("*.odcs.yaml"))
    }

    failures = 0
    for name in sorted(base.keys() | current.keys()):
        if name not in current:
            ok = args.allow_removal
            message = "contract removed" + ("" if ok else " (pass --allow-removal if intended)")
        else:
            ok, message = check_contract(base.get(name), current[name])
        print(f"[contract-diff] {'OK  ' if ok else 'FAIL'} {name}: {message}")
        failures += not ok
    if failures:
        print(
            f"[contract-diff] {failures} contract(s) need a bigger version bump. Raise "
            "contract_version on the LinkML class and re-run kowhai-compile."
        )
        return 1
    print(f"[contract-diff] all contracts versioned correctly against {args.base_ref}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
