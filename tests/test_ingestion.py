from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from kowhai_lakehouse.ingestion import generate_and_land_all


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_offline_landing_is_repeatable_and_keeps_teaching_records(tmp_path: Path) -> None:
    first = generate_and_land_all(
        tmp_path / "first", seed=42, fetch_live_weather=False
    )
    second = generate_and_land_all(
        tmp_path / "second", seed=42, fetch_live_weather=False
    )

    first_counts = {
        source: first[source]["rows"]
        for source in ("weather", "pos_orders", "fridge_telemetry", "loyalty_cdc")
    }
    second_counts = {
        source: second[source]["rows"]
        for source in ("weather", "pos_orders", "fridge_telemetry", "loyalty_cdc")
    }
    assert first_counts == second_counts == {
        "weather": 384,
        "pos_orders": 120,
        "fridge_telemetry": 80,
        "loyalty_cdc": 35,
    }

    first_landing = Path(first["output_dir"])
    weather = _read_jsonl(first_landing / "weather" / "weather_hourly.jsonl")
    pos = _read_jsonl(first_landing / "pos_orders" / "orders.jsonl")
    fridge = _read_jsonl(first_landing / "fridge_telemetry" / "readings.jsonl")
    loyalty = _read_jsonl(first_landing / "loyalty_cdc" / "events.jsonl")

    assert {row["store_id"] for row in weather} == {
        "KC-AKL-01",
        "KC-WLG-01",
        "KC-CHC-01",
        "KC-ZQN-01",
    }

    pos_by_id = {row["order_id"]: row for row in pos}
    assert pos_by_id["ORD-BAD-001"]["order_total_nzd"] == -45.0
    assert pos_by_id["ORD-BAD-002"]["store_id"] == "POPUP_99"
    assert pos_by_id["ORD-BAD-003"]["quantity"] == 999

    fridge_by_id = {row["reading_id"]: row for row in fridge}
    assert fridge_by_id["FRG-BAD-001"]["milk_temp_c"] == -99.9
    assert fridge_by_id["FRG-ALERT-001"]["milk_temp_c"] == 9.4

    assert any(event["cdc_op"] == "DELETE" for event in loyalty)
    sequence_times = [event["sequence_ts"] for event in loyalty]
    assert any(
        current < previous
        for previous, current in zip(sequence_times, sequence_times[1:], strict=False)
    )
    assert first["loyalty_cdc"]["out_of_order_updates"] is True
