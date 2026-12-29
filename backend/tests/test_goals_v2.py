"""Phase 3 goals engine (design/upgrade/analysis/phase3/contract.md, section F): holding-level mapping, the target in
today's money, the yearly SIP step-up, what-if overrides, the required return, scenarios, the path band, the funding
claims, and the legacy allocation path left exactly as it was."""
from datetime import date, timedelta

import pytest
from conftest import USER, auth

from tracker import domain as d
from tracker.analytics import answers as an
from tracker.analytics import assumptions as A
from tracker.analytics import goals
from tracker.analytics.xirr import xirr

TODAY = date(2026, 1, 1)


def pos(iid, seg, value, **kw):
    ac = {d.SEG_EQ_IN: d.EQUITY, d.SEG_EQ_US: d.EQUITY, d.SEG_MF: d.MUTUAL_FUND, d.SEG_COMMODITY: d.COMMODITY,
          d.SEG_P2P: d.P2P, d.SEG_FD: d.FIXED_DEPOSIT, d.SEG_EPF: d.EPF, d.SEG_NPS: d.NPS}[seg]
    return {"id": iid, "name": f"Holding {iid}", "segment": seg, "asset_class": ac, "value": value, "is_open": True, **kw}


POS = [pos(1, d.SEG_EQ_IN, 300_000, invested=200_000, cost=200_000, day_change=1_500, total_return=100_000),
       pos(2, d.SEG_MF, 100_000, invested=80_000, cost=80_000, day_change=-200, total_return=20_000, category="Debt: Liquid"),
       pos(3, d.SEG_COMMODITY, 50_000, invested=40_000, cost=40_000, day_change=0, total_return=10_000),
       pos(4, d.SEG_EQ_IN, 0, is_open=False)]
SEGS = [{"segment": d.SEG_EQ_IN, "value": 300_000}, {"segment": d.SEG_MF, "value": 100_000},
        {"segment": d.SEG_COMMODITY, "value": 50_000}]


def txn(id_, iid, day, amount, type_=d.BUY):
    return {"id": id_, "instrument_id": iid, "date": day, "type": type_, "amount": amount, "kind": None}


# holding 1: a lump sum and then one similar buy in each of the last three months (a habit of ₹10,000)
TXNS = [txn(1, 1, "2023-01-01", 170_000), txn(2, 2, "2024-01-01", 80_000),
        txn(10, 1, "2025-10-05", 10_000), txn(11, 1, "2025-11-06", 10_000), txn(12, 1, "2025-12-05", 10_000)]
HOLDINGS = [{"instrument_id": 1, "pct": 50}, {"instrument_id": 2, "pct": 100}, {"instrument_id": 4, "pct": 100}]


def goal(**kw):
    g = {"id": 3, "name": "House", "target_amount": 1_000_000, "target_date": "2031-01-01", "monthly_contribution": 5_000,
         "allocation": {}, "holdings": HOLDINGS}
    g.update(kw)
    return g


def project(g, **kw):
    kw.setdefault("sims", 200)
    kw.setdefault("positions", POS)
    kw.setdefault("txns", TXNS)
    return goals.project_goal(g, SEGS, today=TODAY, **kw)


# ── holding-level mapping ──

def test_a_mapped_goal_owns_its_share_of_each_holding():
    pr = project(goal())
    assert pr["current"] == 250_000                 # 50% of 300k + 100% of 100k; the closed holding counts 0
    assert pr["invested"] == 180_000 and pr["gain"] == 70_000 and pr["gain_pct"] == 38.89
    assert pr["day_change"] == 550 and pr["holdings_count"] == 2
    assert pr["unmapped"] is False and pr["basis"] == "the holdings mapped to this goal, by value"
    # μ/σ weights: 150k Equity (India) and 100k MF_DEBT (a debt fund)
    mu, sigma = A.mu_sigma({d.SEG_EQ_IN: 0.6, A.MF_DEBT: 0.4}, A.rated_book(POS))
    assert pr["expected_return"] == round(mu * 100, 2) and pr["volatility"] == round(sigma * 100, 2)
    # the pooled XIRR: each holding's flows × its share, plus what the goal holds today
    flows = [(date(2023, 1, 1), -85_000), (date(2025, 10, 5), -5_000), (date(2025, 11, 6), -5_000), (date(2025, 12, 5), -5_000),
             (date(2024, 1, 1), -80_000), (TODAY, 250_000)]
    assert pr["xirr"] == round(xirr(flows) * 100, 2) and pr["xirr_covers"] == {"with_flows": 2, "total": 2}
    assert pr["xirr"] > 0


def test_mix_is_the_effective_equity_share_and_adds_to_100():
    pr = project(goal())
    assert pr["mix"] == {"equity": 60.0, "debt": 40.0, "alternate": 0.0}
    gold = project(goal(holdings=[{"instrument_id": 3, "pct": 100}, {"instrument_id": 2, "pct": 50}]))
    assert gold["mix"] == {"equity": 0.0, "debt": 50.0, "alternate": 50.0}
    # instrument.equity_pct wins over the category default
    held = [dict(POS[1], equity_pct=30)]
    own = goals.project_goal(goal(holdings=[{"instrument_id": 2, "pct": 100}]), SEGS, today=TODAY, sims=50, positions=held)
    assert own["mix"] == {"equity": 30.0, "debt": 70.0, "alternate": 0.0}
    assert sum(own["mix"].values()) == pytest.approx(100)


def test_detected_sip_and_the_mismatch_flag():
    pr = project(goal())
    assert pr["monthly_detected"] == 5_000           # the ₹10,000 habit on holding 1 × 50%
    assert pr["monthly_planned"] == 5_000 and pr["monthly_now"] == 5_000 and pr["sip_mismatch"] is False
    off = project(goal(monthly_contribution=3_000))
    assert off["monthly_detected"] == 5_000 and off["sip_mismatch"] is True
    none = project(goal(), txns=None)
    assert none["monthly_detected"] == 0 and none["sip_mismatch"] is False and none["xirr"] is None
    assert none["xirr_covers"] == {"with_flows": 0, "total": 2}


def test_mapped_holdings_win_over_a_legacy_allocation_and_closed_ones_fall_back():
    both = project(goal(allocation={d.SEG_COMMODITY: 100}))
    assert both["current"] == 250_000 and both["mix"]["alternate"] == 0
    closed = project(goal(holdings=[{"instrument_id": 4, "pct": 100}], allocation={d.SEG_EQ_IN: 100}))
    assert closed["current"] == 0 and closed["holdings_count"] == 0 and closed["unmapped"] is False
    assert closed["basis"].startswith("no mapped holding is open")
    assert closed["mix"] == {"equity": 0.0, "debt": 0.0, "alternate": 0.0}


def test_unmapped_goal_is_flagged():
    pr = project(goal(holdings=[], allocation=None))
    assert pr["unmapped"] is True and pr["current"] == 0 and pr["holdings_count"] == 0
    assert project(goal(holdings=[], allocation={d.SEG_EQ_IN: 10}))["unmapped"] is False


# ── the target in today's money ──

def test_today_money_inflates_the_target_over_the_months_left():
    plain = project(goal())
    assert plain["target"] == plain["target_today"] == 1_000_000 and plain["inflation_pct"] == 6.0
    real = project(goal(today_money=1, inflation_pct=7))
    assert real["months_left"] == 60 and real["target_today"] == 1_000_000 and real["inflation_pct"] == 7.0
    assert real["target"] == round(1_000_000 * 1.07 ** 5, 2)
    assert real["progress_pct"] == round(250_000 / real["target"] * 100, 2) < plain["progress_pct"]
    assert real["required_sip"] > plain["required_sip"] and real["shortfall"] > plain["shortfall"]
    assert real["assumptions"]["inflation_pct"] == 7.0 and "today's money" in real["note"]
    # the Book's inflation applies when the goal names none
    book = {**A.effective_book(None), "inflation_pct": 8.0}
    assert project(goal(today_money=True), book=book)["target"] == round(1_000_000 * 1.08 ** 5, 2)


# ── step-up, overrides, required return ──

def test_step_up_raises_the_projection_and_lowers_the_required_sip():
    flat = project(goal())
    stepped = project(goal(step_up_pct=10))
    assert stepped["step_up_pct"] == 10 and flat["step_up_pct"] == 0
    assert stepped["projected"] > flat["projected"] and stepped["p50"] > flat["p50"]
    assert stepped["required_sip"] < flat["required_sip"]
    assert stepped["path"][-1]["contributed"] > flat["path"][-1]["contributed"]
    # the first year is the same SIP; the step shows from the second
    assert stepped["path"][1]["contributed"] == flat["path"][1]["contributed"]
    assert stepped["path"][2]["contributed"] > flat["path"][2]["contributed"]


def test_overrides_replace_sip_step_up_mu_and_sigma():
    base = project(goal())
    ov = project(goal(), overrides={"sip": 12_000, "step_up_pct": 5, "return_pct": 14, "vol_pct": 20})
    assert ov["monthly_now"] == 12_000 and ov["contribution_source"] == "override"
    assert ov["monthly_planned"] == 5_000 and ov["step_up_pct"] == 5
    assert ov["expected_return"] == 14.0 and ov["volatility"] == 20.0
    assert ov["basis"].startswith("a what-if return of 14%")
    assert ov["projected"] > base["projected"]
    # None means "the goal's own"
    same = project(goal(), overrides={"sip": None, "step_up_pct": None, "return_pct": None, "vol_pct": None})
    assert same == base


def test_required_return_is_null_once_achieved_and_positive_otherwise():
    pr = project(goal())
    assert pr["required_return"] is not None and pr["required_return"] > pr["expected_return"]
    # at the required return (rounded to 2 dp) the SIP lands on the target
    r = pr["required_return"] / 100
    assert goals._fv(250_000, 5_000, 60, r) == pytest.approx(1_000_000, rel=1e-3)
    assert pr["required_return_no_sip"] == round(((1_000_000 / 250_000) ** (12 / 60) - 1) * 100, 2)
    assert pr["required_return_no_sip"] > pr["required_return"]
    done = project(goal(target_amount=200_000))
    assert done["status"] == "achieved" and done["required_return"] is None and done["required_return_no_sip"] is None
    assert done["more_years"] is None and done["progress_pct"] == 100
    due = project(goal(target_date="2025-06-01"))
    assert due["months_left"] == 0 and due["phase"] == "Due" and due["required_return"] is None


def test_scenarios_more_years_path_band_and_phase():
    pr = project(goal())
    low, mid, high = pr["scenarios"]
    assert [s["label"] for s in pr["scenarios"]] == ["Low", "Expected", "High"]
    assert mid["return_pct"] == pr["expected_return"] and mid["final"] == pr["projected"]
    assert low["return_pct"] == round(pr["expected_return"] - 1.5, 2) and high["return_pct"] == round(pr["expected_return"] + 1.5, 2)
    assert low["final"] < mid["final"] < high["final"]
    assert isinstance(pr["more_years"], int) and pr["more_years"] >= 1
    assert goals._fv(250_000, 5_000, 60 + 12 * pr["more_years"], pr["expected_return"] / 100) >= 1_000_000
    assert goals._fv(250_000, 5_000, 60 + 12 * (pr["more_years"] - 1), pr["expected_return"] / 100) < 1_000_000
    assert len(pr["path"]) == 6 and pr["path"][0]["date"] == "2026-01-01" and pr["path"][-1]["date"] == "2031-01-01"
    for p in pr["path"][1:]:
        assert p["low"] < p["projected"] < p["high"] and p["contributed"] <= p["projected"]
    assert pr["path"][-1]["low"] == low["final"] and pr["path"][-1]["high"] == high["final"]
    assert pr["phase"] == "Balancing"
    assert project(goal(target_date="2040-01-01"))["phase"] == "Growth"
    assert project(goal(target_date="2027-06-01"))["phase"] == "Preserving"


# ── funding ──

def test_funding_claims_and_by_holding():
    car = {"id": 4, "name": "Car", "allocation": {d.SEG_COMMODITY: 50}, "holdings": []}
    f = goals.funding_summary([goal(), car], SEGS, POS, None)
    assert f["total"] == 450_000
    assert f["earmarked"] == [{"goal_id": 3, "name": "House", "amount": 250_000}, {"goal_id": 4, "name": "Car", "amount": 25_000}]
    assert f["free"] == f["unassigned_value"] == 175_000 and f["over_allocated"] == []
    assert f["claims"] == {1: [{"goal_id": 3, "name": "House", "pct": 50.0}], 2: [{"goal_id": 3, "name": "House", "pct": 100.0}],
                           4: [{"goal_id": 3, "name": "House", "pct": 100.0}]}
    assert f["by_holding"] == [{"instrument_id": 1, "name": "Holding 1", "value": 300_000, "claimed_pct": 50.0, "free_pct": 50.0},
                               {"instrument_id": 2, "name": "Holding 2", "value": 100_000, "claimed_pct": 100.0, "free_pct": 0.0},
                               {"instrument_id": 3, "name": "Holding 3", "value": 50_000, "claimed_pct": 0.0, "free_pct": 100.0}]
    # a cushion holding is not earmarked twice
    c = goals.funding_summary([goal()], SEGS, POS, {"instrument_ids": [2]})
    assert c["cushion"]["amount"] == 100_000 and c["earmarked"][0]["amount"] == 150_000 and c["free"] == 200_000


def test_legacy_funding_rows_keep_their_shape():
    one = [{"id": 11, "name": "House", "allocation": {d.SEG_EQ_IN: 50}}]
    f = goals.funding_summary(one, SEGS, POS, None)
    assert f["earmarked"] == [{"goal_id": 11, "name": "House", "amount": 150_000}] and f["claims"] == {}
    assert f["free"] == 300_000 and all(h["claimed_pct"] == 0 and h["free_pct"] == 100 for h in f["by_holding"])
    assert set(goals.funding_summary([], [], None, None)) == {"total", "cushion", "earmarked", "free", "unassigned_value",
                                                              "over_allocated", "claims", "by_holding"}


# ── the legacy path is unchanged ──

def test_legacy_allocation_goals_project_as_before():
    segs = [{"segment": d.SEG_MF, "value": 100_000}]
    g = {"id": 3, "name": "House", "target_amount": 2_000_000, "target_date": "2036-01-01", "monthly_contribution": 0,
         "allocation": {d.SEG_MF: 100}}
    plain = goals.project_goal(g, segs, today=TODAY, sims=50)
    # the values test_goals.py::test_positions_split_debt_funds_onto_mf_debt expects
    assert plain["volatility"] == 15.0 and plain["expected_return"] == 11.0 and plain["current"] == 100_000
    assert plain["target"] == 2_000_000 and plain["inflation_pct"] == 6.0 and plain["holdings_count"] == 0
    assert plain["xirr"] is None and plain["monthly_now"] == 0 and plain["unmapped"] is False
    assert plain["mix"] == {"equity": 100.0, "debt": 0.0, "alternate": 0.0}
    assert set(plain["assumptions"]) == {"return_pct", "typical_pct", "volatility_pct", "inflation_pct", "basis", "hash"}
    held = [pos(5, d.SEG_FD, 200_000, rate=7.75)]
    fd = goals.project_goal({**g, "allocation": {d.SEG_FD: 100}}, [{"segment": d.SEG_FD, "value": 200_000}],
                            today=TODAY, sims=50, positions=held)
    assert fd["expected_return"] == 7.75 and fd["mix"] == {"equity": 0.0, "debt": 100.0, "alternate": 0.0}


# ── the Dashboard summary row ──

def test_answers_goal_rows_carry_the_inflated_target_and_the_sip_used():
    g = goal(today_money=1, inflation_pct=7)
    g["projection"] = project(g, overrides={"sip": 9_000})
    (row,) = an.goal_rows([g], None)
    assert row["target"] == g["projection"]["target"] == round(1_000_000 * 1.07 ** 5, 2)
    assert row["monthly_now"] == 9_000 and row["current"] == 250_000
    assert row["probability"] == g["projection"]["probability"] and row["progress_pct"] == g["projection"]["progress_pct"]
    assert row["extra"] == an.round_up(g["projection"]["required_sip"] - 9_000)
    # an older projection without the Phase 3 keys still works
    old = {"id": 1, "name": "School", "target_amount": 400_000, "target_date": "2038-01-01", "monthly_contribution": 5_000,
           "projection": {"status": "on_track", "required_sip": 3000, "current": 100_000, "p50": 460_000, "linked_monthly": 0,
                          "probability": 90, "progress_pct": 25}}
    (row,) = an.goal_rows([old], None)
    assert row["target"] == 400_000 and row["monthly_now"] == 5_000 and row["extra"] == 0


# ── through the API ──

H = auth(USER, "user")


def test_goals_api_serves_the_phase3_projection(client):
    day = (date.today() - timedelta(days=300)).isoformat()
    r = client.post("/api/transactions", headers=H, json={"type": "BUY", "date": day, "quantity": 10, "amount": 35_000,
                                                          "instrument": {"asset_class": "equity", "name": "TCS", "market": "India"}})
    assert r.status_code == 201, r.json
    tcs = r.json["instrument_id"]
    r = client.post("/api/goals", headers=H, json={"name": "House", "target_amount": 1_000_000, "today_money": True, "inflation_pct": 6,
                                                  "target_date": (date.today() + timedelta(days=5 * 365)).isoformat(),
                                                  "monthly_contribution": 2_000, "step_up_pct": 10,
                                                  "holdings": [{"instrument_id": tcs, "pct": 40}]})
    assert r.status_code == 201, r.json
    (g,) = client.get("/api/goals", headers=H).json
    p = g["projection"]
    for k in ("target", "target_today", "mix", "monthly_now", "monthly_detected", "sip_mismatch", "scenarios", "required_return",
              "more_years", "unmapped", "phase", "xirr_covers", "holdings_count", "gain", "invested", "day_change"):
        assert k in p, k
    assert p["holdings_count"] == 1 and p["current"] == pytest.approx(0.4 * 35_000) and p["invested"] == 14_000
    assert p["target"] > p["target_today"] == 1_000_000 and p["step_up_pct"] == 10 and p["phase"] == "Balancing"
    assert p["mix"] == {"equity": 100.0, "debt": 0.0, "alternate": 0.0} and p["xirr_covers"] == {"with_flows": 1, "total": 1}
    assert p["path"][0].keys() >= {"date", "projected", "low", "high", "contributed"}
    w = client.get(f"/api/goals/{g['id']}/project?sip=9000&return_pct=15", headers=H).json
    assert w["monthly_now"] == 9_000 and w["expected_return"] == 15.0 and w["contribution_source"] == "override"
    f = client.get("/api/goals/funding", headers=H).json
    assert f["claims"] == {str(tcs): [{"goal_id": g["id"], "name": "House", "pct": 40.0}]}
    assert f["by_holding"][0]["claimed_pct"] == 40.0 and f["unassigned_value"] == f["free"]
    (row,) = client.get("/api/answers", headers=H).json["goals"]
    assert row["target"] == p["target"] and row["monthly_now"] == 2_000
