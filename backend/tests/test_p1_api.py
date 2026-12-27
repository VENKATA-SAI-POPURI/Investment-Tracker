"""W4-B1: the P1 services wiring and endpoints (SPEC §7.2–§7.4, §7.7, §7.9; AMENDMENTS H2–H15).

Counts are asserted, never times (A5). Everything runs offline: `offline_prices` patches `ensure_history` and
`fetch_quotes` only, so `market_state` (which reads stored closes) gets its ^NSEI rows from `store_closes`.
"""
import json
from datetime import date, timedelta

import pytest
from conftest import GUEST, OTHER, USER, auth

TODAY = date.today()


def buy(client, who, name="TCS", qty=10, amount=35000, day=None, ac="equity", **extra):
    return client.post("/api/transactions", headers=who, json={
        "type": "BUY", "date": (day or TODAY - timedelta(days=300)).isoformat(), "quantity": qty, "amount": amount,
        "instrument": {"asset_class": ac, "name": name, "market": "India", "sector": "IT", **extra}})


def store_closes(ledger, symbol, points):
    """Write closes into price_history the way ensure_history stores them (no price_meta)."""
    rows = list(points)
    for i in range(0, len(rows), 200):
        part = rows[i:i + 200]
        ledger.db.execute("INSERT OR REPLACE INTO price_history (symbol, date, close) VALUES "
                          + ",".join(["(?,?,?)"] * len(part)), [v for dt, c in part for v in (symbol, dt, c)])


def full_p1(client, app, offline_prices, who=None, email=USER):
    """Every P1 source present (H15): a priced holding and an FD, a goal, an SIP plan, a saved retirementPlan, an
    emergencyFund, ≥ 200 stored ^NSEI closes, and a warm ALL performance."""
    h = who or auth(email, "user")
    tcs = buy(client, h, symbol="TCS.NS", qty=40, amount=120000).json["instrument_id"]
    client.post("/api/fixed-deposits", headers=h, json={"name": "HDFC FD", "amount": 100000, "rate": 7.1,
                                                        "date": (TODAY - timedelta(days=340)).isoformat(),
                                                        "maturity_date": (TODAY + timedelta(days=20)).isoformat()})
    fd = next(i for i in client.get("/api/portfolio", headers=h).json["positions"] if i["name"] == "HDFC FD")["id"]
    assert client.post("/api/goals", headers=h, json={
        "name": "House", "target_amount": 2_000_000, "target_date": (TODAY + timedelta(days=5 * 365)).isoformat(),
        "monthly_contribution": 10000, "allocation": {"Equity (India)": 100}}).status_code == 201
    sip = client.post("/api/sips", headers=h, json={
        "instrument_id": tcs, "amount": 10000, "frequency": "monthly", "day_of_month": min(TODAY.day, 28),
        "start_date": (TODAY - timedelta(days=200)).isoformat()})
    assert sip.status_code == 201
    plan = {"current_age": 35, "retire_age": 55, "monthly_expenses": 40000, "monthly_sip": 20000}
    assert client.put("/api/settings/retirementPlan", headers=h, json={"value": plan}).status_code == 200
    ef = {"months_target": 6, "monthly_expenses": 40000, "instrument_ids": [fd], "cash_amount": 50000}
    assert client.put("/api/settings/emergencyFund", headers=h, json={"value": ef}).status_code == 200
    store_closes(app.extensions["ledger"], "^NSEI", offline_prices["^NSEI"])
    assert client.get("/api/performance", headers=h).status_code == 200   # warm ALL (A16)
    return h, {"tcs": tcs, "fd": fd, "sip": sip.json["id"]}


@pytest.fixture
def counted(monkeypatch):
    import tracker.services as services
    calls = []
    real = services.compute_portfolio
    monkeypatch.setattr(services, "compute_portfolio", lambda *a, **k: calls.append(1) or real(*a, **k))
    return calls


# ── A5 / H15: counts ──


# ── /plan (H6) ──

PLAN_KEYS = {"status", "rows", "goals", "retirement", "funding", "cushion", "sip", "counts", "deltas", "assumptions",
             "empty", "notes"}


# ── the Book hash (H5) and /assumptions (H7) ──


# ── /tax/what-if (H8, §7.9) ──

def _whatif(client, who, **params):
    return client.get("/api/tax/what-if", headers=who, query_string=params)


def test_what_if_cases(app, client):
    h = auth(USER, "user")
    lt = buy(client, h, name="Infy LT", qty=100, amount=100000, day=TODAY - timedelta(days=400)).json["instrument_id"]
    st = buy(client, h, name="Infy ST", qty=100, amount=100000, day=TODAY - timedelta(days=60)).json["instrument_id"]
    soon = buy(client, h, name="Infy soon", qty=100, amount=100000, day=TODAY - timedelta(days=340)).json["instrument_id"]
    r = _whatif(client, h, instrument_id=lt, qty=100, price=1500)
    assert r.status_code == 200 and r.json["tax_now"] == 0 and r.json["gain"] == pytest.approx(50000)
    r = _whatif(client, h, instrument_id=st, qty=100, price=1500).json
    assert r["tax_now"] == pytest.approx(10400) and r["lots"][0]["term"] == "STCG"
    w = _whatif(client, h, instrument_id=soon, qty=100, price=1500).json["wait"]
    assert w is not None and w["saving"] > 0
    held = _whatif(client, h, instrument_id=st, qty=101, price=1500)
    assert held.status_code == 400 and "hold only" in held.json["error"]
    # a guest may ask: it is a read
    assert _whatif(client, auth(GUEST, "guest"), instrument_id=lt, qty=10, price=1500).status_code == 200


def test_what_if_elss_locked_and_usd_fx(app, client):
    h = auth(USER, "user")
    elss = buy(client, h, name="Tax Saver", ac="mutual_fund", qty=100, amount=5000,
               day=TODAY - timedelta(days=100), category="ELSS").json["instrument_id"]
    locked = _whatif(client, h, instrument_id=elss, qty=10, price=60)
    assert locked.status_code == 400 and "lock" in locked.json["error"].lower()
    ledger = app.extensions["ledger"]
    ledger.set_system_value("fx:USDINR", json.dumps({"price": 90.0, "at": "2026-01-01T00:00:00+00:00"}))
    ledger._bump()
    usd = client.post("/api/transactions", headers=h, json={
        "type": "BUY", "date": (TODAY - timedelta(days=100)).isoformat(), "quantity": 2, "amount": 17000, "amount_fc": 200,
        "instrument": {"asset_class": "equity", "name": "NVDA", "market": "USA", "currency": "USD"}}).json["instrument_id"]
    r = _whatif(client, h, instrument_id=usd, qty=1, price=110).json
    assert r["currency"] == "USD" and r["proceeds"] == pytest.approx(110 * 90) and r["amount_fc"] == pytest.approx(110)


def test_what_if_parameter_errors(client):
    h = auth(USER, "user")
    iid = buy(client, h, name="Infy", qty=100, amount=100000).json["instrument_id"]
    past = (TODAY - timedelta(days=3)).isoformat()
    for params in ({"qty": 1}, {"instrument_id": "x", "qty": 1}, {"instrument_id": iid}, {"instrument_id": iid, "qty": 0},
                   {"instrument_id": iid, "qty": "abc"}, {"instrument_id": iid, "qty": "nan"},
                   {"instrument_id": iid, "qty": 1, "price": -5}, {"instrument_id": iid, "qty": 1, "date": "2026-13-01"},
                   {"instrument_id": iid, "qty": 1, "price": 10, "date": past},
                   {"instrument_id": 99999, "qty": 1, "price": 10}):
        assert _whatif(client, h, **params).status_code == 400, params
    other = buy(client, auth(OTHER, "user"), name="Other's", qty=5, amount=500).json["instrument_id"]
    assert _whatif(client, h, instrument_id=other, qty=1, price=10).status_code == 400   # not in this scope


def test_tax_carries_the_harvest_plan(client):
    h = auth(USER, "user")
    buy(client, h, name="Infy", qty=100, amount=100000, day=TODAY - timedelta(days=400), last_price=1500)
    opp = client.get("/api/tax", headers=h).json["opportunities"]
    assert {"rows", "total_gain", "future_tax_saved", "note"} <= set(opp["harvest_plan"])


# ── emergencyFund (H10) ──

def test_emergency_fund_validation(client):
    h = auth(USER, "user")
    mine = buy(client, h, name="Liquid Fund", ac="mutual_fund", category="Liquid", qty=100, amount=50000).json["instrument_id"]
    theirs = buy(client, auth(OTHER, "user"), name="Other's FD", qty=1, amount=1000).json["instrument_id"]

    def put(value):
        return client.put("/api/settings/emergencyFund", headers=h, json={"value": value})

    bad = put({"instrument_ids": [theirs]})
    assert bad.status_code == 400 and f"Instrument {theirs} is not in this portfolio" in bad.json["error"]
    for value in ("six months", {"months_target": 2}, {"months_target": 25}, {"months_target": 6.5},
                  {"monthly_expenses": -1}, {"monthly_expenses": 2e7}, {"cash_amount": 2e8},
                  {"instrument_ids": "1"}, {"instrument_ids": [True]}, {"instrument_ids": ["1"]}):
        assert put(value).status_code == 400, value
    ok = put({"monthly_expenses": 40000, "instrument_ids": [mine, mine], "cash_amount": 10000, "colour": "red"})
    assert ok.status_code == 200
    assert ok.json["value"] == {"months_target": 6, "monthly_expenses": 40000.0, "instrument_ids": [mine],
                                "cash_amount": 10000.0}
    s = client.get("/api/settings", headers=h).json
    assert s["emergencyFund"]["instrument_ids"] == [mine]
    sug = s["emergencyFundSuggest"]
    assert [c["instrument_id"] for c in sug["candidates"]] == [mine] and sug["candidates_amount"] > 0
    assert sug["monthly_expenses_hint"] is None
    client.put("/api/settings/retirementPlan", headers=h, json={"value": {"monthly_expenses": 55000}})
    assert client.get("/api/settings", headers=h).json["emergencyFundSuggest"]["monthly_expenses_hint"] == 55000
    assert put({"instrument_ids": [mine]}).status_code == 200
    assert client.put("/api/settings/emergencyFund", headers=auth(GUEST, "guest"), json={"value": {}}).status_code == 403


# ── /sips (H9) and skipping an instalment (A11, H2) ──


# ── H13: one insight list ──


# ── market state (H4) ──


# ── snapshots (H12), rebalance (D2), outlook (H14) ──


