"""Compile the Kōwhai LinkML domain model into ODCS contracts and Databricks artefacts.

Single source of truth: ``models/linkml/kowhai_enterprise.yaml`` (and its imports).
Everything emitted here is deterministic so ``git diff --exit-code`` can gate CI:

* ``contracts/odcs/*.odcs.yaml``     ODCS v3.1.0 data contracts (Databricks servers)
* ``generated/ldp_expectations.json`` Spark SQL expectations for Lakeflow pipelines
* ``generated/uc_governance.sql``     UC comments, PII masks and Metric Views (``${catalog}``)
* ``generated/pydantic_models.py``    LinkML PydanticGenerator output
* ``generated/json_schema.json``      LinkML JsonSchemaGenerator output

Regex patterns are emitted as Spark SQL string literals with backslashes doubled
(``\\s`` in SQL text) because Spark's parser unescapes ``'\\s'`` to the regex ``\\s``.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from linkml.generators.jsonschemagen import JsonSchemaGenerator
from linkml.generators.pydanticgen import PydanticGenerator
from linkml_runtime.linkml_model.meta import SlotDefinition
from linkml_runtime.utils.schemaview import SchemaView

from kowhai_lakehouse import resolve_project_root
from kowhai_lakehouse.sql_utils import CATALOG_PLACEHOLDER, split_sql_statements

ENTERPRISE_SCHEMA_RELPATH = Path("models") / "linkml" / "kowhai_enterprise.yaml"
# The Barista Cockpit app is deployed on its own, so it gets its own copy of the
# compiled artefacts it reads. The drift gate covers this folder too.
APP_GENERATED_RELPATH = Path("apps") / "barista-cockpit" / "generated"
DEFAULT_CATALOG = "workspace"
GOVERNANCE_SCHEMA = "governance_coffee"
MASK_FUNCTION = "mask_pii_email"
PII_READERS_GROUP = "kowhai_pii_readers"


@dataclass(frozen=True)
class TableSpec:
    """Maps a LinkML class onto a governed Unity Catalog table (from class annotations)."""

    class_name: str
    schema_name: str
    table_name: str
    object_type: str = "table"  # "table" (streaming table) or "materialized_view"
    primary_key: tuple[str, ...] = ()  # empty -> the LinkML identifier slot
    masked_siblings: tuple[str, ...] = ()  # extra tables sharing PII column masks

    @property
    def fqn(self) -> str:
        return f"{self.schema_name}.{self.table_name}"


@dataclass(frozen=True)
class ContractSpec:
    """Declarative mapping from one governed table to an ODCS v3.1.0 contract file."""

    contract_id: str
    name: str
    table: TableSpec
    purpose: str
    freshness_minutes: int
    version: str

    @property
    def filename(self) -> str:
        return f"{self.table.table_name}.odcs.yaml"


@dataclass(frozen=True)
class Model:
    """Everything the compiler reads from ``models/``: the LinkML schema plus Metric Views."""

    sv: SchemaView
    tables: tuple[TableSpec, ...]
    contracts: tuple[ContractSpec, ...]
    governance_tables: tuple[TableSpec, ...]
    constants: dict[str, str]
    metric_views: tuple[dict[str, Any], ...]

    def render(self, text: str) -> str:
        """Fill ``{constant}`` placeholders (only known constant names are touched)."""
        for name, value in self.constants.items():
            text = text.replace("{" + name + "}", value)
        return text

    def render_tree(self, obj: Any) -> Any:
        """``render`` every string in a nested dict/list (before YAML dumping, so the
        filled-in text wraps exactly like hand-written text would)."""
        if isinstance(obj, str):
            return self.render(obj)
        if isinstance(obj, dict):
            return {k: self.render_tree(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.render_tree(v) for v in obj]
        return obj


_CONTRACT_ANNOTATIONS = (
    "contract_id",
    "contract_name",
    "contract_purpose",
    "freshness_minutes",
    "contract_version",
)


def _split_list(value: str | None) -> tuple[str, ...]:
    return tuple(v.strip() for v in (value or "").split(",") if v.strip())


def load_schema_constants(sv: SchemaView) -> dict[str, str]:
    """Schema-level annotations across the import closure (e.g. ``cold_chain_threshold_c``)."""
    constants: dict[str, str] = {}
    for name in sv.imports_closure():
        schema = sv.schema_map.get(name)
        if schema is not None:
            constants.update(_annotations(schema))
    return dict(sorted(constants.items()))


GOVERNANCE_KIND = "governance"


def load_table_specs(
    sv: SchemaView,
) -> tuple[tuple[TableSpec, ...], tuple[ContractSpec, ...], tuple[TableSpec, ...]]:
    """Build table, contract and governance-table specs from LinkML class annotations.

    Classes annotated ``kind: governance`` are the project's own operational tables: they
    get DDL and comments but no contract, expectations or quarantine.
    """
    annotated: list[tuple[int, str, dict[str, str]]] = []
    for class_name, cls in sv.all_classes().items():
        ann = _annotations(cls)
        if "table" not in ann:
            continue
        if "order" not in ann:
            raise ValueError(f"{class_name}: a class with a 'table' annotation needs 'order'")
        annotated.append((int(ann["order"]), str(class_name), ann))
    annotated.sort()

    tables: list[TableSpec] = []
    contracts: list[ContractSpec] = []
    governance: list[TableSpec] = []
    for _, class_name, ann in annotated:
        schema_name, _, table_name = ann["table"].partition(".")
        table = TableSpec(
            class_name=class_name,
            schema_name=schema_name,
            table_name=table_name,
            object_type=ann.get("object_type", "table"),
            primary_key=_split_list(ann.get("primary_key")),
            masked_siblings=_split_list(ann.get("masked_siblings")),
        )
        if ann.get("kind") == GOVERNANCE_KIND:
            governance.append(table)
            continue
        tables.append(table)
        present = [k for k in _CONTRACT_ANNOTATIONS if k in ann]
        if not present:
            continue
        missing = sorted(set(_CONTRACT_ANNOTATIONS) - set(present))
        if missing:
            raise ValueError(f"{class_name}: contract annotations missing: {', '.join(missing)}")
        contracts.append(
            ContractSpec(
                contract_id=ann["contract_id"],
                name=ann["contract_name"],
                table=table,
                purpose=" ".join(ann["contract_purpose"].split()),
                freshness_minutes=int(ann["freshness_minutes"]),
                version=ann["contract_version"],
            )
        )
    return tuple(tables), tuple(contracts), tuple(governance)


def load_metric_views(models_dir: Path) -> tuple[dict[str, Any], ...]:
    """Load ``models/metric_views/*.yaml`` (name, schema, spec) in file-name order."""
    views = []
    for path in sorted((models_dir / "metric_views").glob("*.yaml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or not {"name", "schema", "spec"} <= set(doc):
            raise ValueError(f"{path.name}: a Metric View file needs name, schema and spec")
        views.append(doc)
    return tuple(views)


STORE_CODE_TYPE = "StoreId"


def check_store_code_patterns(sv: SchemaView) -> None:
    """Every ``store_id`` / ``*_store_id`` slot must repeat the canonical ``StoreId`` pattern."""
    store_type = sv.get_type(STORE_CODE_TYPE)
    if store_type is None or not store_type.pattern:
        raise ValueError(f"LinkML type {STORE_CODE_TYPE} with a pattern is required")
    for class_name, cls in sv.all_classes().items():
        if _annotations(cls).get("kind") == GOVERNANCE_KIND:
            continue  # operational tables record store ids as received, valid or not
        for slot in sv.class_induced_slots(class_name):
            if slot.name != "store_id" and not slot.name.endswith("_store_id"):
                continue
            pattern = slot.pattern or (
                store_type.pattern if slot.range == STORE_CODE_TYPE else None
            )
            if pattern != store_type.pattern:
                raise ValueError(
                    f"{class_name}.{slot.name}: pattern {pattern!r} differs from "
                    f"{STORE_CODE_TYPE} {store_type.pattern!r}"
                )


def load_model(project_root: Path) -> Model:
    schema_path = project_root / ENTERPRISE_SCHEMA_RELPATH
    if not schema_path.is_file():
        raise FileNotFoundError(f"LinkML enterprise schema not found: {schema_path}")
    sv = SchemaView(str(schema_path))
    check_store_code_patterns(sv)
    tables, contracts, governance_tables = load_table_specs(sv)
    return Model(
        sv=sv,
        tables=tables,
        contracts=contracts,
        governance_tables=governance_tables,
        constants=load_schema_constants(sv),
        metric_views=load_metric_views(project_root / "models"),
    )


# LinkML base type -> (ODCS logicalType, Delta physical type)
_LOGICAL_TO_DELTA: dict[str, tuple[str, str]] = {
    "string": ("string", "STRING"),
    "integer": ("integer", "BIGINT"),
    "float": ("number", "DOUBLE"),
    "double": ("number", "DOUBLE"),
    "boolean": ("boolean", "BOOLEAN"),
    "datetime": ("timestamp", "TIMESTAMP"),
    "date": ("date", "DATE"),
}

# ---------------------------------------------------------------------------
# LinkML slot introspection
# ---------------------------------------------------------------------------


def _annotations(element: Any) -> dict[str, str]:
    ann = getattr(element, "annotations", None)
    if not ann:
        return {}
    items = ann._items() if hasattr(ann, "_items") else ann.items()
    return {str(k): str(getattr(v, "value", v)) for k, v in items}


def resolve_slot_meta(sv: SchemaView, slot: SlotDefinition) -> dict[str, Any]:
    """Resolve base range, Delta type, pattern, bounds, enum values and PII tags of a slot."""
    range_name = slot.range or "string"
    enum_def = sv.get_enum(range_name)
    type_def = sv.get_type(range_name)

    enum_values: list[str] = []
    if range_name in _LOGICAL_TO_DELTA:
        base_range = range_name
    elif enum_def is not None:
        base_range = "string"
        enum_values = list((enum_def.permissible_values or {}).keys())
    elif type_def is not None:
        candidate = str(type_def.typeof or type_def.base or "string")
        base_range = candidate if candidate in _LOGICAL_TO_DELTA else "string"
    else:
        base_range = "string"

    logical_type, physical_type = _LOGICAL_TO_DELTA[base_range]
    pattern = slot.pattern or (type_def.pattern if type_def is not None else None)
    ann = _annotations(slot)
    # e.g. ``physical_type: INT`` keeps an existing table's narrower column type.
    physical_type = ann.get("physical_type", physical_type).upper()
    is_pii = ann.get("pii", "").lower() == "true"
    return {
        "logical_type": logical_type,
        "physical_type": physical_type,
        "pattern": pattern,
        "enum_values": enum_values,
        "enum_name": range_name if enum_values else None,
        "min_val": slot.minimum_value,
        "max_val": slot.maximum_value,
        "is_pii": is_pii,
        "pii_category": ann.get("pii_category"),
        "classification": ann.get("classification", "confidential" if is_pii else "internal"),
        "action": _violation_action(ann, f"slot {slot.name}"),
        "references": ann.get("references"),
    }


VIOLATION_ACTIONS = {"drop": "drop", "warn": "warn"}  # LinkML on_violation -> rule action
ODCS_SEVERITY = {"drop": "error", "warn": "warning"}


def _violation_action(ann: dict[str, str], where: str) -> str:
    """``on_violation: warn`` keeps the row and records it; the default ``drop`` rejects it."""
    value = ann.get("on_violation", "drop").strip().lower()
    if value not in VIOLATION_ACTIONS:
        raise ValueError(f"{where}: on_violation must be one of {sorted(VIOLATION_ACTIONS)}")
    return VIOLATION_ACTIONS[value]


def spark_sql_string_literal(value: str) -> str:
    """Quote ``value`` as a Spark SQL string literal (backslashes doubled, quotes escaped)."""
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _fmt_number(value: Any) -> str:
    return repr(value) if isinstance(value, float) else str(value)


def build_slot_rules(table: TableSpec, slot: SlotDefinition, meta: dict[str, Any]) -> list[dict]:
    """Derive Spark SQL boolean expectations from LinkML slot constraints."""
    col = slot.name
    required = bool(slot.required)
    rules: list[dict[str, Any]] = []

    def guard(expr: str) -> str:
        return expr if required else f"({col} IS NULL OR {expr})"

    def add(suffix: str, sql: str, source: str, desc: str, dimension: str) -> None:
        rules.append(
            {
                "name": f"{col}_{suffix}",
                "column": col,
                "sql": sql,
                "action": meta["action"],
                "dimension": dimension,
                "source_rule": source,
                "description": desc,
            }
        )

    if required:
        add(
            "not_null",
            f"{col} IS NOT NULL",
            "required",
            f"{col} must not be NULL on {table.fqn}.",
            "completeness",
        )
    if meta["pattern"]:
        add(
            "pattern",
            guard(f"{col} RLIKE {spark_sql_string_literal(str(meta['pattern']))}"),
            f"pattern:{meta['pattern']}",
            f"{col} must match regex {meta['pattern']}.",
            "conformity",
        )
    if meta["enum_values"]:
        quoted = ", ".join(spark_sql_string_literal(v) for v in meta["enum_values"])
        add(
            "enum_values",
            guard(f"{col} IN ({quoted})"),
            f"enum:{meta['enum_name']}",
            f"{col} must be one of {meta['enum_name']}: {', '.join(meta['enum_values'])}.",
            "conformity",
        )
    if meta["min_val"] is not None:
        add(
            "min_bound",
            guard(f"{col} >= {_fmt_number(meta['min_val'])}"),
            f"minimum_value:{meta['min_val']}",
            f"{col} must be >= {meta['min_val']}.",
            "conformity",
        )
    if meta["max_val"] is not None:
        add(
            "max_bound",
            guard(f"{col} <= {_fmt_number(meta['max_val'])}"),
            f"maximum_value:{meta['max_val']}",
            f"{col} must be <= {meta['max_val']}.",
            "conformity",
        )
    return rules


_EXPR_SLOT = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_EXPR_SAFE = re.compile(r"^[0-9.\s+\-*/()]*$")
FLOAT_TOLERANCE = "0.01"


def compile_equals_expression(expression: str, slots: dict[str, SlotDefinition]) -> str:
    """Turn a LinkML ``equals_expression`` such as ``{quantity} * {unit_price_nzd}`` into
    Spark SQL. Only ``{slot}`` references, numbers and ``+ - * / ( )`` are allowed."""
    names = _EXPR_SLOT.findall(expression)
    unknown = sorted(set(names) - set(slots))
    if unknown:
        raise ValueError(f"equals_expression {expression!r} references unknown slots: {unknown}")
    if not names or not _EXPR_SAFE.match(_EXPR_SLOT.sub("", expression)):
        raise ValueError(
            f"equals_expression {expression!r} may only use {{slot}}, numbers and + - * / ( )"
        )
    return " ".join(_EXPR_SLOT.sub(lambda m: m.group(1), expression).split())


def build_class_rules(sv: SchemaView, table: TableSpec) -> list[dict[str, Any]]:
    """Cross-field rules from LinkML class ``rules`` (postcondition ``equals_expression``)."""
    cls = sv.get_class(table.class_name)
    slots = {s.name: s for s in sv.class_induced_slots(table.class_name)}
    rules: list[dict[str, Any]] = []
    for idx, rule in enumerate(cls.rules or [], start=1):
        ann = _annotations(rule)
        conditions = getattr(rule.postconditions, "slot_conditions", None) or {}
        if rule.preconditions or not conditions:
            raise ValueError(
                f"{table.class_name} rule {idx}: only unconditional postconditions are supported"
            )
        for target, cond in conditions.items():
            if target not in slots or not cond.equals_expression:
                raise ValueError(
                    f"{table.class_name} rule {idx}: needs equals_expression on a known slot"
                )
            expr = compile_equals_expression(str(cond.equals_expression), slots)
            is_float = resolve_slot_meta(sv, slots[target])["physical_type"] == "DOUBLE"
            tolerance = ann.get("tolerance", FLOAT_TOLERANCE)
            sql = (
                f"ABS({target} - ({expr})) <= {tolerance}"
                if is_float
                else f"{target} = ({expr})"
            )
            used = [target, *_EXPR_SLOT.findall(str(cond.equals_expression))]
            optional = [n for n in dict.fromkeys(used) if not slots[n].required]
            if optional:
                sql = "(" + " OR ".join(f"{n} IS NULL" for n in optional) + f" OR {sql})"
            name = ann.get("rule_name", f"{target}_equals_expression")
            desc = " ".join(str(rule.description or "").split()) or (
                f"{target} must equal {cond.equals_expression}."
            )
            rules.append(
                {
                    "name": name,
                    "column": target,
                    "sql": sql,
                    "action": _violation_action(ann, f"{table.class_name} rule {name}"),
                    "dimension": "accuracy",
                    "source_rule": f"equals_expression:{cond.equals_expression}",
                    "description": desc,
                }
            )
    return rules


def primary_key_columns(sv: SchemaView, table: TableSpec) -> list[str]:
    if table.primary_key:
        return list(table.primary_key)
    return [s.name for s in sv.class_induced_slots(table.class_name) if s.identifier]


def _class_description(sv: SchemaView, table: TableSpec) -> str:
    cls = sv.get_class(table.class_name)
    if cls is None:
        raise KeyError(f"LinkML class not found: {table.class_name}")
    return " ".join(str(cls.description or table.table_name).split())


def _slot_description(slot: SlotDefinition) -> str:
    return " ".join(str(slot.description or slot.name).split())


# ---------------------------------------------------------------------------
# Artefact builders
# ---------------------------------------------------------------------------


def build_ldp_expectations(model: Model) -> dict[str, Any]:
    """Build the Lakeflow expectations registry keyed by ``schema.table``."""
    sv = model.sv
    registry: dict[str, Any] = {}
    for table in model.tables:
        columns: dict[str, str] = {}
        comments: dict[str, str] = {}
        rules: list[dict[str, Any]] = []
        for slot in sv.class_induced_slots(table.class_name):
            meta = resolve_slot_meta(sv, slot)
            columns[slot.name] = meta["physical_type"]
            comments[slot.name] = _slot_description(slot)
            rules.extend(build_slot_rules(table, slot, meta))
        rules.extend(build_class_rules(sv, table))
        registry[table.fqn] = {
            "schema": table.schema_name,
            "table": table.table_name,
            "class_name": table.class_name,
            "table_comment": _class_description(sv, table),
            "primary_key": primary_key_columns(sv, table),
            "columns": columns,
            "column_comments": comments,
            "rules": rules,
            "constants": dict(model.constants),
        }
    return registry


def _quality_from_rule(table: TableSpec, rule: dict[str, Any]) -> dict[str, Any]:
    """ODCS SQL quality rule: count the rows that break a compiled expectation."""
    return {
        "name": f"{table.table_name}_{rule['name']}",
        "type": "sql",
        "description": rule["description"],
        "dimension": rule["dimension"],
        "query": f"SELECT COUNT(*) FROM {table.table_name} WHERE NOT ({rule['sql']})",
        "mustBe": 0,
        "severity": ODCS_SEVERITY[rule["action"]],
    }


def _referential_quality(table: TableSpec, column: str, meta: dict[str, Any]) -> dict[str, Any]:
    """Rows whose ``column`` has no match in the referenced ``table.column`` (nulls allowed).

    Contract-only (needs a join), so it is checked by the verifier, not in the pipeline.
    """
    ref_table, _, ref_column = str(meta["references"]).partition(".")
    if not ref_table or not ref_column or "." in ref_column:
        raise ValueError(f"{table.class_name}.{column}: references must be <table>.<column>")
    return {
        "name": f"{table.table_name}_{column}_references_{ref_table}",
        "type": "sql",
        "description": (
            f"Every non-null {column} must exist in {ref_table}.{ref_column}."
        ),
        "dimension": "consistency",
        "query": (
            f"SELECT COUNT(*) FROM {table.table_name} t WHERE t.{column} IS NOT NULL "
            f"AND NOT EXISTS (SELECT 1 FROM {ref_table} r WHERE r.{ref_column} = t.{column})"
        ),
        "mustBe": 0,
        "severity": ODCS_SEVERITY[meta["action"]],
    }


def build_odcs_contract(model: Model, spec: ContractSpec) -> dict[str, Any]:
    """Build an ODCS v3.1.0 data contract for one governed table."""
    sv = model.sv
    table = spec.table
    pk_cols = primary_key_columns(sv, table)
    properties: list[dict[str, Any]] = []
    quality: list[dict[str, Any]] = []

    for slot in sv.class_induced_slots(table.class_name):
        meta = resolve_slot_meta(sv, slot)
        prop: dict[str, Any] = {
            "name": slot.name,
            "logicalType": meta["logical_type"],
            "physicalType": meta["physical_type"],
            "description": _slot_description(slot),
            "required": bool(slot.required),
            "classification": meta["classification"],
        }
        if slot.name in pk_cols:
            prop["primaryKey"] = True
            prop["primaryKeyPosition"] = pk_cols.index(slot.name) + 1
            if len(pk_cols) == 1:
                prop["unique"] = True
        opts: dict[str, Any] = {}
        if meta["pattern"]:
            opts["pattern"] = str(meta["pattern"])
        elif meta["enum_values"]:
            opts["pattern"] = "^(" + "|".join(meta["enum_values"]) + ")$"
        if meta["min_val"] is not None:
            opts["minimum"] = meta["min_val"]
        if meta["max_val"] is not None:
            opts["maximum"] = meta["max_val"]
        if opts:
            prop["logicalTypeOptions"] = opts
        if meta["is_pii"]:
            prop["tags"] = ["pii"] + (
                [f"pii_category:{meta['pii_category']}"] if meta["pii_category"] else []
            )
            prop["customProperties"] = [
                {
                    "property": "columnMask",
                    "value": f"{GOVERNANCE_SCHEMA}.{MASK_FUNCTION}",
                }
            ]
        properties.append(prop)

        if meta["references"]:
            prop["relationships"] = [{"type": "foreignKey", "to": meta["references"]}]
            quality.append(_referential_quality(table, slot.name, meta))

        quality.extend(_quality_from_rule(table, r) for r in build_slot_rules(table, slot, meta))

    quality.extend(_quality_from_rule(table, r) for r in build_class_rules(sv, table))

    if pk_cols:
        key_expr = ", ".join(pk_cols)
        quality.append(
            {
                "name": f"{table.table_name}_primary_key_unique",
                "type": "sql",
                "description": f"Primary key ({key_expr}) must be unique.",
                "dimension": "uniqueness",
                "query": (
                    f"SELECT COUNT(*) - COUNT(DISTINCT {key_expr}) FROM {table.table_name}"
                ),
                "mustBe": 0,
                "severity": "error",
            }
        )

    return {
        "apiVersion": "v3.1.0",
        "kind": "DataContract",
        "id": spec.contract_id,
        "name": spec.name,
        "version": spec.version,
        "status": "active",
        "domain": "kowhai-coffee",
        "dataProduct": "flat-white-lakehouse",
        "tenant": "kowhai-coffee-co",
        "description": {
            "purpose": spec.purpose,
            "usage": (
                "Auto-compiled from models/linkml/kowhai_enterprise.yaml by kowhai-compile; "
                "do not edit by hand. Verified on Databricks by kowhai-verify-contracts."
            ),
        },
        "tags": ["kowhai", "linkml", table.schema_name],
        "servers": [
            {
                "server": "databricks_workspace",
                "type": "databricks",
                "description": "Databricks Unity Catalog (Serverless).",
                "catalog": DEFAULT_CATALOG,
                "schema": table.schema_name,
            }
        ],
        "team": {
            "name": "Kōwhai Data Platform",
            "members": [
                {
                    "username": "kowhai-data-platform",
                    "name": "Kōwhai Data Platform Engineering",
                    "role": "owner",
                }
            ],
        },
        "slaProperties": [
            {
                "property": "latency",
                "value": spec.freshness_minutes,
                "unit": "minutes",
                "element": table.table_name,
                "driver": "operational",
                "description": (
                    "Maximum minutes since this table was last updated. Checked by "
                    "kowhai-verify-contracts as a warning."
                ),
            }
        ],
        "schema": [
            {
                "name": table.table_name,
                "physicalName": table.table_name,
                "physicalType": table.object_type.replace("_", "-"),
                "description": _class_description(sv, table),
                "properties": properties,
                "quality": quality,
            }
        ],
    }


def build_governance_tables(model: Model) -> dict[str, Any]:
    """Describe the governance tables (columns, types, allowed values) keyed by ``schema.table``.

    Consumed by the contract verifier (Spark schema for audit rows) and the Barista Cockpit
    (allowed triage values), so neither hand-codes the table shape.
    """
    sv = model.sv
    out: dict[str, Any] = {}
    for table in model.governance_tables:
        columns = []
        for slot in sv.class_induced_slots(table.class_name):
            meta = resolve_slot_meta(sv, slot)
            columns.append(
                {
                    "name": slot.name,
                    "physical_type": meta["physical_type"],
                    "required": bool(slot.required),
                    "description": _slot_description(slot),
                    "pattern": str(meta["pattern"]) if meta["pattern"] else None,
                    "enum_values": meta["enum_values"],
                }
            )
        out[table.fqn] = {
            "schema": table.schema_name,
            "table": table.table_name,
            "class_name": table.class_name,
            "table_comment": _class_description(sv, table),
            "columns": columns,
        }
    return out


def _governance_table_ddl(model: Model, table: TableSpec, cat: str) -> list[str]:
    sv = model.sv
    cols = []
    for slot in sv.class_induced_slots(table.class_name):
        meta = resolve_slot_meta(sv, slot)
        null = " NOT NULL" if slot.required else ""
        cols.append(f"    {slot.name} {meta['physical_type']}{null}")
    return [
        f"CREATE TABLE IF NOT EXISTS {cat}.{table.fqn} (",
        ",\n".join(cols),
        ") USING DELTA",
        f"COMMENT {spark_sql_string_literal(_class_description(sv, table))};",
        "",
    ]


def build_uc_governance_sql(model: Model) -> str:
    """Render parameterised UC governance DDL: masks, comments and Metric Views."""
    sv = model.sv
    cat = CATALOG_PLACEHOLDER
    mask_fn = f"{cat}.{GOVERNANCE_SCHEMA}.{MASK_FUNCTION}"
    out: list[str] = [
        "-- =============================================================================",
        "-- AUTO-GENERATED by kowhai-compile from models/linkml/kowhai_enterprise.yaml.",
        "-- Do not edit by hand. Substitute the catalog placeholder before executing.",
        "-- Every statement ends with a semicolon at end of line. No semicolon appears",
        "-- inside any statement, so a plain split on semicolons is safe.",
        "-- =============================================================================",
        "",
        "-- 1. PII masking (Silver only, Bronze landing stays restricted and Gold has no PII)",
        f"CREATE SCHEMA IF NOT EXISTS {cat}.{GOVERNANCE_SCHEMA};",
        "",
        f"CREATE OR REPLACE FUNCTION {mask_fn}(email STRING)",
        "RETURNS STRING",
        "COMMENT 'Masks customer_email unless the caller is in the kowhai_pii_readers group.'",
        "RETURN CASE",
        f"  WHEN is_account_group_member('{PII_READERS_GROUP}') THEN email",
        "  WHEN email IS NULL THEN NULL",
        "  ELSE regexp_replace(email, '^([^@]{1,2})[^@]*(@.*)$', '$1***$2')",
        "END;",
        "",
    ]

    out.append("-- 1b. Governance tables from kowhai_governance.yaml (existing tables are kept)")
    for table in model.governance_tables:
        out += _governance_table_ddl(model, table, cat)

    for table in model.tables:
        for slot in sv.class_induced_slots(table.class_name):
            meta = resolve_slot_meta(sv, slot)
            if not (meta["is_pii"] and table.schema_name.startswith("silver")):
                continue
            for tbl in (table.table_name, *table.masked_siblings):
                out.append(
                    f"ALTER TABLE {cat}.{table.schema_name}.{tbl} "
                    f"ALTER COLUMN {slot.name} SET MASK {mask_fn};"
                )
    out += ["", "-- 2. Table and column comments from LinkML descriptions"]

    for table in (*model.tables, *model.governance_tables):
        fqn = f"{cat}.{table.fqn}"
        is_mv = table.object_type == "materialized_view"
        table_kw = "VIEW" if is_mv else "TABLE"
        alter_kw = "ALTER MATERIALIZED VIEW" if is_mv else "ALTER TABLE"
        out.append(
            f"COMMENT ON {table_kw} {fqn} IS "
            f"{spark_sql_string_literal(_class_description(sv, table))};"
        )
        for slot in sv.class_induced_slots(table.class_name):
            out.append(
                f"{alter_kw} {fqn} ALTER COLUMN {slot.name} COMMENT "
                f"{spark_sql_string_literal(_slot_description(slot))};"
            )
        out.append("")

    out.append("-- 3. Unity Catalog Metric Views (WITH METRICS LANGUAGE YAML)")
    for mv in model.metric_views:
        spec = model.render_tree(mv["spec"])
        body = yaml.safe_dump(spec, sort_keys=False, allow_unicode=True, width=1000)
        out += [
            f"CREATE OR REPLACE VIEW {cat}.{mv['schema']}.{mv['name']}",
            "WITH METRICS",
            "LANGUAGE YAML",
            "AS $$",
            body.rstrip("\n"),
            "$$;",
            "",
        ]
    sql = "\n".join(out).rstrip("\n") + "\n"
    _assert_naive_split_safe(sql)
    return sql


def _assert_naive_split_safe(sql: str) -> None:
    def has_code(chunk: str) -> bool:
        return any(ln.strip() and not ln.lstrip().startswith("--") for ln in chunk.splitlines())

    naive = [s for s in sql.split(";") if has_code(s)]
    if len(naive) != len(split_sql_statements(sql)) or "$$" in "".join(
        line for line in sql.splitlines() if line.lstrip().startswith("--")
    ):
        raise ValueError("Generated governance SQL has a ';' or '$$' inside a statement/comment")


def _normalize_paths(text: str, project_root: Path) -> str:
    resolved = project_root.resolve()
    for prefix in {f"{resolved}/", f"{resolved.as_posix()}/"}:
        text = text.replace(prefix, "")
    return text


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def compile_all(project_root: Path | None = None) -> dict[str, Path]:
    """Compile the LinkML model into ODCS contracts and generated artefacts (deterministic)."""
    root = (project_root or resolve_project_root()).resolve()
    model = load_model(root)
    schema_path = root / ENTERPRISE_SCHEMA_RELPATH
    generated_dir = root / "generated"
    contracts_dir = root / "contracts" / "odcs"
    outputs: dict[str, Path] = {}

    def emit(key: str, path: Path, text: str) -> None:
        outputs[key] = _write(path, model.render(_normalize_paths(text, root)))

    pydantic_code = PydanticGenerator(str(schema_path)).serialize()
    emit("pydantic", generated_dir / "pydantic_models.py", pydantic_code)
    json_schema = JsonSchemaGenerator(str(schema_path)).serialize()
    emit("json_schema", generated_dir / "json_schema.json", json_schema.rstrip("\n") + "\n")

    registry = build_ldp_expectations(model)
    expectations_json = json.dumps(registry, indent=2, ensure_ascii=False) + "\n"
    emit("ldp_expectations", generated_dir / "ldp_expectations.json", expectations_json)
    emit(
        "app_ldp_expectations",
        root / APP_GENERATED_RELPATH / "ldp_expectations.json",
        expectations_json,
    )
    emit("uc_governance", generated_dir / "uc_governance.sql", build_uc_governance_sql(model))

    governance_json = (
        json.dumps(build_governance_tables(model), indent=2, ensure_ascii=False) + "\n"
    )
    emit("governance_tables", generated_dir / "governance_tables.json", governance_json)
    emit(
        "app_governance_tables",
        root / APP_GENERATED_RELPATH / "governance_tables.json",
        governance_json,
    )

    for spec in model.contracts:
        doc = model.render_tree(build_odcs_contract(model, spec))
        emit(
            spec.contract_id,
            contracts_dir / spec.filename,
            yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=100),
        )

    for path in outputs.values():
        text = path.read_text(encoding="utf-8")
        if str(root) in text:
            raise RuntimeError(f"Absolute repo path leaked into generated file: {path}")
        for name in model.constants:
            if "{" + name + "}" in text:
                raise RuntimeError(f"Unfilled {{{name}}} placeholder in {path}")
    return outputs


def main(argv: list[str] | None = None) -> int:
    """CLI: ``kowhai-compile [--project-root PATH]``."""
    parser = argparse.ArgumentParser(description="Compile Kōwhai LinkML into ODCS + artefacts.")
    parser.add_argument("--project-root", type=Path, default=None)
    args = parser.parse_args(argv)
    root = (args.project_root or resolve_project_root()).resolve()
    for name, path in compile_all(root).items():
        print(f"[kowhai-compile] {name}: {path.relative_to(root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
