"""Live warehouse queries behind the KPI, quarantine and contract endpoints."""

from __future__ import annotations

from typing import Any

from cockpit import warehouse
from cockpit.config import STATE
from cockpit.demo_data import cafe_rollup, fleet_totals
from cockpit.warehouse import int_ as _int
from cockpit.warehouse import num as _num


def live_kpis() -> dict[str, Any]:
    c = STATE.catalog
    daily_raw = warehouse.execute_sql(
        f"""
        SELECT CAST(sales_date AS STRING) AS sales_date, store_id, city, avg_temp_c,
               total_precip_mm, paid_order_count, voided_or_refunded_count,
               net_revenue_nzd, iced_drink_share_pct
        FROM {c}.gold_coffee.gold_daily_store_weather_sales
        ORDER BY sales_date, store_id
        """
    )
    daily = [
        {
            "sales_date": r["sales_date"],
            "store_id": r["store_id"],
            "city": r["city"],
            "avg_temp_c": _num(r["avg_temp_c"], 1),
            "total_precip_mm": _num(r["total_precip_mm"], 1),
            "paid_order_count": _int(r["paid_order_count"]),
            "voided_or_refunded_count": _int(r["voided_or_refunded_count"]),
            "net_revenue_nzd": _num(r["net_revenue_nzd"]) or 0.0,
            "iced_drink_share_pct": _num(r["iced_drink_share_pct"], 1),
        }
        for r in daily_raw
    ]
    cafes = cafe_rollup(daily)
    source = "gold_coffee.gold_daily_store_weather_sales"
    try:
        mv_rows = warehouse.execute_sql(
            f"""
            SELECT store_id,
                   MEASURE(total_net_revenue_nzd) AS net_revenue_nzd,
                   MEASURE(total_paid_orders) AS paid_order_count,
                   MEASURE(total_voided_or_refunded) AS voided_or_refunded_count,
                   MEASURE(void_refund_rate_pct) AS void_refund_rate_pct,
                   MEASURE(avg_iced_drink_share_pct) AS iced_drink_share_pct,
                   MEASURE(avg_daily_temp_c) AS avg_temp_c
            FROM {c}.gold_coffee.mv_daily_cafe_kpis
            GROUP BY store_id
            """
        )
        by_store = {r["store_id"]: r for r in mv_rows}
        for cafe in cafes:
            mv = by_store.get(cafe["store_id"])
            if not mv:
                continue
            cafe.update(
                net_revenue_nzd=_num(mv["net_revenue_nzd"]) or 0.0,
                paid_order_count=_int(mv["paid_order_count"]),
                voided_or_refunded_count=_int(mv["voided_or_refunded_count"]),
                void_refund_rate_pct=_num(mv["void_refund_rate_pct"], 1) or 0.0,
                iced_drink_share_pct=_num(mv["iced_drink_share_pct"], 1),
                avg_temp_c=_num(mv["avg_temp_c"], 1),
            )
        source = "gold_coffee.mv_daily_cafe_kpis (Metric View, MEASURE())"
    except Exception as exc:  # metric view not deployed yet -> gold table fallback
        source = f"gold_coffee.gold_daily_store_weather_sales (fallback: {str(exc)[:80]})"
    return {
        "mode": "live",
        "source": source,
        "fleet": fleet_totals(cafes),
        "cafes": cafes,
        "daily": daily,
    }


def live_quarantine() -> dict[str, Any]:
    c = STATE.catalog
    orders = warehouse.execute_sql(
        f"""
        SELECT order_id, store_id, item_name, quantity, order_total_nzd, quarantine_reason,
               CAST(quarantined_at AS STRING) AS quarantined_at
        FROM {c}.silver_coffee.quarantine_orders
        ORDER BY order_id LIMIT 50
        """
    )
    fridge = warehouse.execute_sql(
        f"""
        SELECT reading_id, store_id, fridge_id, CAST(recorded_at AS STRING) AS recorded_at,
               milk_temp_c, door_open_seconds, battery_pct, quarantine_reason,
               CAST(quarantined_at AS STRING) AS quarantined_at
        FROM {c}.silver_coffee.quarantine_fridge_telemetry
        ORDER BY reading_id LIMIT 50
        """
    )
    alerts = warehouse.execute_sql(
        f"""
        SELECT reading_id, store_id, fridge_id, CAST(recorded_at AS STRING) AS recorded_at,
               milk_temp_c, door_open_seconds, battery_pct, cold_chain_status
        FROM {c}.gold_coffee.gold_fridge_cold_chain_alerts
        WHERE cold_chain_status = :status
        ORDER BY milk_temp_c DESC LIMIT 50
        """,
        {"status": "COLD_CHAIN_ALERT"},
    )
    members = warehouse.execute_sql(
        f"""
        SELECT member_id, full_name, customer_email, tier, home_store_id, points_balance
        FROM {c}.silver_coffee.silver_loyalty_members
        ORDER BY member_id LIMIT 8
        """
    )
    for row in orders:
        row["quantity"] = _int(row["quantity"])
        row["order_total_nzd"] = _num(row["order_total_nzd"])
    for row in fridge + alerts:
        row["milk_temp_c"] = _num(row["milk_temp_c"], 1)
        row["door_open_seconds"] = _int(row["door_open_seconds"])
        row["battery_pct"] = _num(row["battery_pct"], 1)
    for row in members:
        row["points_balance"] = _int(row["points_balance"])
    return {
        "mode": "live",
        "quarantine_orders": orders,
        "quarantine_fridge_telemetry": fridge,
        "cold_chain_alerts": alerts,
        "masked_loyalty_members": members,
    }


def live_contracts() -> list[dict[str, Any]]:
    rows = warehouse.execute_sql(
        f"""
        SELECT run_id, CAST(executed_at AS STRING) AS executed_at, catalog_name, contract_id,
               contract_file, passed, checks_total, checks_failed, summary
        FROM {STATE.catalog}.governance_coffee.contract_audit_results
        ORDER BY executed_at DESC, contract_id LIMIT 100
        """
    )
    for r in rows:
        r["passed"] = str(r["passed"]).lower() == "true"
        r["checks_total"] = _int(r["checks_total"])
        r["checks_failed"] = _int(r["checks_failed"])
    return rows

