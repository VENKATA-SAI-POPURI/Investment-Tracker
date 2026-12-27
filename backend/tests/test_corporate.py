"""Splits, bonuses and dividends the price source reports and the owner hasn't entered."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from conftest import USER, auth

from tracker import corporate, due
from tracker import domain as d
from tracker import prices as px

H = auth(USER, "user")
TODAY = date.today()


def ago(days):
    return (TODAY - timedelta(days=days)).isoformat()


def stamp(day, hour=3, minute=45):          # NSE opens at 03:45 UTC, which is how Yahoo stamps an ex-date
    return int(datetime.fromisoformat(f"{day}T{hour:02}:{minute:02}:00+00:00").timestamp())


def chart(closes=(), splits=(), dividends=(), gmt=19800):
    """Yahoo's chart answer, as its API gives it."""
    ev = {}
    if splits:
        ev["splits"] = {str(stamp(x)): {"date": stamp(x), "numerator": a, "denominator": b, "splitRatio": f"{a:g}:{b:g}"} for x, a, b in splits}
    if dividends:
        ev["dividends"] = {str(stamp(x)): {"amount": v, "date": stamp(x)} for x, v in dividends}
    return {"chart": {"result": [{"meta": {"gmtoffset": gmt, "currency": "INR", "regularMarketPrice": closes[-1][1] if closes else 100}, "timestamp": [stamp(x) for x, _ in closes],
                                  "indicators": {"quote": [{"close": [c for _, c in closes]}]}, **({"events": ev} if ev else {})}], "error": None}}


class Answer:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return json.loads(json.dumps(self.data))


@pytest.fixture
def yahoo(monkeypatch):
    """What Yahoo knows: {symbol: chart(...)}; anything else fails like an unknown symbol."""
    book = {}

    def get(url, **_):
        sym = next((s for s in book if f"/{px.requests.utils.quote(s)}?" in url), None)
        if not sym:
            raise px.requests.ConnectionError(url)
        return Answer(book[sym])
    monkeypatch.setattr(px._session, "get", get)
    return book


def buy(client, name="Reliance", symbol="RELIANCE.NS", qty=10, amount=25000, day=None, **more):
    r = client.post("/api/transactions", headers=H, json={"type": "BUY", "date": day or ago(200), "quantity": qty, "amount": amount, **more,
                                                          "instrument": {"asset_class": "equity", "name": name, "symbol": symbol, "market": "USA" if "." not in symbol else "India"}})
    assert r.status_code == 201, r.json
    return r.json["instrument_id"]


def refresh(client):
    assert client.post("/api/prices/refresh", headers=H, json={"force": True}).status_code == 200


def rows(client):
    return client.get("/api/smart/expected", headers=H).json


def holding(client):
    return next(p for p in client.get("/api/portfolio", headers=H).json["positions"] if p["asset_class"] == "equity")


def confirm(client, *ids, **more):
    r = client.post("/api/smart/expected/confirm", headers=H, json={"ids": list(ids), **more})
    assert r.status_code == 200, r.json
    return r.json["saved"]


# ── reading the source ──
def test_events_are_read_as_ex_dates_and_demergers_are_left_out(yahoo):
    yahoo["X.NS"] = chart(splits=[("2024-10-28", 2, 1), ("2023-07-20", 1281, 1000), ("2020-01-02", 1, 10), ("2019-01-02", 3, 2)],
                          dividends=[("2026-08-14", 5.5)])
    assert px._yahoo_events("X.NS", date(2019, 1, 1)) == [("2019-01-02", "split", 1.5), ("2020-01-02", "split", 0.1), ("2024-10-28", "split", 2.0),
                                                          ("2026-08-14", "dividend", 5.5)]


def test_a_failed_read_keeps_what_is_known_and_a_good_one_is_not_repeated_the_same_day(app, yahoo):
    db = app.extensions["db"]
    yahoo["X.NS"] = chart(dividends=[("2026-08-14", 5.5)])
    assert px.refresh_events(db, {"X.NS": date(2026, 1, 1)}) is True
    yahoo["X.NS"] = chart(dividends=[("2026-08-14", 5.5), ("2026-11-14", 6)])
    assert px.refresh_events(db, {"X.NS": date(2026, 1, 1)}) is False
    yahoo.clear()
    assert px.refresh_events(db, {"X.NS": date(2026, 1, 1)}, max_age_hours=0) is False
    assert px.stored_events(db, ["X.NS"]) == {"X.NS": [{"date": "2026-08-14", "kind": "dividend", "value": 5.5}]}


def test_a_new_split_has_all_past_closes_read_again(app, yahoo):
    db, start = app.extensions["db"], TODAY - timedelta(days=30)
    old = [(ago(n), 200.0) for n in range(30, 5, -1)]
    yahoo["X.NS"] = chart(closes=old)
    px.refresh_events(db, {"X.NS": start})
    assert set(px.ensure_history(db, ["X.NS"], start)["X.NS"]) == set(old)
    new = [(x, 100.0) for x, _ in old] + [(ago(n), 101.0) for n in range(5, 0, -1)]      # restated after a 2-for-1
    yahoo["X.NS"] = chart(closes=new, splits=[(ago(5), 2, 1)])
    assert px.refresh_events(db, {"X.NS": start}, max_age_hours=0)
    assert px.ensure_history(db, ["X.NS"], start)["X.NS"] == new


# ── a bonus or split ──
def test_a_bonus_is_asked_about_and_one_tap_puts_the_value_right(client, yahoo):
    ex = ago(20)
    yahoo["RELIANCE.NS"] = chart(closes=[(ago(200), 1250.0), (ago(21), 1400.0), (ex, 1410.0), (ago(1), 1420.0)], splits=[(ex, 2, 1)])
    iid = buy(client)
    refresh(client)
    assert holding(client)["value"] == 14200                                    # half of what it is
    [e] = rows(client)["due"]
    assert (e["id"], e["kind"], e["before"], e["after"]) == (f"split:{iid}:{ex}", "split", 10, 20)
    assert e["choices"] == [{"type": "BONUS", "text": "1:1 bonus"}, {"type": "SPLIT", "text": "2-for-1 split"}]
    todo = client.get("/api/answers", headers=H).json["todo"]
    assert todo[0]["id"] == "due" and "Reliance looks lower" in todo[0]["detail"]
    assert not any(t["id"] == f"review:{iid}" for t in todo)                    # it only seems to have fallen
    assert confirm(client, e["id"]) == 1
    p = holding(client)
    assert (p["quantity"], p["value"], p["invested"]) == (20, 28400, 25000)
    assert rows(client)["due"] == []
    t = next(t for t in client.get("/api/transactions", headers=H).json if t["type"] == "BONUS")
    assert (t["date"], t["quantity"], t["amount"]) == (ex, 10, 0)


def test_the_owner_can_say_it_was_a_split(client, yahoo):
    yahoo["RELIANCE.NS"] = chart(splits=[(ago(20), 2, 1)])
    iid = buy(client)
    refresh(client)
    key = f"split:{iid}:{ago(20)}"
    assert client.post("/api/smart/expected/confirm", headers=H, json={"ids": [key], "types": {key: "BUY"}}).status_code == 400
    assert confirm(client, key, types={key: "SPLIT"}) == 1
    assert holding(client)["quantity"] == 20


@pytest.mark.parametrize("ratio,first,texts,held,after", [
    ((5, 1), "SPLIT", ["1:4", "5-for-1"], 10, 50), ((10, 1), "SPLIT", ["9:1", "10-for-1"], 10, 100), ((3, 2), "BONUS", ["1:2 bonus", "3-for-2"], 5, 7),
    ((1, 10), "SPLIT", ["1-for-10 split"], 10, 1)])
def test_the_likelier_answer_comes_first(client, yahoo, ratio, first, texts, held, after):
    yahoo["RELIANCE.NS"] = chart(splits=[(ago(20), *ratio)])
    buy(client, qty=held)
    refresh(client)
    [e] = rows(client)["due"]
    assert len(e["choices"]) == len(texts) and e["after"] == after
    assert confirm(client, e["id"]) == 1
    p = holding(client)
    assert p["quantity"] == pytest.approx(after)                                # a part of a bonus share is paid in cash
    assert any(t["type"] == first for t in client.get("/api/transactions", headers=H).json)


def test_what_is_already_entered_is_not_asked_again(client, yahoo):
    yahoo["RELIANCE.NS"] = chart(splits=[(ago(20), 2, 1)], dividends=[(ago(60), 9)])
    iid = buy(client)
    for t in ({"type": "BONUS", "date": ago(12), "quantity": 10, "amount": 0}, {"type": "DIVIDEND", "date": ago(33), "amount": 90}):
        assert client.post("/api/transactions", headers=H, json={**t, "instrument_id": iid}).status_code == 201
    refresh(client)
    assert rows(client) == {"due": [], "coming": []}


def test_a_holding_copied_from_the_broker_in_new_shares_is_left_alone(client, yahoo):
    closes = [(ago(200), 1250.0), (ago(1), 1420.0)]                             # restated: it traded at 2,500 then
    yahoo["RELIANCE.NS"] = chart(closes=closes, splits=[(ago(20), 2, 1)])
    buy(client, qty=20, amount=25000)                                           # 1,250 each: these are new shares
    refresh(client)
    client.get("/api/performance?range=ALL", headers=H)                         # the closes are read for the chart
    assert rows(client)["due"] == []


def test_shares_bought_on_the_ex_date_do_not_count_and_a_no_is_remembered(client, yahoo):
    yahoo["RELIANCE.NS"] = chart(splits=[(ago(150), 2, 1)])
    iid = buy(client, day=ago(150))
    refresh(client)
    assert rows(client)["due"] == []
    buy(client, day=ago(300))
    client.post("/api/prices/refresh", headers=H, json={"force": True})
    key = f"split:{iid}:{ago(150)}"
    assert [e["id"] for e in rows(client)["due"]] == [key]
    client.post("/api/smart/expected/skip", headers=H, json={"ids": [key]})
    client.post("/api/smart/expected/skip", headers=H, json={"ids": ["sip:1:2020-01-01"]})
    client.post("/api/smart/expected/skip", headers=H, json={"ids": []})
    assert rows(client)["due"] == []                                            # a split is never too old to ask, so never forgotten


def test_two_splits_are_asked_one_after_the_other(client, yahoo):
    yahoo["RELIANCE.NS"] = chart(splits=[(ago(90), 2, 1), (ago(20), 5, 1)])
    buy(client)
    refresh(client)
    [e] = rows(client)["due"]
    assert e["after"] == 20 and confirm(client, e["id"]) == 1
    [e] = rows(client)["due"]
    assert e["after"] == 100 and confirm(client, e["id"]) == 1
    assert rows(client)["due"] == [] and holding(client)["quantity"] == 100


# ── dividends ──
def test_a_dividend_is_asked_about_once_it_should_be_paid(client, yahoo):
    yahoo["RELIANCE.NS"] = chart(dividends=[(ago(40), 5.5), (ago(10), 6), (ago(140), 4)])
    iid = buy(client)
    refresh(client)
    r = rows(client)
    assert [(e["id"], e["amount"], e["date"]) for e in r["due"]] == [(f"dividend:{iid}:{ago(40)}", 55, ago(10))]
    assert [e["amount"] for e in r["coming"]] == [60]                           # paid about a month after the ex-date
    assert confirm(client, r["due"][0]["id"], amounts={r["due"][0]["id"]: "49.50"}) == 1
    assert [t["amount"] for t in client.get("/api/transactions", headers=H).json if t["type"] == "DIVIDEND"] == [49.5]
    assert rows(client)["due"] == []


def entry(n, day, typ, qty, amount):
    return dict(id=n, instrument_id=1, date=day, type=typ, quantity=qty, amount=amount, amount_fc=None)


def test_a_dividend_before_a_split_counts_the_shares_held_then():
    inst = [dict(id=1, name="X", symbol="X.NS", asset_class="equity", currency="INR", owner="o")]
    txns = [entry(1, "2026-01-05", "BUY", 10, 1000)]
    ev = {"X.NS": [dict(date="2026-06-01", kind="dividend", value=2.0), dict(date="2026-06-20", kind="split", value=5.0),
                   dict(date="2026-06-25", kind="dividend", value=2.0)]}
    today = date(2026, 8, 1)
    # ₹10 on 10 old shares is reported as ₹2 on each of today's 50
    got = {e["id"]: e["amount"] for e in corporate.expected(inst, txns, ev, {}, [], None, today)}
    assert got == {"split:1:2026-06-20": 0, "dividend:1:2026-06-01": 100, "dividend:1:2026-06-25": 100}
    done = txns + [entry(2, "2026-06-20", "SPLIT", 5, 0)]
    got = {e["id"]: e["amount"] for e in corporate.expected(inst, done, ev, {}, [], None, today)}
    assert got == {"dividend:1:2026-06-01": 100, "dividend:1:2026-06-25": 100}


def test_quarterly_dividends_each_match_their_own_entry():
    inst = [dict(id=1, name="X", symbol="X", asset_class="equity", currency="INR", owner="o")]
    ex = [date(2026, 5, 10), date(2026, 8, 10)]
    txns = [entry(1, "2026-01-05", "BUY", 10, 1000), entry(2, "2026-08-20", "DIVIDEND", None, 10)]
    ev = {"X": [dict(date=x.isoformat(), kind="dividend", value=1.0) for x in ex]}
    assert [e["id"] for e in corporate.expected(inst, txns, ev, {}, [], None, date(2026, 8, 30))] == []      # May's is too old to ask, August's is in
    assert [e["id"] for e in corporate.expected(inst, txns[:1], ev, {}, [], None, date(2026, 8, 30))] == ["dividend:1:2026-08-10"]


def test_a_us_dividend_is_what_arrives_and_the_tax_kept_there_is_set_off(client, yahoo):
    yahoo["AAPL"] = chart(dividends=[(ago(30), 1.0)], gmt=-18000)
    yahoo["USDINR=X"] = chart(closes=[(ago(60), 90.0), (ago(1), 90.0)], gmt=0)
    wallet = {"type": "FX_IN", "date": ago(210), "amount": 90000, "amount_fc": 1000, "instrument": {"asset_class": "cash", "name": "USD wallet"}}
    assert client.post("/api/transactions", headers=H, json=wallet).status_code == 201
    buy(client, "Apple", "AAPL", qty=4, amount=72000, amount_fc=800)
    refresh(client)
    [e] = rows(client)["due"]
    assert (e["amount_fc"], e["tax_fc"], e["amount"]) == (3.0, 1.0, 270.0) and [c for c in e.get("choices", [])] == []
    assert confirm(client, e["id"], amounts={e["id"]: 3.0}) == 1
    cash = next(p for p in client.get("/api/portfolio", headers=H).json["positions"] if p["asset_class"] == "cash")
    assert cash["balance_usd"] == pytest.approx(203)
    tax = client.get("/api/tax", headers=H).json
    if d.fy_of(ago(16)) == d.fy_of(TODAY.isoformat()):
        assert tax["income"]["dividends"] == 360 and tax["estimate"]["foreign_tax"] == 90
        assert tax["estimate"]["total"] == pytest.approx(360 * 0.30 * 1.04 - 90)


def test_an_etf_split_is_offered_and_never_as_a_bonus():
    inst = [dict(id=1, name="Gold ETF", symbol="G.NS", asset_class="commodity", currency="INR", owner="o")]
    txns = [entry(1, "2026-01-05", "BUY", 2, 10000)]
    [e] = corporate.expected(inst, txns, {"G.NS": [dict(date="2026-03-01", kind="split", value=100.0)]}, {}, [], None, date(2026, 8, 1))
    assert e["entry"]["type"] == "SPLIT" and [c["text"] for c in e["choices"]] == ["100-for-1 split"] and e["after"] == 200


# ── advance tax, premiums and balances ──
def bill(total, *people):
    return {"estimate": {"total": total}, **({"people": [{"total": p} for p in people]} if people else {})}


@pytest.mark.parametrize("day,total,want", [
    (date(2026, 12, 1), 40000, ("advance-tax:2026-12-15", 30000)), (date(2027, 3, 15), 40000, ("advance-tax:2027-03-15", 40000)),
    (date(2026, 6, 10), 40000, ("advance-tax:2026-06-15", 6000)), (date(2026, 9, 2), 40000, ("advance-tax:2026-09-15", 18000)),
    (date(2026, 11, 30), 40000, None), (date(2026, 12, 16), 40000, None), (date(2026, 12, 1), 9999, None)])
def test_advance_tax_dates(day, total, want):
    got = due.advance_tax(bill(total), {}, day)
    assert (got and (got["id"], got["value"])) == want


def test_advance_tax_is_each_persons_own_and_not_for_a_senior():
    day = date(2027, 3, 10)
    assert due.advance_tax(bill(24000, 9000, 15000), {}, day)["value"] == 15000       # the first owes too little to pay early
    assert due.advance_tax(bill(18000, 9000, 9000), {}, day) is None
    assert due.advance_tax(bill(40000), {"retirementPlan": {"current_age": 62}}, day) is None


def test_premiums_and_old_balances_are_in_the_same_list(client):
    for a in ({"kind": "insurance", "name": "Term plan", "value": 0, "due_date": (TODAY + timedelta(days=2)).isoformat()},
              {"kind": "insurance", "name": "Car", "value": 0, "due_date": (TODAY + timedelta(days=40)).isoformat()},
              {"kind": "bank", "name": "SBI", "value": 5000, "as_of": ago(75)}, {"kind": "bank", "name": "HDFC", "value": 5000}):
        assert client.post("/api/assets", headers=H, json=a).status_code in (200, 201)
    got = {t["id"].split(":")[0]: t for t in client.get("/api/answers", headers=H).json["todo"]}
    assert "Term plan is due" in got["premium"]["title"] and len(got["premium"]["keys"]) == 2      # said at a month, and again at three days
    assert got["balance"]["title"].startswith("SBI") and "75 days" in got["balance"]["detail"]
