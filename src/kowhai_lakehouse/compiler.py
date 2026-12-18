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
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from linkml.generators.jsonschemagen import JsonSchemaGenerator
from linkml.generators.pydanticgen import PydanticGenerator
from linkml_runtime.linkml_model.meta import SlotDefinition
from linkml_runtime.utils.schemaview import SchemaView

from kowhai_lakehouse import resolve_project_root

ENTERPRISE_SCHEMA_RELPATH = Path("models") / "linkml" / "kowhai_enterprise.yaml"
# The Barista Cockpit app is deployed on its own, so it gets its own copy of the
# compiled artefacts it reads. The drift gate covers this folder too.
APP_GENERATED_RELPATH = Path("apps") / "barista-cockpit" / "generated"
CATALOG_PLACEHOLDER = "${catalog}"
DEFAULT_CATALOG = "workspace"
GOVERNANCE_SCHEMA = "governance_coffee"
MASK_FUNCTION = "mask_pii_email"
PII_READERS_GROUP = "kowhai_pii_readers"


@dataclass(frozen=True)
class TableSpec:
    """Maps a LinkML class onto a governed Unity Catalog table."""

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

    filename: str
    contract_id: str
    name: str
    table: TableSpec
    purpose: str
    freshness_minutes: int


WEATHER = TableSpec("WeatherObservation", "silver_coffee", "silver_weather_hourly")
ORDERS = TableSpec("CafeOrder", "silver_coffee", "silver_orders")
FRIDGE = TableSpec("FridgeTelemetry", "silver_coffee", "silver_fridge_telemetry")
LOYALTY = TableSpec(
    "LoyaltyMember",
    "silver_coffee",
    "silver_loyalty_members",
    masked_siblings=("silver_loyalty_members_history",),
)
DAILY_SALES = TableSpec(
    "DailyStoreWeatherSales",
    "gold_coffee",
    "gold_daily_store_weather_sales",
    object_type="materialized_view",
    primary_key=("sales_date", "store_id"),
)

TABLE_SPECS: tuple[TableSpec, ...] = (WEATHER, ORDERS, FRIDGE, LOYALTY, DAILY_SALES)

CONTRACT_SPECS: tuple[ContractSpec, ...] = (
    ContractSpec(
        filename="silver_orders.odcs.yaml",
        contract_id="kowhai-silver-orders",
        name="Kōwhai Silver POS Orders",
        table=ORDERS,
        purpose=(
            "Governed café POS order lines curated in Silver; every row passes the LinkML "
            "store code, menu category, price and status rules."
        ),
        freshness_minutes=15,
    ),
    ContractSpec(
        filename="silver_fridge_telemetry.odcs.yaml",
        contract_id="kowhai-silver-fridge-telemetry",
        name="Kōwhai Silver Milk Fridge Telemetry",
        table=FRIDGE,
        purpose=(
            "Governed milk fridge IoT telemetry curated in Silver within physical sensor "
            "bounds. Readings above 5.0C are valid data and surface as Gold cold-chain "
            "alerts, not contract violations."
        ),
        freshness_minutes=5,
    ),
    ContractSpec(
        filename="silver_loyalty_members.odcs.yaml",
        contract_id="kowhai-silver-loyalty-members",
        name="Kōwhai Silver Loyalty Members (SCD1, PII masked)",
        table=LOYALTY,
        purpose=(
            "Current-state Kōwhai Rewards members reconciled from CDC with AUTO CDC (SCD1); "
            "customer_email is PII and masked by a Unity Catalog column mask."
        ),
        freshness_minutes=30,
    ),
    ContractSpec(
        filename="gold_daily_store_weather_sales.odcs.yaml",
        contract_id="kowhai-gold-daily-store-weather-sales",
        name="Kōwhai Gold Daily Store Weather Sales",
        table=DAILY_SALES,
        purpose=(
            "Curated Gold daily store sales joined with that day's weather; consumed by "
            "Metric Views, Genie and the café ops app."
        ),
        freshness_minutes=60,
    ),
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
# Unity Catalog Metric Views (YAML spec v1.1, verified on Databricks Serverless)
# ---------------------------------------------------------------------------

METRIC_VIEWS: tuple[dict[str, Any], ...] = (
    {
        "name": "mv_daily_cafe_kpis",
        "schema": "gold_coffee",
        "spec": {
            "version": "1.1",
            "source": f"{CATALOG_PLACEHOLDER}.gold_coffee.gold_daily_store_weather_sales",
            "comment": "Daily café sales, refunds and iced-drink share versus local weather.",
            "dimensions": [
                {
                    "name": "sales_date",
                    "expr": "sales_date",
                    "comment": "Calendar sales date (UTC).",
                    "synonyms": ["day", "trading date"],
                },
                {
                    "name": "store_id",
                    "expr": "store_id",
                    "comment": "Kōwhai store code (KC-<city>-<nn>).",
                    "synonyms": ["store", "cafe", "branch"],
                },
                {
                    "name": "city",
                    "expr": "city",
                    "comment": "Store city (Auckland, Wellington, Christchurch, Queenstown).",
                    "synonyms": ["location", "region"],
                },
                {
                    "name": "weather_band",
                    "expr": (
                        "CASE WHEN avg_temp_c IS NULL THEN 'UNKNOWN' "
                        "WHEN avg_temp_c >= 20 THEN 'WARM' "
                        "WHEN avg_temp_c >= 12 THEN 'MILD' ELSE 'COLD' END"
                    ),
                    "comment": "Daily temperature band: WARM (>=20C), MILD (12-20C), COLD (<12C).",
                    "synonyms": ["temperature band", "weather"],
                },
                {
                    "name": "is_wet_day",
                    "expr": "COALESCE(total_precip_mm, 0) >= 1.0",
                    "comment": "True when the day recorded at least 1 mm of rain.",
                    "synonyms": ["rainy day", "wet weather"],
                },
            ],
            "measures": [
                {
                    "name": "total_net_revenue_nzd",
                    "expr": "SUM(net_revenue_nzd)",
                    "comment": "Net revenue in NZD from PAID order lines.",
                    "synonyms": ["revenue", "sales", "takings"],
                },
                {
                    "name": "total_paid_orders",
                    "expr": "SUM(paid_order_count)",
                    "comment": "Number of PAID order lines.",
                    "synonyms": ["orders", "paid orders"],
                },
                {
                    "name": "total_voided_or_refunded",
                    "expr": "SUM(voided_or_refunded_count)",
                    "comment": "Number of VOIDED or REFUNDED order lines.",
                    "synonyms": ["refunds", "voids"],
                },
                {
                    "name": "void_refund_rate_pct",
                    "expr": (
                        "100.0 * SUM(voided_or_refunded_count) / "
                        "NULLIF(SUM(paid_order_count) + SUM(voided_or_refunded_count), 0)"
                    ),
                    "comment": "Share of order lines that were voided or refunded (percent).",
                    "synonyms": ["refund rate", "void rate"],
                },
                {
                    "name": "avg_iced_drink_share_pct",
                    "expr": "AVG(iced_drink_share_pct)",
                    "comment": "Average daily share of PAID units that were iced coffee.",
                    "synonyms": ["iced share", "iced coffee mix"],
                },
                {
                    "name": "avg_daily_temp_c",
                    "expr": "AVG(avg_temp_c)",
                    "comment": "Average air temperature in degrees Celsius.",
                    "synonyms": ["temperature", "average temperature"],
                },
                {
                    "name": "total_rainfall_mm",
                    "expr": "SUM(total_precip_mm)",
                    "comment": "Total rainfall in millimetres.",
                    "synonyms": ["rainfall", "precipitation"],
                },
            ],
        },
    },
    {
        "name": "mv_fridge_health_kpis",
        "schema": "gold_coffee",
        "spec": {
            "version": "1.1",
            "source": f"{CATALOG_PLACEHOLDER}.gold_coffee.gold_fridge_cold_chain_alerts",
            "comment": "Milk fridge cold-chain health: alert rates, temperatures and battery.",
            "dimensions": [
                {
                    "name": "reading_date",
                    "expr": "reading_date",
                    "comment": "Calendar date of the telemetry reading (UTC).",
                    "synonyms": ["day"],
                },
                {
                    "name": "store_id",
                    "expr": "store_id",
                    "comment": "Kōwhai store code (KC-<city>-<nn>).",
                    "synonyms": ["store", "cafe"],
                },
                {
                    "name": "fridge_id",
                    "expr": "fridge_id",
                    "comment": "Fridge identifier within the store (FRIDGE-<nn>).",
                    "synonyms": ["fridge", "chiller"],
                },
                {
                    "name": "cold_chain_status",
                    "expr": "cold_chain_status",
                    "comment": "COLD_CHAIN_ALERT when milk_temp_c > 5.0C, otherwise NORMAL.",
                    "synonyms": ["alert status", "fridge status"],
                },
            ],
            "measures": [
                {
                    "name": "reading_count",
                    "expr": "COUNT(*)",
                    "comment": "Number of fridge telemetry readings.",
                    "synonyms": ["readings"],
                },
                {
                    "name": "cold_chain_alert_count",
                    "expr": "SUM(cold_chain_alert_flag)",
                    "comment": "Readings where milk was warmer than 5.0C.",
                    "synonyms": ["alerts", "cold chain breaches"],
                },
                {
                    "name": "cold_chain_alert_rate_pct",
                    "expr": "100.0 * SUM(cold_chain_alert_flag) / NULLIF(COUNT(*), 0)",
                    "comment": "Percentage of readings in COLD_CHAIN_ALERT.",
                    "synonyms": ["alert rate", "breach rate"],
                },
                {
                    "name": "avg_milk_temp_c",
                    "expr": "AVG(milk_temp_c)",
                    "comment": "Average milk probe temperature in degrees Celsius.",
                    "synonyms": ["milk temperature"],
                },
                {
                    "name": "max_milk_temp_c",
                    "expr": "MAX(milk_temp_c)",
                    "comment": "Warmest milk probe temperature in degrees Celsius.",
                    "synonyms": ["peak milk temperature"],
                },
                {
                    "name": "avg_door_open_seconds",
                    "expr": "AVG(door_open_seconds)",
                    "comment": "Average seconds the fridge door was open per reading.",
                    "synonyms": ["door open time"],
                },
                {
                    "name": "min_battery_pct",
                    "expr": "MIN(battery_pct)",
                    "comment": "Lowest sensor battery percentage observed.",
                    "synonyms": ["battery level"],
                },
            ],
        },
    },
)


# ---------------------------------------------------------------------------
# LinkML slot introspection
# ---------------------------------------------------------------------------


def _annotations(element: Any) -> dict[str, str]:
    ann = getattr(element, "annotations", None)
    if not ann:
        return {}
    return {str(k): str(getattr(v, "value", v)) for k, v in ann._items()}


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
    }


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
                "action": "drop",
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


def build_ldp_expectations(sv: SchemaView) -> dict[str, Any]:
    """Build the Lakeflow expectations registry keyed by ``schema.table``."""
    registry: dict[str, Any] = {}
    for table in TABLE_SPECS:
        columns: dict[str, str] = {}
        comments: dict[str, str] = {}
        rules: list[dict[str, Any]] = []
        for slot in sv.class_induced_slots(table.class_name):
            meta = resolve_slot_meta(sv, slot)
            columns[slot.name] = meta["physical_type"]
            comments[slot.name] = _slot_description(slot)
            rules.extend(build_slot_rules(table, slot, meta))
        registry[table.fqn] = {
            "schema": table.schema_name,
            "table": table.table_name,
            "class_name": table.class_name,
            "table_comment": _class_description(sv, table),
            "primary_key": primary_key_columns(sv, table),
            "columns": columns,
            "column_comments": comments,
            "rules": rules,
        }
    return registry


def build_odcs_contract(sv: SchemaView, spec: ContractSpec) -> dict[str, Any]:
    """Build an ODCS v3.1.0 data contract for one governed table."""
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

        for rule in build_slot_rules(table, slot, meta):
            quality.append(
                {
                    "name": f"{table.table_name}_{rule['name']}",
                    "type": "sql",
                    "description": rule["description"],
                    "dimension": rule["dimension"],
                    "query": (
                        f"SELECT COUNT(*) FROM {table.table_name} WHERE NOT ({rule['sql']})"
                    ),
                    "mustBe": 0,
                    "severity": "error",
                }
            )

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
        "version": "1.0.0",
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
                "description": "Maximum end-to-end freshness from landing to this table.",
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


def build_uc_governance_sql(sv: SchemaView) -> str:
    """Render parameterised UC governance DDL: masks, comments and Metric Views."""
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

    for table in TABLE_SPECS:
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

    for table in TABLE_SPECS:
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
    for mv in METRIC_VIEWS:
        body = yaml.safe_dump(mv["spec"], sort_keys=False, allow_unicode=True, width=1000)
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


def _assert_naive_split_safe(sql: str) -> None:
    naive = [s for s in sql.split(";") if s.strip()]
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
    schema_path = root / ENTERPRISE_SCHEMA_RELPATH
    if not schema_path.is_file():
        raise FileNotFoundError(f"LinkML enterprise schema not found: {schema_path}")
    generated_dir = root / "generated"
    contracts_dir = root / "contracts" / "odcs"
    sv = SchemaView(str(schema_path))
    outputs: dict[str, Path] = {}

    pydantic_code = _normalize_paths(PydanticGenerator(str(schema_path)).serialize(), root)
    outputs["pydantic"] = _write(generated_dir / "pydantic_models.py", pydantic_code)

    json_schema = _normalize_paths(JsonSchemaGenerator(str(schema_path)).serialize(), root)
    outputs["json_schema"] = _write(
        generated_dir / "json_schema.json", json_schema.rstrip("\n") + "\n"
    )

    expectations_json = json.dumps(build_ldp_expectations(sv), indent=2, ensure_ascii=False) + "\n"
    outputs["ldp_expectations"] = _write(generated_dir / "ldp_expectations.json", expectations_json)
    outputs["app_ldp_expectations"] = _write(
        root / APP_GENERATED_RELPATH / "ldp_expectations.json", expectations_json
    )

    outputs["uc_governance"] = _write(
        generated_dir / "uc_governance.sql", build_uc_governance_sql(sv)
    )

    for spec in CONTRACT_SPECS:
        doc = build_odcs_contract(sv, spec)
        outputs[spec.contract_id] = _write(
            contracts_dir / spec.filename,
            yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=100),
        )

    for path in outputs.values():
        text = path.read_text(encoding="utf-8")
        if str(root) in text:
            raise RuntimeError(f"Absolute repo path leaked into generated file: {path}")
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
