"""The Add screen's shortcuts: any statement, what is due, and a typed sentence."""
import base64
from datetime import date, timedelta

import pytest

from tracker import prices as px
from tracker import smart
from tracker.analytics.portfolio import add_months
from tracker.importers import cas_import, epf_passbook

from conftest import USER, auth
from test_api import KITE_HDR, _xlsx
from test_epf_import import NEW, OLD

H = auth(USER, "user")
TODAY = date.today()
b64 = lambda raw: base64.b64encode(raw).decode()


def add(client, name, ac, rows, **spec):
    iid = None
    for typ, day, amount, *rest in rows:
        body = {"type": typ, "date": str(day), "amount": amount, "quantity": rest[0] if rest else None}
        body.update({"instrument_id": iid} if iid else {"instrument": {"name": name, "asset_class": ac, **spec}})
        r = client.post("/api/transactions", headers=H, json=body)
        assert r.status_code == 201, r.json
        iid = r.json["instrument_id"]
    return iid


def month(back, dom=5):
    return add_months(TODAY.replace(day=1), -back).replace(day=dom)


def due(client):
    return client.get("/api/smart/expected", headers=H).json


# ── due this month ──
def test_a_monthly_fund_purchase_is_expected_and_confirmed_with_the_right_units(client, monkeypatch):
    first = TODAY - timedelta(days=2)
    days = [add_months(first, -k) for k in (3, 2, 1)]
    if first.day > 28:
        pytest.skip("add_months shortens the last days of a month")
    iid = add(client, "Flexi Fund", "mutual_fund", [("BUY", x, 10000, 100) for x in days], symbol="AMFI:1")
    monkeypatch.setattr(px, "history_fast", lambda db, syms, start, **k: {"AMFI:1": [(first.isoformat(), 80.0)]})
    (e,) = due(client)["due"]
    assert (e["kind"], e["name"], e["date"], e["amount"]) == ("sip", "Flexi Fund", first.isoformat(), 10000)
    assert e["quantity"] == round(10000 * (1 - smart.STAMP_DUTY) / 80, 3)
    assert client.post("/api/smart/expected/confirm", headers=H, json={"ids": [e["id"]]}).json == {"saved": 1, "waiting": []}
    assert due(client)["due"] == []
    t = client.get(f"/api/transactions?instrument_id={iid}", headers=H).json[0]
    assert (t["source"], t["quantity"], t["amount"]) == ("expected", e["quantity"], 10000)


def test_no_nav_yet_means_wait_not_guess(client, monkeypatch):
    first = min(TODAY - timedelta(days=1), TODAY.replace(day=min(TODAY.day, 28)))
    add(client, "Flexi Fund", "mutual_fund", [("BUY", add_months(first, -k), 10000, 100) for k in (3, 2, 1)], symbol="AMFI:1")
    monkeypatch.setattr(px, "history_fast", lambda *a, **k: {})
    rows = [e for e in due(client)["due"]]
    for e in rows:
        assert e["wait"]
        assert client.post("/api/smart/expected/confirm", headers=H, json={"ids": [e["id"]]}).json == {"saved": 0, "waiting": ["Flexi Fund"]}


def test_epf_and_skipping(client):
    add(client, "EPF", "epf", [("BUY", month(k, 5), 9600) for k in (4, 3, 2)])
    rows = due(client)["due"]
    assert rows and all(e["kind"] == "epf" and e["amount"] == 9600 for e in rows)
    client.post("/api/smart/expected/skip", headers=H, json={"ids": [e["id"] for e in rows]})
    assert due(client)["due"] == []


def test_irregular_buying_is_never_expected(client):
    add(client, "Odd Fund", "mutual_fund", [("BUY", month(3), 10000, 10), ("BUY", month(2), 50000, 10), ("BUY", month(1), 2000, 10)])
    assert due(client) == {"due": [], "coming": []}


def test_a_matured_fd_is_confirmed_and_closed(client):
    start, mat = TODAY - timedelta(days=370), TODAY - timedelta(days=5)
    r = client.post("/api/fixed-deposits", headers=H, json={"name": "SBI FD", "rate": 7, "date": str(start), "maturity_date": str(mat), "amount": 100000})
    (e,) = due(client)["due"]
    assert e["kind"] == "maturity" and e["amount"] == pytest.approx(107186, abs=30)
    client.post("/api/smart/expected/confirm", headers=H, json={"ids": [e["id"]], "amounts": {e["id"]: 107000}})
    p = next(p for p in client.get("/api/portfolio", headers=H).json["positions"] if p["id"] == r.json["id"])
    assert not p["is_open"] and p["realized"] == 7000 and p["status"] == "closed"


def test_loan_emis_split_principal_and_interest(client):
    first = add_months(TODAY.replace(day=5), -1)
    start, mat = add_months(first, -1), add_months(first, 11)
    r = client.post("/api/p2p/loans", headers=H, json={"name": "Borrower", "amount": 12000, "rate": 12, "tenure_months": 12,
                                                       "date": str(start), "maturity_date": str(mat), "loan_id": "L1"})
    assert r.status_code == 201, r.json
    rows = [e for e in due(client)["due"] if e["kind"] == "emi"]
    assert rows and rows[0]["date"] == str(first) and rows[0]["amount"] == pytest.approx(1066.19, abs=0.01)
    client.post("/api/smart/expected/confirm", headers=H, json={"ids": [rows[0]["id"]]})
    p = next(p for p in client.get("/api/portfolio", headers=H).json["positions"] if p["asset_class"] == "p2p" and p["status"] != "wallet")
    assert p["interest"] == pytest.approx(120, abs=0.01)       # 1% of 12,000 in the first month


# ── statements ──
def test_the_app_recognises_each_statement(client, monkeypatch):
    monkeypatch.setattr(epf_passbook, "pdf_text", lambda data, password=None: {b"%PDF-e": NEW, b"%PDF-c": "Consolidated Account Statement CAMS"}[data])
    assert smart.detect("a.pdf", b"%PDF-e", None) == "epf" and smart.detect("b.pdf", b"%PDF-c", None) == "cas"
    kite = _xlsx([[KITE_HDR, [{"Symbol": "INFY", "ISIN": "INE009A01021", "Trade Date": "2025-01-06", "Exchange": "NSE", "Segment": "EQ", "Series": "EQ",
                                "Trade Type": "buy", "Quantity": 10, "Price": 1500, "Trade ID": "1"}.get(h, "") for h in KITE_HDR]]])
    assert smart.detect("t.xlsx", base64.b64decode(kite), None) == "kite"
    r = client.post("/api/smart/statement", headers=H, json={"files": [{"name": "x.txt", "file_data": b64(b"hello")}]})
    assert r.status_code == 400 and "isn't a statement" in r.json["error"]


def test_a_locked_pdf_asks_for_its_password(client, monkeypatch):
    def locked(data, password=None):
        raise epf_passbook.PassbookError("Couldn't open the PDF (it may need a password)")
    monkeypatch.setattr(epf_passbook, "pdf_text", locked)
    r = client.post("/api/smart/statement", headers=H, json={"files": [{"name": "a.pdf", "file_data": b64(b"%PDF-x")}]})
    assert r.json == {"locked": True, "wrong": False}


def test_epf_passbook_end_to_end(client, monkeypatch):
    monkeypatch.setattr(epf_passbook, "pdf_text", lambda data, password=None: {b"%PDF-o": OLD, b"%PDF-n": NEW}[data])
    files = [{"name": "o.pdf", "file_data": b64(b"%PDF-o")}, {"name": "n.pdf", "file_data": b64(b"%PDF-n")}]
    p = client.post("/api/smart/statement", headers=H, json={"files": files}).json
    assert p["label"] == "EPF passbook" and p["new"] == 6 and p["lines"][0]["text"] == "Contributions"
    assert client.post("/api/smart/statement/save", headers=H, json={"files": files}).json["saved"] == 6
    assert client.post("/api/smart/statement", headers=H, json={"files": files}).json["new"] == 0


def test_a_statement_replaces_what_was_only_confirmed_as_expected(client, app, monkeypatch):
    iid = add(client, "Flexi Fund", "mutual_fund", [("BUY", "2026-01-05", 10000, 100)], symbol="AMFI:1")
    L = app.extensions["ledger"]
    L.add_transaction(USER, USER, iid, {"type": "BUY", "date": "2026-02-05", "amount": 10000, "quantity": 124.99}, source="expected")
    L.add_transaction(USER, USER, iid, {"type": "BUY", "date": "2026-03-05", "amount": 10000, "quantity": 120.0}, source="expected")
    monkeypatch.setattr(epf_passbook, "pdf_text", lambda data, password=None: "Consolidated Account Statement")
    monkeypatch.setattr(cas_import, "parse", lambda pdf, pw: {"file_type": "CAMS", "cas_type": "DETAILED", "investor": "X", "period": {"from": None, "to": "2026-02-28"},
        "nps": [], "demat": [], "warnings": [], "funds": [{"key": "k", "name": "Flexi Fund", "amfi": "1", "amc": "A", "folio": "1", "category": None, "closing_units": 224.9,
        "opening_only": False, "transactions": [{"date": "2026-01-05", "type": "BUY", "quantity": 100, "amount": 10000, "notes": None},
                                                {"date": "2026-02-06", "type": "BUY", "quantity": 124.9, "amount": 9999.5, "notes": None}]}]})
    r = client.post("/api/smart/statement/save", headers=H, json={"files": [{"name": "c.pdf", "file_data": b64(b"%PDF-c")}]})
    assert r.status_code == 200 and (r.json["saved"], r.json["replaced"]) == (1, 1), r.json
    rows = client.get(f"/api/transactions?instrument_id={iid}", headers=H).json
    assert [(t["date"], t["quantity"], t["source"]) for t in rows] == [("2026-03-05", 120.0, "expected"), ("2026-02-06", 124.9, "import:cas"), ("2026-01-05", 100, "manual")]


# ── one entry ──
def test_a_new_holding_and_its_first_entry_are_saved_together(client):
    one = {"type": "BUY", "date": "2026-01-05", "quantity": 10, "amount": 15000, "instrument": {"name": "Infosys", "asset_class": "equity", "market": "India", "symbol": "INFY.NS"}}
    assert client.post("/api/smart/entry", headers=H, json=one).status_code == 201
    assert client.post("/api/smart/entry", headers=H, json=one).status_code == 201      # the same holding, not a second one
    insts = client.get("/api/instruments", headers=H).json
    assert [(i["name"], i["symbol"], i["price_source"]) for i in insts] == [("Infosys", "INFY.NS", "yahoo")]
    bad = {**one, "quantity": None, "instrument": {"name": "TCS", "asset_class": "equity"}}
    assert client.post("/api/smart/entry", headers=H, json=bad).status_code == 400
    assert len(client.get("/api/instruments", headers=H).json) == 1                      # nothing half saved


def test_fund_units_come_from_the_nav_of_the_day(client, monkeypatch):
    monkeypatch.setattr(px, "history_fast", lambda db, syms, start: {"AMFI:1": [("2026-01-05", 100.0)]})
    fund = {"type": "BUY", "date": "2026-01-05", "amount": 10000, "instrument": {"name": "Flexi", "asset_class": "mutual_fund", "symbol": "AMFI:1"}}
    assert client.post("/api/smart/entry", headers=H, json=fund).status_code == 201
    assert client.get("/api/transactions", headers=H).json[0]["quantity"] == 99.995
    late = client.post("/api/smart/entry", headers=H, json={**fund, "date": "2026-03-05"})
    assert late.status_code == 400 and "NAV" in late.json["error"]
    ppf = {"type": "BUY", "date": "2026-01-05", "amount": 50000, "instrument": {"name": "PPF", "asset_class": "epf", "category": "PPF"}}
    assert client.post("/api/smart/entry", headers=H, json=ppf).status_code == 201


# ── typed ──
BOOK = [dict(id=1, name="Infosys", symbol="INFY.NS", asset_class="equity"), dict(id=2, name="Parag Parikh Flexi Cap", symbol="AMFI:1", asset_class="mutual_fund"),
        dict(id=3, name="EPF", asset_class="epf", category=None), dict(id=4, name="HDFC Bank", symbol="HDFCBANK.NS", asset_class="equity"),
        dict(id=5, name="Apple", symbol="AAPL", asset_class="equity")]


@pytest.mark.parametrize("text,want", [
    ("bought 10 infosys at 1500", dict(type="BUY", instrument_id=1, quantity=10, amount=15000)),
    ("Sold 5 shares of Infosys @ 1,620.50 yesterday", dict(type="SELL", quantity=5, amount=8102.5, date="2026-12-26")),
    ("invested 10k in parag parikh on 5 jan", dict(type="BUY", instrument_id=2, amount=10000, date="2026-01-05")),
    ("dividend 450 from infosys", dict(type="DIVIDEND", amount=450)),
    ("epf 9600", dict(asset_class="epf", type="BUY", amount=9600)),
    ("epf interest 8250 on 31 mar 2026", dict(type="CREDIT", amount=8250, date="2026-03-31")),
    ("1.5 lakh fd in sbi at 7.1% for 2 years", dict(asset_class="fixed_deposit", amount=150000, rate=7.1, maturity_date="2028-12-27", name="SBI FD", missing=[])),
    ("sent 85000 for 1000 usd", dict(asset_class="cash", type="FX_IN", amount=85000, amount_fc=1000)),
    ("ppf 50000", dict(asset_class="epf", category="PPF", amount=50000)),
    ("buy 20 tata steel at 140", dict(name="Tata Steel", quantity=20, amount=2800, missing=["asset_class"])),
    ("infosys", dict(instrument_id=1, missing=["amount", "quantity"])),
])
def test_sentences(text, want):
    got = smart.parse(text, BOOK, date(2026, 12, 27))
    assert {k: got.get(k) for k in want} == want


def test_the_ticker_decides_the_market_of_a_new_share(client, offline_prices):
    """A US ticker picked under "India share" would otherwise be valued in rupees at a dollar price."""
    h = auth(USER, "user")
    def add(symbol, market, **kw):
        r = client.post("/api/smart/entry", headers=h, json={"type": "BUY", "date": "2026-01-05", "quantity": 1, "amount": 9000, **kw,
                                                             "instrument": {"name": symbol or "Unlisted", "asset_class": "equity", "symbol": symbol, "market": market}})
        assert r.status_code == 201, r.json
    add("AAPL", "India", amount_fc=100)
    add("INFY.NS", "USA")
    add(None, None)
    got = {p["name"]: (p["market"], p["currency"], p["group"]) for p in client.get("/api/portfolio", headers=h).json["positions"] if p["asset_class"] == "equity"}
    assert got == {"AAPL": ("USA", "USD", "equity_global"), "INFY.NS": ("India", "INR", "equity_india"), "Unlisted": ("India", "INR", "equity_india")}
    assert [px.market_of(s) for s in ("TCS.BO", "BRK-B", "VOD.L", "AMFI:1", "^NSEI", None)] == ["India", "USA", None, None, None, None]
