"""Barista Cockpit FastAPI app: demo-mode API contract and live-mode SQL safety."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "apps" / "barista-cockpit"


def _load_app_module():
    # Databricks Apps / uvicorn --app-dir run with the app folder on sys.path; mirror that and
    # drop cached ``cockpit`` modules so every test starts from fresh in-memory state.
    if str(APP_DIR) not in sys.path:
        sys.path.insert(0, str(APP_DIR))
    for name in [m for m in sys.modules if m == "cockpit" or m.startswith("cockpit.")]:
        del sys.modules[name]
    spec = importlib.util.spec_from_file_location("barista_cockpit_app", APP_DIR / "app.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["barista_cockpit_app"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def mod(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("KOWHAI_DEMO_MODE", "true")
    monkeypatch.setenv("KOWHAI_CATALOG", "workspace")
    monkeypatch.delenv("GENIE_SPACE_ID", raising=False)
    return _load_app_module()


@pytest.fixture()
def client(mod) -> TestClient:
    return TestClient(mod.app)


def test_index_serves_cockpit(client: TestClient) -> None:
    res = client.get("/")
    assert res.status_code == 200
    assert "Kōwhai Barista Cockpit" in res.text
    for tab in ("pulse", "quarantine", "audit", "genie"):
        assert f'data-tab="{tab}"' in res.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/tokens.css").status_code == 200


def test_cockpit_plain_english_redesign(client: TestClient) -> None:
    html = client.get("/").text
    for label in ("Café Pulse", "Bad Data vs Real Alerts", "Promise Checks", "Ask the Data"):
        assert label in html
    assert "How each café is doing today, next to the real weather outside." in html
    assert 'id="glossary"' in html
    for term in (
        "Lakehouse",
        "Bronze → Silver → Gold",
        "Data contract",
        "LinkML",
        "Quarantine",
        "Metric View",
        "Genie",
    ):
        assert f"<dt>{term}</dt>" in html
    assert "Runs entirely on Databricks Free Edition." in html

    tokens = client.get("/static/tokens.css").text
    for token in (
        "--bg:",
        "--surface:",
        "--surface-2:",
        "--border:",
        "--text:",
        "--muted:",
        "--indigo:",
        "--teal:",
        "--sky:",
        "--rose:",
        "--amber:",
    ):
        assert token in tokens
    assert "#0B1120" in tokens and "Plus Jakarta Sans" in tokens
    for weight in (600, 700, 800):
        font = client.get(f"/static/fonts/PlusJakartaSans-{weight}.woff2")
        assert font.status_code == 200 and font.content[:4] == b"wOF2"


def test_cockpit_static_has_no_retired_theme_or_wording() -> None:
    static = Path(__file__).resolve().parents[1] / "apps" / "barista-cockpit" / "static"
    text = "\n".join(
        p.read_text(encoding="utf-8")
        for p in static.glob("*.*")
        if p.suffix in {".html", ".css", ".js"}
    )
    lowered = text.lower()
    for banned in (
        "duckdb",
        "shipping",
        "maritime",
        "dcsa",
        "garamond",
        "fraunces",
        "georgia",
        "fonts.googleapis",
        "#1c120c",
        "#2a1a10",
        "#231710",
        "#1a110b",
        "#3b2314",
        "#e8a33d",
    ):
        assert banned not in lowered, banned


def test_health_demo(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert body["mode"] == "demo"
    assert body["catalog"] == "workspace"
    assert body["genie_mode"] == "demo"
    assert body["warehouse_configured"] is False


def test_health_auto_live_when_warehouse_and_host(monkeypatch, mod) -> None:
    monkeypatch.delenv("KOWHAI_DEMO_MODE")
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "abc123")
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.cloud.databricks.com")
    assert TestClient(mod.app).get("/api/health").json()["mode"] == "live"


def test_unsafe_catalog_rejected(monkeypatch, mod) -> None:
    monkeypatch.setenv("KOWHAI_CATALOG", "workspace; DROP TABLE x")
    with pytest.raises(ValueError):
        _ = mod.STATE.catalog


def test_kpis_cover_four_cafes(client: TestClient) -> None:
    body = client.get("/api/kpis").json()
    assert body["mode"] == "demo"
    stores = [c["store_id"] for c in body["cafes"]]
    assert stores == ["KC-AKL-01", "KC-WLG-01", "KC-CHC-01", "KC-ZQN-01"]
    assert len(body["daily"]) == 12
    fleet = body["fleet"]
    assert fleet["cafe_count"] == 4
    assert fleet["net_revenue_nzd"] == pytest.approx(
        sum(c["net_revenue_nzd"] for c in body["cafes"]), abs=0.05
    )
    by_store = {c["store_id"]: c for c in body["cafes"]}
    # warmer Auckland sells a bigger iced share than Queenstown
    assert (
        by_store["KC-AKL-01"]["iced_drink_share_pct"]
        > by_store["KC-ZQN-01"]["iced_drink_share_pct"]
    )
    assert client.get("/api/kpis").json() == body  # seed=42 deterministic


def test_quarantine_teaching_records(client: TestClient) -> None:
    body = client.get("/api/quarantine").json()
    orders = {o["order_id"]: o for o in body["quarantine_orders"]}
    assert set(orders) == {"ORD-BAD-001", "ORD-BAD-002", "ORD-BAD-003"}
    assert orders["ORD-BAD-001"]["order_total_nzd"] == -45.0
    assert orders["ORD-BAD-002"]["store_id"] == "POPUP_99"
    assert orders["ORD-BAD-003"]["quantity"] == 999
    glitch = body["quarantine_fridge_telemetry"][0]
    assert (glitch["reading_id"], glitch["milk_temp_c"]) == ("FRG-BAD-001", -99.9)
    alert = body["cold_chain_alerts"][0]
    assert (alert["reading_id"], alert["milk_temp_c"], alert["store_id"]) == (
        "FRG-ALERT-001",
        9.4,
        "KC-AKL-01",
    )
    assert alert["cold_chain_status"] == "COLD_CHAIN_ALERT"
    emails = [m["customer_email"] for m in body["masked_loyalty_members"]]
    assert emails[0] == "ar***@kiwi-coffee.example"
    assert all("***@" in e for e in emails)


def test_contracts_audit_and_glass_box_rules(client: TestClient) -> None:
    body = client.get("/api/contracts").json()
    assert "Databricks Spark" in body["engine"] and "PySpark" in body["engine"]
    assert body["audit_table"] == "workspace.governance_coffee.contract_audit_results"
    assert body["summary"]["contracts"] == 6
    assert body["summary"]["passed"] == 6
    # A stale table is a warning: reported, but the promise still passes.
    assert body["summary"]["checks_warned"] == 1
    assert body["summary"]["checks_failed"] == 0
    contracts = {p.name for p in (ROOT / "contracts" / "odcs").glob("*.odcs.yaml")}
    assert {r["contract_file"] for r in body["latest"]} == contracts
    tables = {t["table"]: t for t in body["linkml_rules"]["tables"]}
    assert "silver_coffee.silver_fridge_telemetry" in tables
    milk = next(
        s
        for s in tables["silver_coffee.silver_fridge_telemetry"]["slots"]
        if s["column"] == "milk_temp_c"
    )
    assert "minimum_value: -15.0" in milk["linkml_yaml"]
    assert "maximum_value: 40.0" in milk["linkml_yaml"]
    assert {r["sql"] for r in milk["spark_rules"]} >= {
        "milk_temp_c >= -15.0",
        "milk_temp_c <= 40.0",
    }
    email = next(
        s
        for s in tables["silver_coffee.silver_loyalty_members"]["slots"]
        if s["column"] == "customer_email"
    )
    assert any(r"RLIKE '^[^@\\s]+@" in r["sql"] for r in email["spark_rules"])
    orders = tables["silver_coffee.silver_orders"]["slots"]
    total = next(s for s in orders if s["column"] == "order_total_nzd")
    actions = {r["name"]: r["action"] for r in total["spark_rules"]}
    assert actions["order_total_matches_lines"] == "warn"
    assert actions["order_total_nzd_min_bound"] == "drop"
    assert "# class rule order_total_matches_lines:" in total["linkml_yaml"]
    assert "on_violation" not in total["linkml_yaml"]


def test_bundled_rules_copy_matches_compiled_output() -> None:
    bundled = json.loads((APP_DIR / "generated" / "ldp_expectations.json").read_text())
    compiled = json.loads((ROOT / "generated" / "ldp_expectations.json").read_text())
    assert bundled == compiled, "Copy generated/ldp_expectations.json into the app folder"


def test_triage_read_and_write(client: TestClient) -> None:
    before = client.get("/api/triage").json()
    assert before["mode"] == "demo" and before["count"] >= 1
    payload = {
        "exception_id": "FRG-BAD-001",
        "entity_type": "FRIDGE_READING",
        "entity_id": "FRG-BAD-001",
        "store_id": "KC-WLG-01",
        "severity": "MEDIUM",
        "disposition": "RECALIBRATE_SENSOR",
        "operator_note": "Thermistor reseated.",
        "triaged_by": "wiremu.barista",
    }
    res = client.post("/api/triage", json=payload)
    assert res.status_code == 201
    record = res.json()["record"]
    assert record["triage_id"].startswith("tr-")
    after = client.get("/api/triage").json()
    assert after["count"] == before["count"] + 1
    assert after["items"][0]["triage_id"] == record["triage_id"]


@pytest.mark.parametrize(
    "patch",
    [
        {"severity": "APOCALYPTIC"},
        {"disposition": "DROP TABLE"},
        {"exception_id": "x'; DROP TABLE t; --"},
        {"triaged_by": ""},
    ],
)
def test_triage_rejects_invalid_payloads(client: TestClient, patch: dict) -> None:
    payload = {
        "exception_id": "ORD-BAD-001",
        "entity_type": "POS_ORDER",
        "entity_id": "ORD-BAD-001",
        "severity": "LOW",
        "disposition": "VOID_ORDER",
        "triaged_by": "mia",
        **patch,
    }
    assert client.post("/api/triage", json=payload).status_code == 422


@pytest.mark.parametrize(
    ("question", "needle"),
    [
        ("Which cafe had a warm milk alert?", "FRG-ALERT-001"),
        ("How does Auckland temperature affect iced coffee?", "Auckland"),
        ("Which orders are sitting in quarantine?", "ORD-BAD-002"),
        ("Which cafe made the most revenue?", "made the most"),
    ],
)
def test_genie_demo_answers(client: TestClient, question: str, needle: str) -> None:
    body = client.post("/api/genie/ask", json={"question": question}).json()
    assert body["mode"] == "demo"
    assert needle in body["answer"]
    assert (
        "workspace.gold_coffee" in body["generated_sql"] or "silver_coffee" in body["generated_sql"]
    )
    assert body["rows"]


def test_genie_rejects_empty_question(client: TestClient) -> None:
    assert client.post("/api/genie/ask", json={"question": ""}).status_code == 422


# ---------------------------------------------------------------------------
# Live mode with a fake WorkspaceClient: parameterised SQL, no string interpolation
# ---------------------------------------------------------------------------


class _Obj:
    def __init__(self, **kw: Any) -> None:
        self.__dict__.update(kw)


class _FakeStatements:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def execute_statement(self, **kw: Any):
        self.calls.append(kw)
        return _Obj(
            status=_Obj(state=_Obj(value="SUCCEEDED"), error=None),
            manifest=_Obj(schema=_Obj(columns=[])),
            result=_Obj(data_array=[]),
        )


def test_live_triage_insert_uses_named_parameters(monkeypatch, mod) -> None:
    monkeypatch.setenv("KOWHAI_DEMO_MODE", "false")
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "wh-1")
    fake = _FakeStatements()
    monkeypatch.setattr(mod.warehouse, "workspace_client", lambda: _Obj(statement_execution=fake))
    note = "Robert'); DROP TABLE students;--"
    res = TestClient(mod.app).post(
        "/api/triage",
        headers={"X-Forwarded-Email": "jack.manager@kowhai.example"},
        json={
            "exception_id": "ORD-BAD-003",
            "entity_type": "POS_ORDER",
            "entity_id": "ORD-BAD-003",
            "severity": "HIGH",
            "disposition": "VOID_ORDER",
            "operator_note": note,
            "triaged_by": "someone.else",  # spoof attempt: must be ignored in live mode
        },
    )
    assert res.status_code == 201 and res.json()["mode"] == "live"
    call = fake.calls[0]
    assert call["warehouse_id"] == "wh-1"
    assert "INSERT INTO workspace.governance_coffee.operator_triage_log" in call["statement"]
    assert note not in call["statement"]
    params = {p.name: p.value for p in call["parameters"]}
    assert params["operator_note"] == note
    assert params["store_id"] is None
    assert params["triaged_by"] == "jack.manager@kowhai.example"
    assert res.json()["record"]["triaged_by"] == "jack.manager@kowhai.example"


def test_live_triage_without_signed_in_user_is_rejected(monkeypatch, mod) -> None:
    monkeypatch.setenv("KOWHAI_DEMO_MODE", "false")
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "wh-1")
    fake = _FakeStatements()
    monkeypatch.setattr(mod.warehouse, "workspace_client", lambda: _Obj(statement_execution=fake))
    res = TestClient(mod.app).post(
        "/api/triage",
        json={
            "exception_id": "ORD-BAD-003",
            "entity_type": "POS_ORDER",
            "entity_id": "ORD-BAD-003",
            "severity": "HIGH",
            "disposition": "VOID_ORDER",
            "triaged_by": "anyone",
        },
    )
    assert res.status_code == 401
    assert fake.calls == []


def test_demo_triage_prefers_forwarded_user_then_payload(client: TestClient) -> None:
    payload = {
        "exception_id": "ORD-BAD-001",
        "entity_type": "POS_ORDER",
        "entity_id": "ORD-BAD-001",
        "severity": "LOW",
        "disposition": "VOID_ORDER",
    }
    anon = client.post("/api/triage", json=payload).json()["record"]
    assert anon["triaged_by"] == "demo.barista"
    named = client.post("/api/triage", json={**payload, "triaged_by": "mia"}).json()["record"]
    assert named["triaged_by"] == "mia"
    signed = client.post(
        "/api/triage",
        json={**payload, "triaged_by": "mia"},
        headers={"X-Forwarded-Email": "aroha@kowhai.example"},
    ).json()["record"]
    assert signed["triaged_by"] == "aroha@kowhai.example"
    assert client.get("/api/health", headers={"X-Forwarded-Email": "aroha@kowhai.example"}).json()[
        "user"
    ] == "aroha@kowhai.example"


def test_live_kpis_falls_back_when_metric_view_missing(monkeypatch, mod) -> None:
    monkeypatch.setenv("KOWHAI_DEMO_MODE", "false")
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "wh-1")
    gold_row = ["2026-03-15", "KC-AKL-01", "Auckland", "19.2", "0.4", "40", "2", "231.5", "31.0"]
    cols = [
        "sales_date",
        "store_id",
        "city",
        "avg_temp_c",
        "total_precip_mm",
        "paid_order_count",
        "voided_or_refunded_count",
        "net_revenue_nzd",
        "iced_drink_share_pct",
    ]

    class Statements(_FakeStatements):
        def execute_statement(self, **kw: Any):
            self.calls.append(kw)
            if "mv_daily_cafe_kpis" in kw["statement"]:
                raise RuntimeError("TABLE_OR_VIEW_NOT_FOUND")
            return _Obj(
                status=_Obj(state=_Obj(value="SUCCEEDED"), error=None),
                manifest=_Obj(schema=_Obj(columns=[_Obj(name=c) for c in cols])),
                result=_Obj(data_array=[gold_row]),
            )

    statements = Statements()
    monkeypatch.setattr(
        mod.warehouse, "workspace_client", lambda: _Obj(statement_execution=statements)
    )
    body = TestClient(mod.app).get("/api/kpis").json()
    assert body["mode"] == "live"
    assert "fallback" in body["source"]
    assert body["cafes"][0]["net_revenue_nzd"] == 231.5
    assert body["cafes"][0]["iced_drink_share_pct"] == 31.0


def test_triage_allowed_values_come_from_linkml(mod) -> None:
    import yaml

    model = yaml.safe_load((ROOT / "models" / "linkml" / "kowhai_governance.yaml").read_text())
    enums = {k: list(v["permissible_values"]) for k, v in model["enums"].items()}
    fields = mod.TriageRequest.model_fields
    assert list(fields["entity_type"].annotation.__args__) == enums["TriageEntityType"]
    assert list(fields["severity"].annotation.__args__) == enums["TriageSeverity"]
    assert list(fields["disposition"].annotation.__args__) == enums["TriageDisposition"]
    html = (APP_DIR / "static" / "index.html").read_text()
    for value in enums["TriageSeverity"] + enums["TriageDisposition"]:
        assert f"<option>{value}</option>" in html or f"<option selected>{value}</option>" in html
