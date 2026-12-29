"""Buckets engine (Phase 3, contract F): the figures GET /buckets puts on each bucket, the shared-holding rules and the
row for what sits in no bucket."""
from datetime import date, timedelta

import pytest
from conftest import USER, auth

from tracker.analytics import buckets as B
from tracker.analytics.xirr import xirr

TODAY = date.today()
H = auth(USER, "user")
AGO = 300


def buy(client, name, qty, amount, price, ac="equity", days=AGO, **extra):
    r = client.post("/api/transactions", headers=H, json={
        "type": "BUY", "date": (TODAY - timedelta(days=days)).isoformat(), "quantity": qty, "amount": amount,
        "instrument": {"asset_class": ac, "name": name, "market": "India", **extra}})
    assert r.status_code == 201, r.json
    iid = r.json["instrument_id"]
    assert client.put(f"/api/instruments/{iid}", headers=H, json={"last_price": price}).status_code == 200
    return iid


def bucket(client, name, members, **extra):
    r = client.post("/api/buckets", headers=H, json={"name": name, "members": members, **extra})
    assert r.status_code == 201, r.json
    return r.json["id"]


@pytest.fixture
def book(client):
    """TCS 40,000 and Infosys 18,000 (stocks), a hybrid fund 12,000, Gold BeES 7,000: 77,000 in all."""
    ids = {"tcs": buy(client, "TCS", 10, 35000, 4000), "infy": buy(client, "Infosys", 10, 15000, 1800),
           "hybrid": buy(client, "Balanced Advantage", 100, 10000, 120, ac="mutual_fund", category="Hybrid"),
           "gold": buy(client, "Gold BeES", 100, 6000, 70, ac="commodity")}
    ids["core"] = bucket(client, "Core", [ids["tcs"], ids["infy"]], expected_return=12, description="Ten years and more")
    ids["cushion"] = bucket(client, "Cushion", [ids["tcs"], ids["hybrid"]])
    return ids


def test_two_buckets_share_a_holding_and_the_rest_is_unbucketed(client, book):
    v = client.get("/api/buckets", headers=H).json
    core, cushion = v["buckets"]
    assert (core["name"], core["description"], core["expected_return"], core["position"]) == ("Core", "Ten years and more", 12.0, 0)
    assert core["members"] == [book["tcs"], book["infy"]] and cushion["members"] == [book["tcs"], book["hybrid"]]
    # the shared holding is counted in each bucket
    assert (core["count"], core["value"]) == (2, 58000.0)
    assert (cushion["count"], cushion["value"]) == (2, 52000.0)
    assert [h["instrument_id"] for h in core["holdings"]] == [book["tcs"], book["infy"]]
    assert [h["instrument_id"] for h in cushion["holdings"]] == [book["tcs"], book["hybrid"]]
    # ... but once in the totals
    assert v["totals"] == {"value": 77000.0, "grouped": 70000.0, "not_in_bucket": 7000.0, "count": 4}
    un = v["unbucketed"]
    assert (un["id"], un["name"], un["expected_return"], un["vs_expected"], un["position"]) == (None, "Not in a bucket", None, None, 2)
    assert un["members"] == [book["gold"]] and un["count"] == 1 and un["value"] == 7000.0
    assert un["mix"] == {"equity": 0.0, "debt": 0.0, "alternate": 100.0}
    assert un["share_pct"] == pytest.approx(7000 / 77000 * 100, abs=0.01)


def test_gain_xirr_and_vs_expected_are_pooled_over_the_members(client, book):
    v = client.get("/api/buckets", headers=H).json
    core, cushion = v["buckets"]
    assert (core["gain"], core["gain_pct"]) == (8000.0, 16.0)
    d0 = TODAY - timedelta(days=AGO)
    pooled = round(xirr([(d0, -35000), (d0, -15000), (TODAY, 58000)]) * 100, 2)
    assert core["xirr"] == pooled and core["xirr_est"] is False
    assert core["vs_expected"] == round(pooled - 12, 2)
    assert cushion["expected_return"] is None and cushion["vs_expected"] is None
    assert cushion["xirr"] == round(xirr([(d0, -35000), (d0, -10000), (TODAY, 52000)]) * 100, 2)
    assert core["share_pct"] == pytest.approx(58000 / 77000 * 100, abs=0.01)
    assert core["day_change"] == 0.0 and core["day_change_pct"] == 0.0
    tcs, infy = core["holdings"]
    assert (tcs["name"], tcs["group"], tcs["asset_class"]) == ("TCS", "equity_india", "equity")
    assert (tcs["value"], tcs["invested"], tcs["gain"], tcs["gain_pct"]) == (40000.0, 35000.0, 5000.0, pytest.approx(14.29, abs=0.01))
    assert tcs["weight_pct"] == pytest.approx(40000 / 58000 * 100, abs=0.01)
    assert infy["weight_pct"] == pytest.approx(18000 / 58000 * 100, abs=0.01)
    assert tcs["xirr"] is not None and set(tcs) == {"instrument_id", "name", "group", "asset_class", "value", "invested",
                                                      "gain", "gain_pct", "xirr", "weight_pct"}


def test_the_mix_counts_a_hybrid_fund_as_55_equity_and_adds_to_100(client, book):
    v = client.get("/api/buckets", headers=H).json
    core, cushion = v["buckets"]
    assert core["mix"] == {"equity": 100.0, "debt": 0.0, "alternate": 0.0}
    equity = round((40000 + 12000 * 0.55) / 52000 * 100, 2)
    assert cushion["mix"] == {"equity": equity, "debt": round(100 - equity, 2), "alternate": 0.0}
    assert sum(cushion["mix"].values()) == pytest.approx(100.0)


def test_a_sold_out_member_stays_listed_but_adds_nothing(client, book):
    r = client.post("/api/transactions", headers=H, json={"type": "SELL", "date": TODAY.isoformat(), "quantity": 10,
                                                           "amount": 19000, "instrument_id": book["infy"]})
    assert r.status_code == 201, r.json
    core = client.get("/api/buckets", headers=H).json["buckets"][0]
    assert core["members"] == [book["tcs"], book["infy"]]
    assert core["count"] == 1 and [h["instrument_id"] for h in core["holdings"]] == [book["tcs"]]
    assert core["value"] == 40000.0
    only = bucket(client, "Gone", [book["infy"]])
    gone = next(b for b in client.get("/api/buckets", headers=H).json["buckets"] if b["id"] == only)
    assert (gone["count"], gone["value"], gone["xirr"], gone["xirr_est"], gone["gain_pct"], gone["holdings"]) == (0, 0.0, None, False, None, [])
    assert gone["mix"] == {"equity": 0.0, "debt": 0.0, "alternate": 0.0}


def test_the_empty_shapes(client):
    v = client.get("/api/buckets", headers=H).json
    assert v["buckets"] == [] and v["totals"] == {"value": 0.0, "grouped": 0.0, "not_in_bucket": 0.0, "count": 0}
    assert v["unbucketed"] == B.empty_bucket()


# ── the engine on its own: the estimate when no member has flows, and an instrument's own equity share ──

def _pos(iid, name, value, invested, gain, ac="equity", category=None, years=2.0, **extra):
    first = (TODAY - timedelta(days=int(years * 365))).isoformat() if years is not None else None
    return {"id": iid, "name": name, "group": "equity_india", "asset_class": ac, "category": category, "value": value,
            "invested": invested, "total_return": gain, "day_change": 0.0, "xirr": None, "is_open": True, "first_date": first,
            **extra}


def test_without_flows_the_xirr_is_a_gain_based_estimate():
    port = {"positions": [_pos(1, "A", 12000, 10000, 2000, years=2.0), _pos(2, "B", 5000, 5000, 0, years=None)]}
    v = B.view(port, [], [{"id": 7, "name": "Mine", "members": [1, 2], "position": 0}], TODAY)
    b = v["buckets"][0]
    assert b["xirr_est"] is True
    assert b["xirr"] == pytest.approx(((17000 / 15000) ** (1 / 2.0) - 1) * 100, abs=0.01)   # the weighted period is A's
    assert b["gain"] == 17000.0 and b["gain_pct"] is None      # nothing was put in through flows
    # no first_date anywhere: no estimate
    v = B.view({"positions": [_pos(1, "A", 12000, 10000, 2000, years=None)]}, [], [{"id": 7, "name": "Mine", "members": [1]}], TODAY)
    assert (v["buckets"][0]["xirr"], v["buckets"][0]["xirr_est"]) == (None, False)


def test_an_instruments_own_equity_share_wins_over_the_category_default():
    port = {"positions": [_pos(1, "Fund", 10000, 10000, 0, ac="mutual_fund", category="Hybrid", equity_pct=30),
                          _pos(2, "Gold", 10000, 10000, 0, ac="commodity"),
                          _pos(-1, "P2P wallet", 999, 0, 0, ac="p2p", status="wallet")]}   # synthetic rows are never holdings
    v = B.view(port, [], [{"id": 1, "name": "Mixed", "members": [1, 2]}], TODAY)
    assert v["buckets"][0]["mix"] == {"equity": 15.0, "debt": 35.0, "alternate": 50.0}
    assert v["totals"] == {"value": 20999.0, "grouped": 20000.0, "not_in_bucket": 0.0, "count": 2}
    assert B.equity_of({"asset_class": "mutual_fund", "category": "Hybrid"}) == 0.55
    assert B.equity_of({"asset_class": "mutual_fund", "category": "Hybrid", "equity_pct": 80}) == 0.8
