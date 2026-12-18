"""Ask the Data: live Genie Conversation API, with a deterministic demo stand-in."""

from __future__ import annotations

from typing import Any

from cockpit import warehouse
from cockpit.config import STATE
from cockpit.demo_data import cafe_rollup, demo_daily_rows


def demo_genie(question: str, fallback_reason: str | None = None) -> dict[str, Any]:
    """Deterministic Genie stand-in grounded in the seed=42 demo fixture."""
    q = question.lower()
    c = STATE.catalog
    cafes = {x["store_id"]: x for x in cafe_rollup(demo_daily_rows())}
    akl = cafes["KC-AKL-01"]
    zqn = cafes["KC-ZQN-01"]
    if any(k in q for k in ("warm", "alert", "fridge", "milk", "cold chain", "cold-chain")):
        answer = (
            "Auckland (KC-AKL-01) had the only warm milk alert: FRIDGE-02 reading FRG-ALERT-001 "
            "hit +9.4°C with the door open 420 s. That is valid data, so it reached Gold as "
            "COLD_CHAIN_ALERT. The -99.9°C reading FRG-BAD-001 in Wellington was a sensor "
            "glitch that broke the LinkML -15..40°C contract, so Silver quarantined it."
        )
        sql = (
            f"SELECT store_id, fridge_id, MEASURE(cold_chain_alert_count) AS alerts, "
            f"MEASURE(max_milk_temp_c) AS max_temp\nFROM {c}.gold_coffee.mv_fridge_health_kpis\n"
            f"WHERE cold_chain_status = 'COLD_CHAIN_ALERT'\nGROUP BY store_id, fridge_id"
        )
        rows = [{"store_id": "KC-AKL-01", "fridge_id": "FRIDGE-02", "alerts": 1, "max_temp": 9.4}]
    elif any(k in q for k in ("quarantine", "poison", "bad", "reject")):
        answer = (
            "Silver quarantined 3 POS orders and 1 fridge reading: ORD-BAD-001 (-$45.00 total), "
            "ORD-BAD-002 (unknown store POPUP_99), ORD-BAD-003 (quantity 999) and FRG-BAD-001 "
            "(-99.9°C). Every rejection names the LinkML rule it broke."
        )
        sql = (
            f"SELECT order_id, store_id, quarantine_reason\n"
            f"FROM {c}.silver_coffee.quarantine_orders ORDER BY order_id"
        )
        rows = [
            {"order_id": "ORD-BAD-001", "quarantine_reason": "order_total_nzd_min_bound"},
            {"order_id": "ORD-BAD-002", "quarantine_reason": "store_id_pattern"},
            {"order_id": "ORD-BAD-003", "quarantine_reason": "quantity_max_bound"},
        ]
    elif any(k in q for k in ("revenue", "sales", "takings", "most money", "best")):
        ranked = sorted(cafes.values(), key=lambda x: -x["net_revenue_nzd"])
        top = ranked[0]
        answer = (
            f"{top['city']} ({top['store_id']}) made the most: ${top['net_revenue_nzd']:,.2f} net "
            f"from {top['paid_order_count']} paid orders. Fleet total was "
            f"${sum(x['net_revenue_nzd'] for x in ranked):,.2f}."
        )
        sql = (
            f"SELECT store_id, city, MEASURE(total_net_revenue_nzd) AS net_revenue_nzd,\n"
            f"       MEASURE(total_paid_orders) AS paid_orders\n"
            f"FROM {c}.gold_coffee.mv_daily_cafe_kpis\n"
            f"GROUP BY store_id, city ORDER BY net_revenue_nzd DESC"
        )
        rows = [
            {
                "store_id": x["store_id"],
                "city": x["city"],
                "net_revenue_nzd": x["net_revenue_nzd"],
                "paid_orders": x["paid_order_count"],
            }
            for x in ranked
        ]
    else:
        answer = (
            f"Warmer cafes sell more iced coffee. Auckland averaged {akl['avg_temp_c']}°C with "
            f"{akl['iced_drink_share_pct']}% of drinks iced, while Queenstown averaged "
            f"{zqn['avg_temp_c']}°C with only {zqn['iced_drink_share_pct']}% iced. Auckland "
            f"took ${akl['net_revenue_nzd']:,.2f} net over the period."
        )
        sql = (
            f"SELECT city, MEASURE(avg_daily_temp_c) AS avg_temp_c,\n"
            f"       MEASURE(avg_iced_drink_share_pct) AS iced_share_pct,\n"
            f"       MEASURE(total_net_revenue_nzd) AS net_revenue_nzd\n"
            f"FROM {c}.gold_coffee.mv_daily_cafe_kpis\nGROUP BY city ORDER BY avg_temp_c DESC"
        )
        rows = [
            {
                "city": x["city"],
                "avg_temp_c": x["avg_temp_c"],
                "iced_share_pct": x["iced_drink_share_pct"],
                "net_revenue_nzd": x["net_revenue_nzd"],
            }
            for x in sorted(cafes.values(), key=lambda x: -(x["avg_temp_c"] or 0))
        ]
    return {
        "mode": "demo",
        "question": question,
        "answer": answer,
        "generated_sql": sql,
        "rows": rows,
        "genie_fallback": fallback_reason,
    }


def live_genie(question: str) -> dict[str, Any]:
    client = warehouse.workspace_client()
    msg = client.genie.start_conversation_and_wait(space_id=STATE.genie_space_id, content=question)
    texts, sql, rows = [], None, []
    for att in msg.attachments or []:
        text = getattr(getattr(att, "text", None), "content", None)
        if text:
            texts.append(text)
        query = getattr(att, "query", None)
        if query is not None and getattr(query, "query", None):
            sql = query.query
            if getattr(query, "description", None):
                texts.append(query.description)
            try:
                res = client.genie.get_message_attachment_query_result(
                    STATE.genie_space_id, msg.conversation_id, msg.message_id, att.attachment_id
                )
                stmt = res.statement_response
                cols = [col.name for col in stmt.manifest.schema.columns]
                rows = [
                    dict(zip(cols, r, strict=False)) for r in (stmt.result.data_array or [])[:20]
                ]
            except Exception:
                rows = []
    return {
        "mode": "live",
        "question": question,
        "answer": "\n\n".join(texts) or "Genie ran the query. See the generated SQL.",
        "generated_sql": sql,
        "rows": rows,
        "conversation_id": msg.conversation_id,
        "genie_fallback": None,
    }
