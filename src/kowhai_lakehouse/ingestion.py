"""Kōwhai Coffee Co. landing-zone generator: live Open-Meteo + synthetic cafe feeds.

Produces JSONL under a UC Volume (or local) landing directory for:
  - weather/weather_hourly.jsonl       (Open-Meteo live, with deterministic fallback)
  - pos_orders/orders.jsonl            (~120 rows + 3 LinkML poison pills)
  - fridge_telemetry/readings.jsonl    (~80 rows + 2 teaching records)
  - loyalty_cdc/events.jsonl           (~35 CDC events across ~18 members)

CLI entrypoint: ``kowhai-ingest`` (see pyproject.toml [project.scripts]).
"""

from __future__ import annotations

import argparse
import json
import random
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

NZ_TZ_NAME = "Pacific/Auckland"
OPEN_METEO_BASE = "https://api.open-meteo.com/v1/forecast"
HTTP_TIMEOUT_S = 8

CAFES: tuple[dict[str, Any], ...] = (
    {
        "store_id": "KC-AKL-01",
        "city": "Auckland",
        "lat": -36.8485,
        "lon": 174.7633,
    },
    {
        "store_id": "KC-WLG-01",
        "city": "Wellington",
        "lat": -41.2865,
        "lon": 174.7762,
    },
    {
        "store_id": "KC-CHC-01",
        "city": "Christchurch",
        "lat": -43.5321,
        "lon": 172.6362,
    },
    {
        "store_id": "KC-ZQN-01",
        "city": "Queenstown",
        "lat": -45.0312,
        "lon": 168.6626,
    },
)

DRINK_MENU: dict[str, tuple[tuple[str, float], ...]] = {
    "HOT_ESPRESSO": (
        ("Flat White", 5.5),
        ("Long Black", 4.5),
        ("Cappuccino", 5.0),
        ("Piccolo", 4.0),
    ),
    "ICED_COFFEE": (
        ("Iced Latte", 6.5),
        ("Cold Brew", 6.0),
        ("Iced Mocha", 7.0),
        ("Affogato", 7.5),
    ),
    "TEA_MATCHA": (
        ("Matcha Latte", 6.5),
        ("English Breakfast", 4.0),
        ("Earl Grey", 4.0),
        ("Chai Latte", 5.5),
    ),
    "BAKERY": (
        ("Almond Croissant", 5.5),
        ("Anzac Biscuit", 3.5),
        ("Banana Bread", 4.5),
        ("Cheese Scone", 4.0),
    ),
}

ORDER_STATUSES = ("PAID", "REFUNDED", "VOIDED")
TIERS = ("BRONZE", "SILVER", "GOLD")
FIRST_NAMES = (
    "Aroha",
    "Wiremu",
    "Mia",
    "Jack",
    "Hine",
    "Oliver",
    "Tane",
    "Sophie",
    "Kaia",
    "Liam",
    "Mere",
    "Noah",
    "Anika",
    "Leo",
    "Ripeka",
    "Finn",
    "Kiri",
    "George",
)
LAST_NAMES = (
    "Ngata",
    "Smith",
    "Patel",
    "Williams",
    "Chen",
    "Brown",
    "Singh",
    "Taylor",
    "Wilson",
    "Kumar",
    "Anderson",
    "Lee",
)


def _iso(dt: datetime) -> str:
    """Format datetime as ISO-8601 with timezone offset."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.isoformat(timespec="seconds")


def _parse_iso(value: str) -> datetime:
    """Parse an ISO-8601 timestamp (including ``+13:00`` NZ offsets)."""
    return datetime.fromisoformat(value)


def _cafe_event_base(
    weather_rows: list[dict[str, Any]] | None,
    *,
    hour: int = 7,
    minute: int = 0,
) -> datetime:
    """Anchor synthetic cafe feeds to the live weather window when present.

    Open-Meteo returns the last few local days; POS / fridge / loyalty must share
    those ``sales_date`` values so Gold weather×sales joins are non-null.
    Falls back to the deterministic March 2026 demo window used by offline weather.
    """
    fallback = datetime(2026, 3, 15, hour, minute, tzinfo=timezone(timedelta(hours=13)))
    if not weather_rows:
        return fallback
    parsed: list[datetime] = []
    for row in weather_rows:
        raw = row.get("observed_at")
        if not raw:
            continue
        try:
            parsed.append(_parse_iso(str(raw)))
        except ValueError:
            continue
    if not parsed:
        return fallback
    earliest = min(parsed)
    if earliest.tzinfo is None:
        earliest = earliest.replace(tzinfo=timezone(timedelta(hours=13)))
    return earliest.replace(hour=hour, minute=minute, second=0, microsecond=0)


def _weather_span_minutes(weather_rows: list[dict[str, Any]] | None) -> int:
    """Randomize cafe event times across the available weather window."""
    if not weather_rows:
        return 3 * 24 * 60
    parsed: list[datetime] = []
    for row in weather_rows:
        raw = row.get("observed_at")
        if not raw:
            continue
        try:
            parsed.append(_parse_iso(str(raw)))
        except ValueError:
            continue
    if len(parsed) < 2:
        return 3 * 24 * 60
    span = int((max(parsed) - min(parsed)).total_seconds() // 60)
    return max(span, 12 * 60)


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(rec, separators=(",", ":"), ensure_ascii=False) for rec in records]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Open-Meteo live weather (+ deterministic offline fallback)
# ---------------------------------------------------------------------------


def _fallback_hourly_series(
    cafe: dict[str, Any],
    *,
    hours: int = 96,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Deterministic offline snapshot approximating Open-Meteo hourly fields."""
    rng = random.Random(seed + hash(cafe["store_id"]) % 10_000)
    # Anchor to a fixed NZ morning so CI / offline demos are reproducible.
    base = datetime(2026, 3, 15, 0, 0, tzinfo=timezone(timedelta(hours=13)))
    # City climate bias (°C) — Auckland warmer, Queenstown cooler.
    bias = {
        "KC-AKL-01": 18.0,
        "KC-WLG-01": 14.5,
        "KC-CHC-01": 13.0,
        "KC-ZQN-01": 11.0,
    }[cafe["store_id"]]
    rows: list[dict[str, Any]] = []
    for h in range(hours):
        observed_at = base + timedelta(hours=h)
        diurnal = 4.5 * ((h % 24) - 12) / 12.0
        temperature_c = round(bias + diurnal + rng.uniform(-1.2, 1.2), 1)
        precip = round(max(0.0, rng.gauss(-0.2, 0.8)), 1)
        weather_code = 0 if precip < 0.2 else (61 if precip < 1.5 else 63)
        rows.append(
            {
                "observation_id": f"WX-{cafe['store_id']}-{observed_at.strftime('%Y%m%d%H')}",
                "store_id": cafe["store_id"],
                "city": cafe["city"],
                "observed_at": _iso(observed_at),
                "temperature_c": temperature_c,
                "precipitation_mm": precip,
                "weather_code": weather_code,
                "source_system": "open_meteo_fallback",
            }
        )
    return rows


def _fetch_open_meteo_hourly(cafe: dict[str, Any]) -> list[dict[str, Any]]:
    """Fetch live hourly weather from Open-Meteo (stdlib urllib, 8s timeout)."""
    params = urllib.parse.urlencode(
        {
            "latitude": cafe["lat"],
            "longitude": cafe["lon"],
            "hourly": "temperature_2m,precipitation,weather_code",
            "past_days": 3,
            "forecast_days": 1,
            "timezone": NZ_TZ_NAME,
        }
    )
    url = f"{OPEN_METEO_BASE}?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "kowhai-contract-lakehouse/0.1"})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    temps = hourly.get("temperature_2m") or []
    precips = hourly.get("precipitation") or []
    codes = hourly.get("weather_code") or []

    rows: list[dict[str, Any]] = []
    for idx, ts in enumerate(times):
        # Open-Meteo returns local-time strings without offset; tag as NZ wall time.
        observed_at = f"{ts}:00+13:00" if "T" in ts and "+" not in ts and "Z" not in ts else ts
        temp = temps[idx] if idx < len(temps) else None
        precip = precips[idx] if idx < len(precips) else None
        code = codes[idx] if idx < len(codes) else None
        if temp is None:
            continue
        stamp = ts.replace("-", "").replace(":", "").replace("T", "")[:10]
        rows.append(
            {
                "observation_id": f"WX-{cafe['store_id']}-{stamp}",
                "store_id": cafe["store_id"],
                "city": cafe["city"],
                "observed_at": observed_at,
                "temperature_c": float(temp),
                "precipitation_mm": float(precip or 0.0),
                "weather_code": int(code or 0),
                "source_system": "open_meteo_live",
            }
        )
    if not rows:
        raise RuntimeError(f"Open-Meteo returned no hourly rows for {cafe['store_id']}")
    return rows


def generate_weather(
    output_dir: Path,
    *,
    seed: int = 42,
    fetch_live: bool = True,
) -> dict[str, Any]:
    """Land hourly weather JSONL for all four Kōwhai cafes."""
    all_rows: list[dict[str, Any]] = []
    sources: dict[str, str] = {}
    for cafe in CAFES:
        if fetch_live:
            try:
                rows = _fetch_open_meteo_hourly(cafe)
                sources[cafe["store_id"]] = "open_meteo_live"
            except (
                urllib.error.URLError,
                TimeoutError,
                json.JSONDecodeError,
                RuntimeError,
                OSError,
            ) as exc:
                print(
                    f"[ingest] Open-Meteo failed for {cafe['store_id']} ({exc}); "
                    "using fallback."
                )
                rows = _fallback_hourly_series(cafe, seed=seed)
                sources[cafe["store_id"]] = "open_meteo_fallback"
        else:
            rows = _fallback_hourly_series(cafe, seed=seed)
            sources[cafe["store_id"]] = "open_meteo_fallback"
        all_rows.extend(rows)

    path = _write_jsonl(output_dir / "weather" / "weather_hourly.jsonl", all_rows)
    return {"path": str(path), "rows": len(all_rows), "sources": sources, "records": all_rows}


# ---------------------------------------------------------------------------
# Synthetic POS orders (correlated with warmer hourly temps → more iced coffee)
# ---------------------------------------------------------------------------


def _avg_temp_by_store(weather_rows: list[dict[str, Any]]) -> dict[str, float]:
    buckets: dict[str, list[float]] = {}
    for row in weather_rows:
        buckets.setdefault(row["store_id"], []).append(float(row["temperature_c"]))
    return {sid: (sum(vals) / len(vals) if vals else 15.0) for sid, vals in buckets.items()}


def generate_pos_orders(
    output_dir: Path,
    *,
    seed: int = 42,
    weather_rows: list[dict[str, Any]] | None = None,
    n_orders: int = 117,
) -> dict[str, Any]:
    """Land ~120 POS orders including exactly 3 deliberate LinkML poison pills."""
    rng = random.Random(seed)
    avg_temps = _avg_temp_by_store(weather_rows or [])
    base = _cafe_event_base(weather_rows, hour=7, minute=0)
    span_minutes = _weather_span_minutes(weather_rows)

    records: list[dict[str, Any]] = []
    for i in range(1, n_orders + 1):
        cafe = CAFES[rng.randrange(len(CAFES))]
        store_id = cafe["store_id"]
        avg_t = avg_temps.get(store_id, 15.0)
        # Warmer cafes skew toward iced coffee; cooler toward hot espresso.
        iced_weight = max(0.08, min(0.55, (avg_t - 10.0) / 20.0))
        hot_weight = max(0.15, 0.55 - iced_weight)
        tea_weight = 0.15
        bakery_weight = max(0.1, 1.0 - iced_weight - hot_weight - tea_weight)
        category = rng.choices(
            ["HOT_ESPRESSO", "ICED_COFFEE", "TEA_MATCHA", "BAKERY"],
            weights=[hot_weight, iced_weight, tea_weight, bakery_weight],
            k=1,
        )[0]
        item_name, unit_price = rng.choice(DRINK_MENU[category])
        quantity = rng.choices([1, 2, 3], weights=[0.7, 0.22, 0.08], k=1)[0]
        order_total = round(unit_price * quantity, 2)
        ordered_at = base + timedelta(minutes=rng.randint(0, span_minutes))
        member_roll = rng.random()
        member_id = None if member_roll < 0.25 else f"MEM-{rng.randint(1, 18):04d}"
        status = rng.choices(ORDER_STATUSES, weights=[0.9, 0.06, 0.04], k=1)[0]

        records.append(
            {
                "order_id": f"ORD-{i:04d}",
                "store_id": store_id,
                "member_id": member_id,
                "ordered_at": _iso(ordered_at),
                "drink_category": category,
                "item_name": item_name,
                "quantity": quantity,
                "unit_price_nzd": unit_price,
                "order_total_nzd": order_total,
                "order_status": status,
            }
        )

    # Exactly 3 deliberate LinkML poison pills for Silver quarantine teaching.
    poison_pills = [
        {
            "order_id": "ORD-BAD-001",
            "store_id": "KC-AKL-01",
            "member_id": "MEM-0003",
            "ordered_at": _iso(base + timedelta(hours=5)),
            "drink_category": "HOT_ESPRESSO",
            "item_name": "Flat White",
            "quantity": 2,
            "unit_price_nzd": 5.5,
            "order_total_nzd": -45.0,  # tablet glitch → negative total
            "order_status": "PAID",
        },
        {
            "order_id": "ORD-BAD-002",
            "store_id": "POPUP_99",  # unregistered store code
            "member_id": "MEM-0007",
            "ordered_at": _iso(base + timedelta(hours=9)),
            "drink_category": "ICED_COFFEE",
            "item_name": "Cold Brew",
            "quantity": 1,
            "unit_price_nzd": 6.0,
            "order_total_nzd": 6.0,
            "order_status": "PAID",
        },
        {
            "order_id": "ORD-BAD-003",
            "store_id": "KC-ZQN-01",
            "member_id": None,
            "ordered_at": _iso(base + timedelta(hours=14)),
            "drink_category": "BAKERY",
            "item_name": "Almond Croissant",
            "quantity": 999,  # impossible quantity
            "unit_price_nzd": 5.5,
            "order_total_nzd": 5494.5,
            "order_status": "PAID",
        },
    ]
    records.extend(poison_pills)

    path = _write_jsonl(output_dir / "pos_orders" / "orders.jsonl", records)
    return {
        "path": str(path),
        "rows": len(records),
        "poison_pills": [p["order_id"] for p in poison_pills],
    }


# ---------------------------------------------------------------------------
# Synthetic fridge telemetry (+ 2 explicit teaching records)
# ---------------------------------------------------------------------------


def generate_fridge_telemetry(
    output_dir: Path,
    *,
    seed: int = 42,
    n_readings: int = 78,
    weather_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Land ~80 fridge readings including FRG-BAD-001 and FRG-ALERT-001."""
    rng = random.Random(seed)
    base = _cafe_event_base(weather_rows, hour=6, minute=0)
    span_minutes = _weather_span_minutes(weather_rows)
    fridges = ("FRIDGE-01", "FRIDGE-02")

    records: list[dict[str, Any]] = []
    for i in range(1, n_readings + 1):
        cafe = CAFES[rng.randrange(len(CAFES))]
        fridge_id = fridges[i % 2]
        recorded_at = base + timedelta(minutes=rng.randint(0, span_minutes))
        # Healthy milk fridge sits roughly 1.5–4.0°C.
        milk_temp_c = round(rng.uniform(1.5, 4.0), 1)
        door_open_seconds = int(
            rng.choices(
                [0, 5, 12, 28, 45],
                weights=[0.5, 0.2, 0.15, 0.1, 0.05],
                k=1,
            )[0]
        )
        battery_pct = round(rng.uniform(62.0, 100.0), 1)
        records.append(
            {
                "reading_id": f"FRG-{i:04d}",
                "store_id": cafe["store_id"],
                "fridge_id": fridge_id,
                "recorded_at": _iso(recorded_at),
                "milk_temp_c": milk_temp_c,
                "door_open_seconds": door_open_seconds,
                "battery_pct": battery_pct,
            }
        )

    teaching = [
        {
            # Unplugged thermistor → violates LinkML -15..+40°C → Silver quarantine.
            "reading_id": "FRG-BAD-001",
            "store_id": "KC-WLG-01",
            "fridge_id": "FRIDGE-01",
            "recorded_at": _iso(base + timedelta(hours=11)),
            "milk_temp_c": -99.9,
            "door_open_seconds": 0,
            "battery_pct": 88.0,
        },
        {
            # Valid Silver reading that still triggers Gold COLD_CHAIN_ALERT (> 5.0°C).
            "reading_id": "FRG-ALERT-001",
            "store_id": "KC-AKL-01",
            "fridge_id": "FRIDGE-02",
            "recorded_at": _iso(base + timedelta(hours=16)),
            "milk_temp_c": 9.4,
            "door_open_seconds": 420,
            "battery_pct": 74.0,
        },
    ]
    records.extend(teaching)

    path = _write_jsonl(output_dir / "fridge_telemetry" / "readings.jsonl", records)
    return {
        "path": str(path),
        "rows": len(records),
        "teaching_records": [t["reading_id"] for t in teaching],
    }


# ---------------------------------------------------------------------------
# Synthetic loyalty CDC (out-of-order updates + 1 GDPR DELETE)
# ---------------------------------------------------------------------------


def generate_loyalty_cdc(
    output_dir: Path,
    *,
    seed: int = 42,
    n_members: int = 18,
    weather_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Land ~35 loyalty CDC events with out-of-order sequence_ts and one GDPR DELETE."""
    rng = random.Random(seed)
    base = _cafe_event_base(weather_rows, hour=8, minute=0) - timedelta(days=1)

    members: list[dict[str, Any]] = []
    for i in range(1, n_members + 1):
        first = FIRST_NAMES[(i - 1) % len(FIRST_NAMES)]
        last = LAST_NAMES[(i * 3) % len(LAST_NAMES)]
        members.append(
            {
                "member_id": f"MEM-{i:04d}",
                "home_store_id": CAFES[(i - 1) % len(CAFES)]["store_id"],
                "full_name": f"{first} {last}",
                "customer_email": f"{first.lower()}.{last.lower()}{i}@kiwi-coffee.example",
                "tier": TIERS[(i - 1) % len(TIERS)],
                "points_balance": rng.randint(50, 2400),
            }
        )

    events: list[dict[str, Any]] = []
    # Initial INSERTs for all members (sequence_ts in order).
    for idx, member in enumerate(members):
        events.append(
            {
                **member,
                "sequence_ts": _iso(base + timedelta(minutes=idx * 3)),
                "cdc_op": "INSERT",
            }
        )

    # Point-balance / tier UPDATEs — deliberately out of order for AUTO CDC SCD demos.
    update_specs = [
        (3, 40, 180, "SILVER"),  # MEM-0003 update with earlier sequence_ts (ooo)
        (3, 55, 420, "GOLD"),  # later wall-clock append, newer sequence_ts
        (7, 70, 900, "GOLD"),
        (7, 25, 650, "SILVER"),  # older sequence_ts arriving after newer one
        (12, 90, 1100, "GOLD"),
        (1, 100, 300, "SILVER"),
        (15, 110, 50, "BRONZE"),
        (18, 120, 1500, "GOLD"),
        (5, 15, 200, "BRONZE"),  # early sequence_ts arriving late
        (10, 130, 780, "SILVER"),
        (14, 140, 990, "GOLD"),
        (8, 50, 410, "SILVER"),
        (2, 160, 120, "BRONZE"),
        (11, 35, 560, "SILVER"),
        (16, 170, 2100, "GOLD"),
        (6, 180, 340, "BRONZE"),
    ]
    for member_num, minute_offset, points, tier in update_specs:
        member = members[member_num - 1]
        events.append(
            {
                "member_id": member["member_id"],
                "home_store_id": member["home_store_id"],
                "full_name": member["full_name"],
                "customer_email": member["customer_email"],
                "tier": tier,
                "points_balance": points,
                "sequence_ts": _iso(base + timedelta(minutes=minute_offset)),
                "cdc_op": "UPDATE",
            }
        )

    # One GDPR DELETE so AUTO CDC SCD1/SCD2 can demonstrate tombstone handling.
    gdpr_member = members[8]  # MEM-0009
    events.append(
        {
            "member_id": gdpr_member["member_id"],
            "home_store_id": gdpr_member["home_store_id"],
            "full_name": gdpr_member["full_name"],
            "customer_email": gdpr_member["customer_email"],
            "tier": gdpr_member["tier"],
            "points_balance": gdpr_member["points_balance"],
            "sequence_ts": _iso(base + timedelta(minutes=200)),
            "cdc_op": "DELETE",
        }
    )

    path = _write_jsonl(output_dir / "loyalty_cdc" / "events.jsonl", events)
    member_ids = sorted({e["member_id"] for e in events})
    return {
        "path": str(path),
        "rows": len(events),
        "members": len(member_ids),
        "gdpr_delete_member": gdpr_member["member_id"],
        "out_of_order_updates": True,
    }


# ---------------------------------------------------------------------------
# Orchestrator + CLI
# ---------------------------------------------------------------------------


def generate_and_land_all(
    output_dir: str | Path,
    seed: int = 42,
    fetch_live_weather: bool = True,
) -> dict[str, Any]:
    """Generate weather + POS + fridge + loyalty JSONL under ``output_dir``."""
    landing = Path(output_dir)
    landing.mkdir(parents=True, exist_ok=True)

    weather = generate_weather(landing, seed=seed, fetch_live=fetch_live_weather)
    weather_records = weather.get("records")
    pos = generate_pos_orders(
        landing,
        seed=seed,
        weather_rows=weather_records,
    )
    # Drop bulky inline records from the summary payload.
    weather_summary = {k: v for k, v in weather.items() if k != "records"}
    fridge = generate_fridge_telemetry(
        landing,
        seed=seed,
        weather_rows=weather_records,
    )
    loyalty = generate_loyalty_cdc(
        landing,
        seed=seed,
        weather_rows=weather_records,
    )

    summary: dict[str, Any] = {
        "output_dir": str(landing),
        "seed": seed,
        "fetch_live_weather": fetch_live_weather,
        "weather": weather_summary,
        "pos_orders": pos,
        "fridge_telemetry": fridge,
        "loyalty_cdc": loyalty,
    }
    print(
        "[ingest] Landed "
        f"weather={weather_summary['rows']} "
        f"pos={pos['rows']} "
        f"fridge={fridge['rows']} "
        f"loyalty={loyalty['rows']} → {landing}"
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for ``kowhai-ingest``."""
    parser = argparse.ArgumentParser(
        description="Generate and land Kōwhai Coffee Co. cafe feeds (Open-Meteo + synthetic)."
    )
    parser.add_argument(
        "--output-dir",
        default="data/sample_landing",
        help="Landing directory (UC Volume path or local folder).",
    )
    parser.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed.")
    parser.add_argument(
        "--no-live-weather",
        action="store_true",
        help="Skip Open-Meteo HTTP and use the deterministic offline fallback snapshot.",
    )
    args = parser.parse_args(argv)

    summary = generate_and_land_all(
        args.output_dir,
        seed=args.seed,
        fetch_live_weather=not args.no_live_weather,
    )
    print(json.dumps({k: v for k, v in summary.items()}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
