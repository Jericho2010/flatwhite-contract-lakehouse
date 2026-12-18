"""Silver: LinkML-governed tables, quarantine side tables and AUTO CDC loyalty SCD1/SCD2.

Every rule comes from generated/ldp_expectations.json (compiled from LinkML), and every
column is ``try_cast`` to the Delta type declared in the ODCS contract. ``drop`` rules reject
a row (and the quarantine table keeps it with the rule names). ``warn`` rules keep the row
and only count the violation in the pipeline's expectation metrics.
"""

from __future__ import annotations

from pyspark import pipelines as dp
from pyspark.sql import DataFrame
from pyspark.sql import functions as F

try:
    from pipelines.coffee_medallion.expectations_loader import (
        allow_deletes,
        build_quarantine_filter,
        build_typed_select_exprs,
        build_violation_reason_expr,
        load_table_spec,
        rules_by_action,
    )
except ImportError:  # pipeline source files deployed side by side
    from expectations_loader import (  # type: ignore[no-redef]
        allow_deletes,
        build_quarantine_filter,
        build_typed_select_exprs,
        build_violation_reason_expr,
        load_table_spec,
        rules_by_action,
    )


def _catalog() -> str:
    return spark.conf.get("kowhai.catalog", "workspace")  # noqa: F821


def _rules(spec: dict) -> dict[str, str]:
    """Rules that drop (and quarantine) a row."""
    return rules_by_action(spec, "drop")


def _warn_rules(spec: dict) -> dict[str, str]:
    """Rules that keep the row and only count the violation (LinkML ``on_violation: warn``)."""
    return rules_by_action(spec, "warn")


def _expect_warn(rules: dict[str, str]):
    """``dp.expect_all`` for warn rules; a no-op decorator when a table has none."""
    return dp.expect_all(rules) if rules else (lambda fn: fn)


_WEATHER = load_table_spec("silver_coffee.silver_weather_hourly")
_ORDERS = load_table_spec("silver_coffee.silver_orders")
_FRIDGE = load_table_spec("silver_coffee.silver_fridge_telemetry")
_LOYALTY = load_table_spec("silver_coffee.silver_loyalty_members")

_WEATHER_RULES = _rules(_WEATHER)
_ORDER_RULES = _rules(_ORDERS)
_FRIDGE_RULES = _rules(_FRIDGE)
_LOYALTY_RULES = allow_deletes(_rules(_LOYALTY))

_WEATHER_WARN = _warn_rules(_WEATHER)
_ORDER_WARN = _warn_rules(_ORDERS)
_FRIDGE_WARN = _warn_rules(_FRIDGE)
_LOYALTY_WARN = allow_deletes(_warn_rules(_LOYALTY))


def _bronze(table: str) -> DataFrame:
    return spark.readStream.table(f"{_catalog()}.bronze_coffee.{table}")  # noqa: F821


def _typed(bronze_table: str, spec: dict) -> DataFrame:
    return _bronze(bronze_table).selectExpr(*build_typed_select_exprs(spec["columns"]))


def _quarantine(bronze_table: str, spec: dict, rules: dict[str, str]) -> DataFrame:
    return (
        _bronze(bronze_table)
        .selectExpr(
            *build_typed_select_exprs(spec["columns"]),
            "to_json(struct(*)) AS raw_record",
        )
        .filter(F.expr(build_quarantine_filter(rules)))
        .withColumn("quarantine_reason", F.expr(build_violation_reason_expr(rules)))
        .withColumn("quarantined_at", F.current_timestamp())
    )


# ---------------------------------------------------------------------------
# Weather (+ quarantine)
# ---------------------------------------------------------------------------


@dp.table(name="silver_coffee.silver_weather_hourly", comment=_WEATHER["table_comment"])
@dp.expect_all_or_drop(_WEATHER_RULES)
@_expect_warn(_WEATHER_WARN)
def silver_weather_hourly() -> DataFrame:
    return _typed("bronze_weather_hourly", _WEATHER)


@dp.table(
    name="silver_coffee.quarantine_weather_hourly",
    comment="Weather observations rejected by LinkML/ODCS rules, with the violated rule names.",
)
def quarantine_weather_hourly() -> DataFrame:
    return _quarantine("bronze_weather_hourly", _WEATHER, _WEATHER_RULES)


# ---------------------------------------------------------------------------
# POS orders (+ quarantine)
# ---------------------------------------------------------------------------


@dp.table(name="silver_coffee.silver_orders", comment=_ORDERS["table_comment"])
@dp.expect_all_or_drop(_ORDER_RULES)
@_expect_warn(_ORDER_WARN)
def silver_orders() -> DataFrame:
    return _typed("bronze_pos_orders", _ORDERS)


@dp.table(
    name="silver_coffee.quarantine_orders",
    comment="POS order lines rejected by LinkML/ODCS rules, with the violated rule names.",
)
def quarantine_orders() -> DataFrame:
    return _quarantine("bronze_pos_orders", _ORDERS, _ORDER_RULES)


# ---------------------------------------------------------------------------
# Fridge telemetry (+ quarantine). Warm milk (above the cold-chain threshold) is NOT a
# violation: it is valid data that Gold turns into an alert.
# ---------------------------------------------------------------------------


@dp.table(name="silver_coffee.silver_fridge_telemetry", comment=_FRIDGE["table_comment"])
@dp.expect_all_or_drop(_FRIDGE_RULES)
@_expect_warn(_FRIDGE_WARN)
def silver_fridge_telemetry() -> DataFrame:
    return _typed("bronze_fridge_telemetry", _FRIDGE)


@dp.table(
    name="silver_coffee.quarantine_fridge_telemetry",
    comment="Fridge readings outside physical sensor bounds (e.g. -99C probe faults).",
)
def quarantine_fridge_telemetry() -> DataFrame:
    return _quarantine("bronze_fridge_telemetry", _FRIDGE, _FRIDGE_RULES)


# ---------------------------------------------------------------------------
# Loyalty CDC -> AUTO CDC SCD1 (current) and SCD2 (history)
# ---------------------------------------------------------------------------


@dp.table(
    name="silver_coffee.stg_loyalty_cdc",
    comment="Contract-checked, typed loyalty CDC events feeding AUTO CDC.",
)
@dp.expect_all_or_drop(_LOYALTY_RULES)
@_expect_warn(_LOYALTY_WARN)
def stg_loyalty_cdc() -> DataFrame:
    raw = _bronze("bronze_loyalty_cdc")
    rescued = "_rescued_data" if "_rescued_data" in raw.columns else "CAST(NULL AS STRING)"
    return raw.selectExpr(
        *build_typed_select_exprs(_LOYALTY["columns"]),
        "upper(cdc_op) AS cdc_op",
        f"{rescued} AS _rescued_data",
        "_ingested_at",
    )


_CDC_KWARGS = {
    "source": "silver_coffee.stg_loyalty_cdc",
    "keys": ["member_id"],
    "sequence_by": F.col("sequence_ts"),
    "apply_as_deletes": F.expr("cdc_op = 'DELETE'"),
    "except_column_list": ["cdc_op", "_rescued_data", "_ingested_at"],
}

dp.create_streaming_table(
    name="silver_coffee.silver_loyalty_members",
    comment=_LOYALTY["table_comment"],
)
dp.create_auto_cdc_flow(
    target="silver_coffee.silver_loyalty_members", stored_as_scd_type=1, **_CDC_KWARGS
)

dp.create_streaming_table(
    name="silver_coffee.silver_loyalty_members_history",
    comment="SCD Type 2 history of Kōwhai Rewards member changes (__START_AT/__END_AT).",
)
dp.create_auto_cdc_flow(
    target="silver_coffee.silver_loyalty_members_history", stored_as_scd_type=2, **_CDC_KWARGS
)
