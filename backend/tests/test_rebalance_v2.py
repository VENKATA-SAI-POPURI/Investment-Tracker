"""Rebalance extras (analytics/drift.py, Phase 3 contract F): the SIP plan, market shocks and each goal's drift
from its glide path, plus the sip_now / months_to_close row keys of overview.rebalance."""
import math
from datetime import date

import pytest

from tracker import domain as d
from tracker.analytics import drift
from tracker.analytics import overview as ov
from tracker.analytics.portfolio import compute_portfolio

from demo_book import TODAY, USD_INR, book

TARGETS = {g: 0.0 for g in d.GROUPS} | {d.GRP_EQ_IN: 50.0, d.GRP_OTHERS: 50.0}


def two_groups(eq=70000.0, others=30000.0, sip_eq=10000.0, sip_others=0.0):
    """India stocks over target, FDs & NPS under, with the SIP in the over group."""
    groups = [{"key": d.GRP_EQ_IN, "value": eq}, {"key": d.GRP_OTHERS, "value": others}]
    by_group = {k: v for k, v in ((d.GRP_EQ_IN, sip_eq), (d.GRP_OTHERS, sip_others)) if v}
    rows = ov.rebalance(groups, TARGETS, 0, False)["rows"]
    return rows, by_group


def pos(pid, ac, value, group, category=None, equity_pct=None, segment=None, is_open=True):
    return {"id": pid, "asset_class": ac, "value": value, "group": group, "category": category, "equity_pct": equity_pct,
            "segment": segment, "is_open": is_open}


# ── the SIP plan ──

def test_sip_plan_closes_the_gap_in_whole_months_and_moves_the_sip_over_to_the_gap():
    rows, by_group = two_groups()
    plan = drift.sip_plan(rows, 10000.0, by_group)
    deficit = 100000 * 0.5 - 30000   # 20,000 under target in FDs & NPS
    assert plan["monthly"] == 10000.0
    assert plan["months_to_close"] == math.ceil(deficit / 10000) == 2
    assert plan["redirect"] == [{"from_key": d.GRP_EQ_IN, "from_label": "India stocks", "to_key": d.GRP_OTHERS,
                                 "to_label": "FDs & NPS", "amount": 10000.0}]
    assert sum(plan["after"].values()) == pytest.approx(100, abs=0.02)
    assert plan["after"][d.GRP_OTHERS] == pytest.approx(50000 / 120000 * 100, abs=0.01)
    assert plan["text"] == ("Point your ₹10,000 a month at FDs & NPS and the gap closes in about 2 months, "
                            "with no sale and no tax.")


def test_sip_plan_sets_sip_now_and_months_to_close_on_the_rows_it_receives():
    rows, by_group = two_groups()
    assert all("sip_now" not in r for r in rows)
    drift.sip_plan(rows, 10000.0, by_group)
    by = {r["key"]: r for r in rows}
    assert by[d.GRP_EQ_IN]["sip_now"] == 10000.0 and by[d.GRP_EQ_IN]["months_to_close"] is None
    assert by[d.GRP_OTHERS]["sip_now"] == 0.0 and by[d.GRP_OTHERS]["months_to_close"] == 2


def test_sip_plan_with_the_sip_already_on_the_gap_moves_nothing():
    rows, by_group = two_groups(sip_eq=0.0, sip_others=4000.0)
    plan = drift.sip_plan(rows, 4000.0, by_group)
    assert plan["redirect"] == [] and plan["months_to_close"] == 5
    assert plan["text"].startswith("Keep your ₹4,000 a month going to FDs & NPS")


def test_sip_plan_without_a_sip_or_without_a_gap_says_so():
    rows, _ = two_groups()
    plan = drift.sip_plan(rows, 0.0, {})
    assert plan["monthly"] == 0.0 and plan["months_to_close"] is None and plan["redirect"] == []
    assert "No SIP is running" in plan["text"]
    balanced = ov.rebalance([{"key": d.GRP_EQ_IN, "value": 50000.0}, {"key": d.GRP_OTHERS, "value": 50000.0}],
                            TARGETS, 0, False)["rows"]
    plan = drift.sip_plan(balanced, 5000.0, {d.GRP_EQ_IN: 5000.0})
    assert plan["months_to_close"] is None and plan["redirect"] == [] and "carry on" in plan["text"]


def test_sip_plan_never_moves_epf_and_splits_the_pool_by_gap_size():
    groups = [{"key": d.GRP_EPF, "value": 40000.0}, {"key": d.GRP_MF, "value": 40000.0},
              {"key": d.GRP_EQ_IN, "value": 10000.0}, {"key": d.GRP_OTHERS, "value": 10000.0}]
    targets = {g: 0.0 for g in d.GROUPS} | {d.GRP_EPF: 10.0, d.GRP_MF: 30.0, d.GRP_EQ_IN: 40.0, d.GRP_OTHERS: 20.0}
    rows = ov.rebalance(groups, targets, 0, False)["rows"]
    plan = drift.sip_plan(rows, 9000.0, {d.GRP_EPF: 3000.0, d.GRP_MF: 6000.0})
    assert all(x["from_key"] != d.GRP_EPF for x in plan["redirect"])
    # gaps: India stocks 30,000, FDs & NPS 10,000 → the 6,000 from funds splits 4,500 / 1,500, largest gap first
    assert [(x["to_key"], x["amount"]) for x in plan["redirect"]] == [(d.GRP_EQ_IN, 4500.0), (d.GRP_OTHERS, 1500.0)]
    assert plan["months_to_close"] == math.ceil(40000 / 9000)
    epf = next(r for r in rows if r["key"] == d.GRP_EPF)
    assert epf["months_to_close"] is None and epf["sip_now"] == 3000.0


def test_rebalance_rows_carry_sip_now_and_months_to_close_when_given_the_sip_by_group():
    groups = [{"key": d.GRP_EQ_IN, "value": 70000.0}, {"key": d.GRP_OTHERS, "value": 30000.0}]
    r = ov.rebalance(groups, TARGETS, 0, False, sip_by_group={d.GRP_EQ_IN: 10000.0})
    by = {x["key"]: x for x in r["rows"]}
    assert by[d.GRP_EQ_IN]["sip_now"] == 10000.0 and by[d.GRP_EQ_IN]["months_to_close"] is None
    assert by[d.GRP_OTHERS]["sip_now"] == 0.0 and by[d.GRP_OTHERS]["months_to_close"] == 2
    plain = ov.rebalance(groups, TARGETS, 0, False)
    assert all("sip_now" not in x for x in plain["rows"])


# ── shocks ──

def test_shocks_are_six_symmetric_rows_and_rebalancing_moves_equity_toward_target():
    rows, _ = two_groups()
    positions = [pos(1, d.EQUITY, 70000.0, d.GRP_EQ_IN), pos(2, d.FIXED_DEPOSIT, 30000.0, d.GRP_OTHERS)]
    out = drift.shocks(rows, positions)
    assert [s["shock_pct"] for s in out] == [-20, -10, -5, 5, 10, 20]
    for s, t in zip(out[:3], reversed(out[3:])):
        assert s["shock_pct"] == -t["shock_pct"]
        assert s["now_value"] + t["now_value"] == pytest.approx(2 * 100000, abs=0.02)
    assert out[0]["now_equity_pct"] == 70.0 and out[0]["now_value"] == pytest.approx(100000 * (1 - 0.2 * 0.7))
    # with no new money and no selling, the after mix is today's mix: nothing moves yet
    assert out[0]["after_equity_pct"] == 70.0
    with_money = ov.rebalance([{"key": d.GRP_EQ_IN, "value": 70000.0}, {"key": d.GRP_OTHERS, "value": 30000.0}],
                              TARGETS, 40000, False)["rows"]
    out = drift.shocks(with_money, positions)
    target_eq = 50.0
    assert abs(out[0]["after_equity_pct"] - target_eq) < abs(out[0]["now_equity_pct"] - target_eq)
    assert out[0]["after_equity_pct"] == 50.0
    assert out[0]["after_value"] == pytest.approx(100000 * (1 - 0.2 * 0.5))
    assert out[0]["after_value"] > out[0]["now_value"] and out[-1]["after_value"] < out[-1]["now_value"]


def test_shocks_use_the_effective_equity_share_of_funds_and_count_gold_as_not_equity():
    positions = [pos(1, d.MUTUAL_FUND, 50000.0, d.GRP_MF, category="Debt"),
                 pos(2, d.MUTUAL_FUND, 50000.0, d.GRP_MF, category="Equity", equity_pct=80),
                 pos(3, d.COMMODITY, 100000.0, d.GRP_COMMODITY),
                 pos(4, d.EQUITY, 1.0, d.GRP_EQ_IN, is_open=False)]
    groups = [{"key": d.GRP_MF, "value": 100000.0}, {"key": d.GRP_COMMODITY, "value": 100000.0}]
    targets = {g: 0.0 for g in d.GROUPS} | {d.GRP_MF: 100.0}
    rows = ov.rebalance(groups, targets, 100000, False)["rows"]
    out = drift.shocks(rows, positions)
    assert out[0]["now_equity_pct"] == 20.0            # 40,000 of equity in 200,000; gold is alternate, not equity
    assert out[0]["after_equity_pct"] == pytest.approx(200000 / 300000 * 100 * 0.4, abs=0.01)
    assert drift.shocks(rows, []) == [] and drift.shocks(rows, None) == []


def test_shocks_on_the_demo_book_keep_the_mix_within_bounds():
    insts, txns = book()
    port = compute_portfolio(insts, txns, USD_INR, today=TODAY)
    groups = [{"key": p["group"], "value": 0.0} for p in port["positions"]]
    by: dict = {}
    for p in port["positions"]:
        by[p["group"]] = by.get(p["group"], 0.0) + p["value"]
    rows = ov.rebalance([{"key": k, "value": v} for k, v in by.items()],
                        ov.suggested_mix("balanced", None, {})["mix"], 50000, False)["rows"]
    out = drift.shocks(rows, port["positions"])
    assert len(out) == 6 and all(0 <= s["now_equity_pct"] <= 100 and 0 <= s["after_equity_pct"] <= 100 for s in out)
    open_value = sum(p["value"] for p in port["positions"] if p["is_open"] and p["value"] > 0)
    # now_equity_pct is rounded to 2 dp, so allow that rounding back on the whole book
    assert out[0]["now_value"] == pytest.approx(open_value * (1 - 0.2 * out[0]["now_equity_pct"] / 100), abs=open_value * 1e-5)
    assert out[2]["now_value"] < open_value < out[3]["now_value"]


# ── goal drift ──

def goal_row(gid, name, years, equity, current=100000.0, alternate=0.0, **extra):
    g = {"id": gid, "name": name, "status": "active", "holdings": [{"instrument_id": 1, "pct": 50}], "allocation": {},
         "target_date": date(TODAY.year + years, TODAY.month, 1).isoformat(),
         "projection": {"months_left": years * 12, "current": current,
                        "mix": {"equity": equity, "debt": 100 - equity - alternate, "alternate": alternate},
                        "unmapped": False}}
    g.update(extra)
    return g


def test_goal_drift_holds_the_path_far_out_and_scales_it_down_inside_ten_years():
    far = goal_row(1, "Retire", 20, 80.0)
    near = goal_row(2, "Car", 5, 80.0)
    out = {x["id"]: x for x in drift.goal_drift([far, near], [], TODAY)}
    assert out[1]["equity_path_pct"] == 80.0 and out[1]["drift_pct"] == 0.0 and out[1]["action"] == "hold"
    assert out[1]["amount"] == 0.0 and out[1]["years_left"] == 20.0 and out[1]["tolerance_pct"] == 5
    assert out[2]["equity_path_pct"] == 40.0 and out[2]["drift_pct"] == 40.0
    assert out[2]["action"] == "add debt" and out[2]["amount"] == pytest.approx(40000.0)


def test_goal_drift_within_tolerance_holds_and_beyond_it_gives_an_action_and_an_amount():
    # 9 years out: the path is 90% of today's equity; 30% → 27%, a 3-point drift stays inside the 5-point tolerance
    close = goal_row(3, "Home", 9, 30.0, current=200000.0)
    out = drift.goal_drift([close], [], TODAY)[0]
    assert out["equity_path_pct"] == 27.0 and out["drift_pct"] == 3.0 and out["action"] == "hold" and out["amount"] == 0.0
    # 2 years out: 30% → 6%, 24 points over: move 24% of the goal's money into debt
    soon = goal_row(4, "Trip", 2, 30.0, current=200000.0, alternate=10.0)
    out = drift.goal_drift([soon], [], TODAY)[0]
    assert out["equity_path_pct"] == 6.0 and out["drift_pct"] == 24.0 and out["action"] == "add debt"
    assert out["amount"] == pytest.approx(48000.0) and out["alternate_pct"] == 10.0


def test_goal_drift_works_out_the_mix_from_holdings_when_the_projection_has_none():
    positions = [pos(1, d.EQUITY, 100000.0, d.GRP_EQ_IN), pos(2, d.FIXED_DEPOSIT, 100000.0, d.GRP_OTHERS),
                 pos(3, d.COMMODITY, 50000.0, d.GRP_COMMODITY)]
    g = {"id": 5, "name": "Mapped", "status": "active", "allocation": {},
         "holdings": [{"instrument_id": 1, "pct": 50.0}, {"instrument_id": 2, "pct": 100.0}, {"instrument_id": 3, "pct": 100.0}],
         "target_date": date(TODAY.year + 1, TODAY.month, 1).isoformat(), "projection": {"months_left": 12, "current": 200000.0}}
    out = drift.goal_drift([g], positions, TODAY)[0]
    assert out["equity_now_pct"] == 25.0 and out["alternate_pct"] == 25.0 and out["unmapped"] is False
    assert out["equity_path_pct"] == 2.5 and out["action"] == "add debt" and out["amount"] == pytest.approx(45000.0)
    # unmapped: no holdings, no allocation → nothing to measure, and it says so
    bare = {"id": 6, "name": "Bare", "status": "active", "allocation": {}, "holdings": [],
            "target_date": date(TODAY.year + 3, 1, 1).isoformat(), "projection": {}}
    out = drift.goal_drift([bare], positions, TODAY)[0]
    assert out["unmapped"] is True and out["action"] == "hold" and out["equity_now_pct"] == 0.0
    assert out["years_left"] == pytest.approx(((TODAY.year + 3 - TODAY.year) * 12 - (TODAY.month - 1)) / 12, abs=0.01)
    # achieved goals are left out
    assert drift.goal_drift([goal_row(7, "Done", 1, 50.0, status="achieved")], [], TODAY) == []


def test_goal_drift_uses_the_legacy_segment_allocation_when_there_are_no_holdings():
    positions = [pos(1, d.EQUITY, 100000.0, d.GRP_EQ_IN, segment=d.SEG_EQ_IN),
                 pos(2, d.FIXED_DEPOSIT, 100000.0, d.GRP_OTHERS, segment=d.SEG_FD)]
    g = {"id": 8, "name": "Legacy", "status": "active", "holdings": [],
         "allocation": {d.SEG_EQ_IN: 100.0, d.SEG_FD: 100.0},
         "target_date": date(TODAY.year + 15, 1, 1).isoformat(), "projection": {"months_left": 180, "current": 200000.0}}
    out = drift.goal_drift([g], positions, TODAY)[0]
    assert out["unmapped"] is False and out["equity_now_pct"] == 50.0 and out["equity_path_pct"] == 50.0


# ── the API carries all of it ──

def test_rebalance_api_carries_the_plan_the_shocks_and_the_goal_drift(client):
    from conftest import USER, auth
    from datetime import timedelta
    h = auth(USER, "user")
    today = date.today()

    def buy(name, ac="equity", qty=10, amount=35000):
        r = client.post("/api/transactions", headers=h, json={
            "type": "BUY", "date": (today - timedelta(days=300)).isoformat(), "quantity": qty, "amount": amount,
            "instrument": {"asset_class": ac, "name": name, "market": "India"}})
        assert r.status_code == 201, r.json
        return r.json["instrument_id"]
    tcs = buy("TCS")
    fd = client.post("/api/instruments", headers=h, json={"asset_class": "fixed_deposit", "name": "SBI FD", "rate": 7.0,
                                                          "maturity_date": (today + timedelta(days=400)).isoformat()})
    assert fd.status_code == 201, fd.json
    r = client.post("/api/transactions", headers=h, json={"type": "BUY", "instrument_id": fd.json["id"], "amount": 50000,
                                                          "date": (today - timedelta(days=200)).isoformat()})
    assert r.status_code == 201, r.json
    assert client.post("/api/sips", headers=h, json={"instrument_id": tcs, "amount": 2000,
                                                     "start_date": (today - timedelta(days=90)).isoformat()}).status_code == 201
    g = client.post("/api/goals", headers=h, json={"name": "Car", "target_amount": 500000,
                                                   "target_date": (today + timedelta(days=4 * 365)).isoformat(),
                                                   "holdings": [{"instrument_id": tcs, "pct": 100}]})
    assert g.status_code == 201, g.json
    r = client.get("/api/overview/rebalance?new_money=10000&targets=suggested", headers=h)
    assert r.status_code == 200
    body = r.json
    assert body["sip"]["monthly"] == 2000.0 and set(body["sip"]) == {"monthly", "redirect", "months_to_close", "after", "text"}
    assert sum(body["sip"]["after"].values()) == pytest.approx(100, abs=0.05) or body["sip"]["after"] == {}
    assert [s["shock_pct"] for s in body["shocks"]] == [-20, -10, -5, 5, 10, 20]
    assert 0 <= body["shocks"][0]["now_equity_pct"] <= 100
    assert len(body["goals"]) == 1 and body["goals"][0]["name"] == "Car" and body["goals"][0]["tolerance_pct"] == 5
    assert body["goals"][0]["action"] in ("hold", "add debt", "add equity")
    assert all({"sip_now", "months_to_close"} <= set(row) for row in body["rows"])
    assert sum(row["sip_now"] for row in body["rows"]) == 2000.0
    assert body["targets_source"] == "suggested"
    assert body["shocks"][0]["now_equity_pct"] < 100   # the FD gives the book a debt side
