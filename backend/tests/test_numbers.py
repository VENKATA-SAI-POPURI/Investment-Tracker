"""What the screens show, against figures worked out by hand: each person's own tax, one price for one ticker, exact dates."""
from datetime import date, timedelta

import pytest

from tracker import domain as d
from tracker.analytics.portfolio import add_months

from conftest import ADMIN, OTHER, USER, auth

A, U, O = auth(ADMIN, "admin"), auth(USER, "user"), auth(OTHER, "user")
TODAY = date.today()
FY = date(TODAY.year - (TODAY.month < 4), 4, 1)


def trade(client, h, name, bought, cost, sold=None, got=None, qty=10, ac="equity", **k):
    r = client.post("/api/transactions", headers=h, json={"type": "BUY", "date": bought.isoformat(), "quantity": qty, "amount": cost,
                                                          "instrument": {"asset_class": ac, "name": name, "market": "India", **k}})
    assert r.status_code == 201, r.json
    iid = r.json["instrument_id"]
    if sold:
        r = client.post("/api/transactions", headers=h, json={"type": "SELL", "date": sold.isoformat(), "quantity": qty, "amount": got, "instrument_id": iid})
        assert r.status_code == 201, r.json
    return iid


def test_each_person_has_their_own_tax_free_limit(client):
    """Two people with ₹1 lakh of long-term gains each owe nothing. As one taxpayer they would owe 12.5% of ₹75,000."""
    for h in (U, O):
        trade(client, h, "Infosys", FY - timedelta(days=800), 100000, FY, 200000)
    t = client.get("/api/tax", headers=A).json
    assert t["estimate"]["total"] == 0 and t["equity_exemption"]["used"] == 200000
    assert {(p["owner"], p["exempt_left"]) for p in t["people"]} == {(USER, 25000), (OTHER, 25000)}
    assert len(t["realized"]) == 2 and t["total_realized"] == 200000


def test_one_persons_loss_does_not_cut_anothers_tax(client):
    trade(client, U, "Gainer", FY - timedelta(days=10), 100000, FY, 150000)
    trade(client, O, "Loser", FY - timedelta(days=10), 100000, FY, 60000)
    mine, theirs, family = (client.get("/api/tax", headers=h).json for h in (U, O, A))
    assert mine["estimate"]["total"] == pytest.approx(50000 * 0.20 * 1.04) and theirs["estimate"]["total"] == 0
    assert family["estimate"]["total"] == mine["estimate"]["total"]
    assert family["set_off"]["carry_forward_st"] == 40000
    assert [(l["group"], l["taxable"]) for l in family["tax_lines"]] == [("ST", 50000)]


def test_selling_one_persons_holding_uses_only_their_limit(client):
    trade(client, U, "Used it", FY - timedelta(days=800), 100000, FY, 225000)       # uses all of one person's limit
    iid = trade(client, O, "Fresh", FY - timedelta(days=800), 100000)
    client.put(f"/api/instruments/{iid}", headers=O, json={"last_price": 20000})
    alone, family = (client.get(f"/api/tax/what-if?instrument_id={iid}&qty=10", headers=h).json for h in (O, A))
    assert alone["tax_now"] == family["tax_now"] == 0 and family["gain"] == 100000


def test_a_long_term_loss_is_not_offered_against_a_short_term_gain(client):
    trade(client, U, "Quick win", FY - timedelta(days=10), 100000, FY, 150000)
    old = trade(client, U, "Old loser", FY - timedelta(days=800), 100000)
    client.put(f"/api/instruments/{old}", headers=U, json={"last_price": 7000})
    assert client.get("/api/tax", headers=U).json["opportunities"]["loss_harvest_offsettable"] == 0
    new = trade(client, U, "New loser", TODAY - timedelta(days=5), 100000)
    client.put(f"/api/instruments/{new}", headers=U, json={"last_price": 8000})
    assert client.get("/api/tax", headers=U).json["opportunities"]["loss_harvest_offsettable"] == 20000


def test_one_ticker_has_one_price_and_the_chart_ends_on_the_total(client):
    """A price not fetched yet comes from the same ticker elsewhere, or its last stored close."""
    led = client.application.extensions["ledger"]
    a = trade(client, U, "HDFC Bank", TODAY - timedelta(days=60), 15000, symbol="HDFCBANK.NS")
    b = trade(client, U, "ITC", TODAY - timedelta(days=60), 4000, symbol="ITC.NS")
    trade(client, O, "HDFC Bank", TODAY - timedelta(days=60), 15000, symbol="HDFCBANK.NS")
    led.db.execute("UPDATE instruments SET last_price = NULL")
    led.db.execute("UPDATE instruments SET last_price = 1700, prev_close = 1690 WHERE id = ?", (a,))
    for n, close in ((3, 410.0), (2, 420.0)):
        led.db.execute("INSERT OR REPLACE INTO price_history (symbol, date, close) VALUES ('ITC.NS', ?, ?)", ((TODAY - timedelta(days=n)).isoformat(), close))
    led._bump()
    pos = client.get("/api/portfolio", headers=A).json["positions"]
    assert [p["value"] for p in pos if p["name"] == "HDFC Bank"] == [17000, 17000]
    itc = next(p for p in pos if p["id"] == b)
    assert (itc["value"], itc["day_change"], itc["has_price"]) == (4200, 100, True)
    end = client.get("/api/performance?range=ALL", headers=A).json["series"][-1]
    assert end["value"] == client.get("/api/overview", headers=A).json["totals"]["value"] == 38200


def test_payments_in_and_out_are_counted_apart(client):
    trade(client, U, "Infosys", FY - timedelta(days=300), 100000, FY, 120000)
    trade(client, U, "TCS", FY - timedelta(days=100), 50000)
    g = client.get("/api/overview/group/equity_india", headers=U).json
    assert (g["times_in"], g["times_out"], g["put_in"], g["taken_out"]) == (2, 1, 150000, 120000)
    assert g["gain"] == pytest.approx(g["value"] + g["taken_out"] - g["put_in"])


def test_period_report_starts_on_the_exact_day(client):
    trade(client, U, "Infosys", TODAY - timedelta(days=1300), 100000)
    rows = {r["period"]: r for r in client.get("/api/reports/performance", headers=U).json["rows"]}
    assert rows["1 month"]["from"] == add_months(TODAY, -1).isoformat()
    assert rows["Calendar year to date"]["from"] == date(TODAY.year - 1, 12, 31).isoformat()
    assert rows["1 year"]["from"] == add_months(TODAY, -12).isoformat()


def test_grandfathered_cost_and_what_was_paid_are_separate_columns(client):
    iid = trade(client, U, "Old Fund", date(2016, 5, 2), 10000, FY, 90000, qty=100, ac="mutual_fund", category="Equity")
    client.put(f"/api/instruments/{iid}", headers=U, json={"fmv_2018": 300})
    row = client.get("/api/reports/schedule_112a", headers=U).json["rows"][0]
    assert (row["acquired"], row["cost"], row["fmv"], row["coa"], row["balance"]) == ("BE", 10000, 30000, 30000, 60000)


def test_an_emi_on_the_31st_stays_on_the_last_day():
    assert [add_months(date(2026, 8, 31), k) for k in (-2, 0, 1, 6)] == [date(2026, 6, 30), date(2026, 8, 31), date(2026, 9, 30), date(2027, 2, 28)]
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)


def test_the_nifty_column_starts_from_what_you_had_then(client):
    """₹1 lakh in one share; the index goes 100, 200, 220. Over the last month the same money gains
    10% of what the portfolio was worth at the start, not 10% of a Nifty portfolio begun years before."""
    led = client.application.extensions["ledger"]
    trade(client, U, "Infosys", TODAY - timedelta(days=1300), 100000)
    start = add_months(TODAY, -1)
    for day, close in ((TODAY - timedelta(days=1300), 100.0), (start - timedelta(days=5), 200.0), (start, 200.0), (start + timedelta(days=1), 220.0)):
        led.db.execute("INSERT OR REPLACE INTO price_history (symbol, date, close) VALUES ('^NSEI', ?, ?)", (day.isoformat(), close))
    led._bump()
    rows = {r["period"]: r for r in client.get("/api/reports/performance", headers=U).json["rows"]}
    assert rows["1 month"]["nifty_gain"] == pytest.approx(10000, abs=1)
    assert rows["Since start"]["nifty_gain"] == pytest.approx(120000, abs=1)
