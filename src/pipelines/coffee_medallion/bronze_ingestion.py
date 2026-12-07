"""Bronze: Auto Loader ingestion of raw JSONL landed in the bronze_coffee.raw_landing volume."""

from __future__ import annotations

from pyspark import pipelines as dp
from pyspark.sql import DataFrame
from pyspark.sql import functions as F


def _catalog() -> str:
    return spark.conf.get("kowhai.catalog", "workspace")  # noqa: F821


def _read_landing(source: str) -> DataFrame:
    """Stream JSONL from /Volumes/<catalog>/bronze_coffee/raw_landing/<source>."""
    path = f"/Volumes/{_catalog()}/bronze_coffee/raw_landing/{source}"
    return (
        spark.readStream.format("cloudFiles")  # noqa: F821
        .option("cloudFiles.format", "json")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("cloudFiles.schemaEvolutionMode", "rescue")
        .load(path)
        .withColumn("_ingested_at", F.current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name="bronze_coffee.bronze_weather_hourly",
    comment="Raw hourly weather observations landed as JSONL (Auto Loader).",
)
def bronze_weather_hourly() -> DataFrame:
    return _read_landing("weather")


@dp.table(
    name="bronze_coffee.bronze_pos_orders",
    comment="Raw café POS order lines landed as JSONL (Auto Loader).",
)
def bronze_pos_orders() -> DataFrame:
    return _read_landing("pos_orders")


@dp.table(
    name="bronze_coffee.bronze_fridge_telemetry",
    comment="Raw milk fridge IoT telemetry landed as JSONL (Auto Loader).",
)
def bronze_fridge_telemetry() -> DataFrame:
    return _read_landing("fridge_telemetry")


@dp.table(
    name="bronze_coffee.bronze_loyalty_cdc",
    comment="Raw Kōwhai Rewards loyalty CDC events (INSERT/UPDATE/DELETE) landed as JSONL.",
)
def bronze_loyalty_cdc() -> DataFrame:
    return _read_landing("loyalty_cdc")
