"""Gold: daily store weather/sales mart and fridge cold-chain alert mart."""

from __future__ import annotations

from pyspark import pipelines as dp
from pyspark.sql import DataFrame
from pyspark.sql import functions as F

try:
    from pipelines.coffee_medallion.expectations_loader import load_table_spec
except ImportError:  # pipeline source files deployed side by side
    from expectations_loader import load_table_spec  # type: ignore[no-redef]

# Business constant from the LinkML model (kowhai_common.yaml annotations), not hardcoded here.
COLD_CHAIN_THRESHOLD_C = float(
    load_table_spec("gold_coffee.gold_daily_store_weather_sales")["constants"][
        "cold_chain_threshold_c"
    ]
)

_CITY_BY_CODE = {"AKL": "Auckland", "WLG": "Wellington", "CHC": "Christchurch", "ZQN": "Queenstown"}


def _catalog() -> str:
    return spark.conf.get("kowhai.catalog", "workspace")  # noqa: F821


def _silver(table: str) -> DataFrame:
    return spark.read.table(f"{_catalog()}.silver_coffee.{table}")  # noqa: F821


def _city_from_store(col: str = "store_id") -> F.Column:
    code = F.regexp_extract(F.col(col), r"^KC-([A-Z]{3})-", 1)
    expr = F.lit(None).cast("string")
    for key, city in _CITY_BY_CODE.items():
        expr = F.when(code == key, F.lit(city)).otherwise(expr)
    return expr


@dp.materialized_view(
    name="gold_coffee.gold_daily_store_weather_sales",
    comment=load_table_spec("gold_coffee.gold_daily_store_weather_sales")["table_comment"],
)
def gold_daily_store_weather_sales() -> DataFrame:
    orders = _silver("silver_orders").withColumn("sales_date", F.to_date("ordered_at"))
    weather = _silver("silver_weather_hourly").withColumn("sales_date", F.to_date("observed_at"))

    is_paid = F.col("order_status") == "PAID"
    daily_orders = orders.groupBy("store_id", "sales_date").agg(
        F.sum(F.when(is_paid, 1).otherwise(0)).alias("paid_order_count"),
        F.sum(F.when(~is_paid, 1).otherwise(0)).alias("voided_or_refunded_count"),
        F.sum(F.when(is_paid, F.col("order_total_nzd")).otherwise(0.0)).alias("net_revenue_nzd"),
        F.sum(F.when(is_paid, F.col("quantity")).otherwise(0)).alias("_paid_units"),
        F.sum(
            F.when(
                is_paid & (F.col("drink_category") == "ICED_COFFEE"), F.col("quantity")
            ).otherwise(0)
        ).alias("_iced_units"),
    )
    daily_weather = weather.groupBy("store_id", "sales_date").agg(
        F.first("city", ignorenulls=True).alias("weather_city"),
        F.avg("temperature_c").alias("avg_temp_c"),
        F.sum("precipitation_mm").alias("total_precip_mm"),
    )

    joined = daily_orders.join(daily_weather, on=["store_id", "sales_date"], how="left")
    return joined.select(
        F.col("sales_date").cast("date").alias("sales_date"),
        F.col("store_id"),
        F.coalesce(F.col("weather_city"), _city_from_store()).alias("city"),
        F.round("avg_temp_c", 2).cast("double").alias("avg_temp_c"),
        F.round("total_precip_mm", 2).cast("double").alias("total_precip_mm"),
        F.col("paid_order_count").cast("bigint").alias("paid_order_count"),
        F.col("voided_or_refunded_count").cast("bigint").alias("voided_or_refunded_count"),
        F.round("net_revenue_nzd", 2).cast("double").alias("net_revenue_nzd"),
        F.when(
            F.col("_paid_units") > 0,
            F.round(100.0 * F.col("_iced_units") / F.col("_paid_units"), 2),
        )
        .cast("double")
        .alias("iced_drink_share_pct"),
    )


@dp.materialized_view(
    name="gold_coffee.gold_fridge_cold_chain_alerts",
    comment=(
        f"Fridge telemetry classified as COLD_CHAIN_ALERT (milk_temp_c > "
        f"{COLD_CHAIN_THRESHOLD_C}C) or NORMAL. "
        "Warm milk is valid data and a business alert, not a contract violation."
    ),
)
def gold_fridge_cold_chain_alerts() -> DataFrame:
    is_alert = F.col("milk_temp_c") > F.lit(COLD_CHAIN_THRESHOLD_C)
    return _silver("silver_fridge_telemetry").select(
        F.col("reading_id"),
        F.col("store_id"),
        F.col("fridge_id"),
        F.col("recorded_at"),
        F.to_date("recorded_at").alias("reading_date"),
        F.col("milk_temp_c"),
        F.col("door_open_seconds"),
        F.col("battery_pct"),
        F.when(is_alert, F.lit("COLD_CHAIN_ALERT"))
        .otherwise(F.lit("NORMAL"))
        .alias("cold_chain_status"),
        F.when(is_alert, F.lit(1)).otherwise(F.lit(0)).cast("int").alias("cold_chain_alert_flag"),
    )
