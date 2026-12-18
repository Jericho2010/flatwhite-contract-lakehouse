"""Deterministic demo fixture (seed=42): same cafes and poison pills as the live pipeline."""

from __future__ import annotations

import json
import random
import re
from datetime import date, timedelta
from typing import Any

DEMO_SEED = 42

CAFES: tuple[dict[str, Any], ...] = (
    {"store_id": "KC-AKL-01", "city": "Auckland", "base_temp_c": 18.0},
    {"store_id": "KC-WLG-01", "city": "Wellington", "base_temp_c": 14.5},
    {"store_id": "KC-CHC-01", "city": "Christchurch", "base_temp_c": 13.0},
    {"store_id": "KC-ZQN-01", "city": "Queenstown", "base_temp_c": 11.0},
)

DEMO_TRIAGE_SEED: tuple[dict[str, Any], ...] = (
    {
        "triage_id": "tr-demo-0001",
        "triaged_at": "2026-03-16T03:20:00Z",
        "exception_id": "FRG-ALERT-001",
        "entity_type": "COLD_CHAIN_ALERT",
        "entity_id": "FRG-ALERT-001",
        "store_id": "KC-AKL-01",
        "severity": "HIGH",
        "disposition": "DISCARD_MILK",
        "operator_note": "Door left ajar 7 min during the lunch rush. Binned 6L of milk.",
        "triaged_by": "aroha.manager@kowhai",
    },
)


def demo_daily_rows() -> list[dict[str, Any]]:
    rng = random.Random(DEMO_SEED)
    rows: list[dict[str, Any]] = []
    for day in range(3):
        sales_date = date(2026, 3, 15) + timedelta(days=day)
        for cafe in CAFES:
            temp = round(cafe["base_temp_c"] + rng.uniform(-1.8, 2.6), 1)
            precip = round(max(0.0, rng.gauss(1.2, 2.0)), 1)
            paid = rng.randint(34, 58)
            voided = rng.randint(0, 3)
            iced = round(min(68.0, max(3.0, 6.0 + (temp - 10.0) * 3.1 + rng.uniform(-3, 3))), 1)
            revenue = round(paid * rng.uniform(5.2, 6.4), 2)
            rows.append(
                {
                    "sales_date": sales_date.isoformat(),
                    "store_id": cafe["store_id"],
                    "city": cafe["city"],
                    "avg_temp_c": temp,
                    "total_precip_mm": precip,
                    "paid_order_count": paid,
                    "voided_or_refunded_count": voided,
                    "net_revenue_nzd": revenue,
                    "iced_drink_share_pct": iced,
                }
            )
    return rows


def cafe_rollup(daily: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate daily rows per cafe exactly as the Metric View measures do."""
    out = []
    for cafe in CAFES:
        rows = [r for r in daily if r["store_id"] == cafe["store_id"]]
        if not rows:
            continue
        latest = max(rows, key=lambda r: r["sales_date"])
        paid = sum(r["paid_order_count"] for r in rows)
        voided = sum(r["voided_or_refunded_count"] for r in rows)
        temps = [r["avg_temp_c"] for r in rows if r["avg_temp_c"] is not None]
        iced = [r["iced_drink_share_pct"] for r in rows if r["iced_drink_share_pct"] is not None]
        out.append(
            {
                "store_id": cafe["store_id"],
                "city": latest["city"] or cafe["city"],
                "latest_date": latest["sales_date"],
                "latest_temp_c": latest["avg_temp_c"],
                "avg_temp_c": round(sum(temps) / len(temps), 1) if temps else None,
                "total_precip_mm": round(sum(r["total_precip_mm"] or 0 for r in rows), 1),
                "net_revenue_nzd": round(sum(r["net_revenue_nzd"] for r in rows), 2),
                "paid_order_count": paid,
                "voided_or_refunded_count": voided,
                "void_refund_rate_pct": round(100.0 * voided / (paid + voided), 1)
                if paid + voided
                else 0.0,
                "iced_drink_share_pct": round(sum(iced) / len(iced), 1) if iced else None,
            }
        )
    return out


def fleet_totals(cafes: list[dict[str, Any]]) -> dict[str, Any]:
    paid = sum(c["paid_order_count"] for c in cafes)
    voided = sum(c["voided_or_refunded_count"] for c in cafes)
    iced = [c["iced_drink_share_pct"] for c in cafes if c["iced_drink_share_pct"] is not None]
    temps = [c["avg_temp_c"] for c in cafes if c["avg_temp_c"] is not None]
    return {
        "net_revenue_nzd": round(sum(c["net_revenue_nzd"] for c in cafes), 2),
        "paid_order_count": paid,
        "voided_or_refunded_count": voided,
        "void_refund_rate_pct": round(100.0 * voided / (paid + voided), 1) if paid + voided else 0,
        "avg_iced_drink_share_pct": round(sum(iced) / len(iced), 1) if iced else None,
        "avg_temp_c": round(sum(temps) / len(temps), 1) if temps else None,
        "cafe_count": len(cafes),
    }


def _mask_email(email: str) -> str:
    """Python twin of governance_coffee.mask_pii_email (for the demo fixture)."""
    return re.sub(r"^([^@]{1,2})[^@]*(@.*)$", r"\1***\2", email)


_DEMO_MEMBERS = (
    ("MEM-0001", "Aroha Williams", "aroha.williams1@kiwi-coffee.example", "BRONZE", "KC-AKL-01"),
    ("MEM-0002", "Wiremu Singh", "wiremu.singh2@kiwi-coffee.example", "SILVER", "KC-WLG-01"),
    ("MEM-0003", "Mia Kumar", "mia.kumar3@kiwi-coffee.example", "GOLD", "KC-CHC-01"),
    ("MEM-0004", "Jack Ngata", "jack.ngata4@kiwi-coffee.example", "BRONZE", "KC-ZQN-01"),
    ("MEM-0005", "Hine Williams", "hine.williams5@kiwi-coffee.example", "SILVER", "KC-AKL-01"),
    ("MEM-0006", "Oliver Singh", "oliver.singh6@kiwi-coffee.example", "GOLD", "KC-WLG-01"),
)


def demo_quarantine() -> dict[str, Any]:
    q_at = "2026-03-15T08:02:11Z"
    rng = random.Random(DEMO_SEED)
    return {
        "quarantine_orders": [
            {
                "order_id": "ORD-BAD-001",
                "store_id": "KC-AKL-01",
                "item_name": "Flat White",
                "quantity": 2,
                "order_total_nzd": -45.0,
                "quarantine_reason": "order_total_nzd_min_bound",
                "quarantined_at": q_at,
            },
            {
                "order_id": "ORD-BAD-002",
                "store_id": "POPUP_99",
                "item_name": "Cold Brew",
                "quantity": 1,
                "order_total_nzd": 6.0,
                "quarantine_reason": "store_id_pattern",
                "quarantined_at": q_at,
            },
            {
                "order_id": "ORD-BAD-003",
                "store_id": "KC-ZQN-01",
                "item_name": "Almond Croissant",
                "quantity": 999,
                "order_total_nzd": 5494.5,
                "quarantine_reason": "quantity_max_bound; order_total_nzd_max_bound",
                "quarantined_at": q_at,
            },
        ],
        "quarantine_fridge_telemetry": [
            {
                "reading_id": "FRG-BAD-001",
                "store_id": "KC-WLG-01",
                "fridge_id": "FRIDGE-01",
                "recorded_at": "2026-03-15T04:00:00Z",
                "milk_temp_c": -99.9,
                "door_open_seconds": 0,
                "battery_pct": 88.0,
                "quarantine_reason": "milk_temp_c_min_bound",
                "quarantined_at": q_at,
            }
        ],
        "cold_chain_alerts": [
            {
                "reading_id": "FRG-ALERT-001",
                "store_id": "KC-AKL-01",
                "fridge_id": "FRIDGE-02",
                "recorded_at": "2026-03-15T09:00:00Z",
                "milk_temp_c": 9.4,
                "door_open_seconds": 420,
                "battery_pct": 74.0,
                "cold_chain_status": "COLD_CHAIN_ALERT",
            }
        ],
        "masked_loyalty_members": [
            {
                "member_id": mid,
                "full_name": name,
                "customer_email": _mask_email(email),
                "tier": tier,
                "home_store_id": store,
                "points_balance": rng.randint(50, 2400),
            }
            for mid, name, email, tier, store in _DEMO_MEMBERS
        ],
    }


_DEMO_CONTRACT_FILES = (
    ("kowhai-gold-daily-store-weather-sales", "gold_daily_store_weather_sales.odcs.yaml", 31),
    ("kowhai-gold-fridge-cold-chain-alerts", "gold_fridge_cold_chain_alerts.odcs.yaml", 36),
    ("kowhai-silver-fridge-telemetry", "silver_fridge_telemetry.odcs.yaml", 34),
    ("kowhai-silver-loyalty-members", "silver_loyalty_members.odcs.yaml", 38),
    ("kowhai-silver-orders", "silver_orders.odcs.yaml", 41),
    ("kowhai-silver-weather-hourly", "silver_weather_hourly.odcs.yaml", 33),
)

# One stale table in the demo run, so the cockpit shows what a warning looks like: it is
# reported but does not break the promise (freshness is warning-severity).
_DEMO_WARNINGS = {
    "kowhai-silver-weather-hourly": [
        {
            "table": "workspace.silver_coffee.silver_weather_hourly",
            "check": "freshness",
            "check_type": "timeliness",
            "passed": False,
            "observed": "74.2 min",
            "expected": "<= 60 min",
            "detail": "",
            "severity": "warning",
        }
    ]
}


def demo_contract_audit(catalog: str) -> list[dict[str, Any]]:
    return [
        {
            "run_id": "run-demo-42",
            "executed_at": "2026-03-15T08:15:00Z",
            "catalog_name": catalog,
            "contract_id": cid,
            "contract_file": fname,
            "passed": True,
            "checks_total": checks,
            "checks_failed": 0,
            "summary": json.dumps(
                {
                    "engine": "pyspark",
                    "failed_checks": [],
                    "warning_checks": _DEMO_WARNINGS.get(cid, []),
                }
            ),
        }
        for cid, fname, checks in _DEMO_CONTRACT_FILES
    ]
