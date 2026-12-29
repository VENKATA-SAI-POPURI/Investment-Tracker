"""The portfolio health score (analytics/health.py, Phase 3 contract F)."""
from datetime import date

import pytest

from tracker import domain as d
from tracker.analytics import health
from tracker.analytics import overview as ov
from tracker.analytics.portfolio import compute_portfolio

from demo_book import BENCH_HIST, FX_HIST, TODAY, USD_INR, book

KEYS = ("diversification", "discipline", "risk", "goals", "returns")


def pos(pid, name, value, ac=d.EQUITY, **kw):
    row = {"id": pid, "name": name, "value": value, "asset_class": ac, "category": None, "is_open": True,
           "has_price": ac in d.TRADABLE, "status": "active"}
    row.update(kw)
    return row


def port_of(*positions):
    return {"positions": list(positions), "totals": {"value": sum(p["value"] for p in positions)}}


def view_of(groups=(), diff=None, xirr=None, missing=()):
    return {"groups": list(groups), "market": {"diff": diff}, "totals": {"xirr": xirr, "missing_prices": list(missing)}}


def goal(status, paused=False):
    return {"id": 1, "name": "G", "status": "paused" if paused else "active", "projection": {"status": status}}


def by_key(h):
    return {c["key"]: c for c in h["components"]}


def test_shape_and_weights():
    h = health.score(port_of(pos(1, "A", 100)), view_of(), None, [], TODAY)
    assert set(h) == {"score", "grade", "components", "focus"}
    assert [c["key"] for c in h["components"]] == list(KEYS)
    assert [c["weight"] for c in h["components"]] == [25, 20, 20, 15, 20]
    for c in h["components"]:
        assert 0 <= c["score"] <= 100 and isinstance(c["score"], int)
        assert c["missing"] == pytest.approx(round(c["weight"] * (100 - c["score"]) / 100, 1))
        assert c["note"].strip()
    assert 0 <= h["score"] <= 100 and h["grade"] in ("Excellent", "Good", "Fair", "Needs care")


def test_single_holding_scores_diversification_low_and_is_the_focus():
    h = health.score(port_of(pos(1, "Only one", 500000)), view_of(), None, [], TODAY)
    c = by_key(h)["diversification"]
    assert c["score"] == 0 and c["missing"] == 25.0
    assert "1 holding" in c["note"] and "100%" in c["note"]
    assert h["focus"]["key"] == "diversification" and h["focus"]["note"] == c["note"]


def test_many_even_holdings_score_diversification_full():
    p = port_of(*[pos(i, f"H{i}", 1000) for i in range(1, 13)])
    c = by_key(health.score(p, view_of(), None, [], TODAY))["diversification"]
    assert c["score"] == 100 and "12 holdings act like about 12.0" in c["note"]


def test_weights_are_derived_from_value_not_a_weight_field():
    """Positions without "weight" (or with a stale one) still score by value."""
    p = port_of(pos(1, "Big", 9000, weight=1.0), pos(2, "Small", 1000, weight=99.0))
    c = by_key(health.score(p, view_of(), None, [], TODAY))["diversification"]
    assert "the largest is 90%" in c["note"] and c["score"] == 0


def test_closed_cash_and_wallet_positions_are_left_out():
    p = port_of(pos(1, "A", 1000), pos(2, "B", 1000), pos(3, "Gone", 5000, is_open=False),
                pos(4, "Rupees", 5000, ac=d.CASH), pos(5, "USD", 5000, ac=d.CASH, status="wallet"))
    c = by_key(health.score(p, view_of(), None, [], TODAY))["diversification"]
    assert "2 holdings act like about 2.0" in c["note"] and "50%" in c["note"]


def test_discipline_is_100_when_targets_are_met():
    groups = [{"key": d.GRP_EQ_IN, "gap": 0.0}, {"key": d.GRP_MF, "gap": 0.2}, {"key": d.GRP_EPF, "gap": None}]
    c = by_key(health.score(port_of(pos(1, "A", 100)), view_of(groups), None, [], TODAY))["discipline"]
    assert c["score"] == 100 and c["missing"] == 0.0 and c["note"] == "Your mix matches your targets."


def test_discipline_costs_four_points_a_point_of_gap():
    groups = [{"key": d.GRP_EQ_IN, "gap": 6.0}, {"key": d.GRP_MF, "gap": -4.0}]
    c = by_key(health.score(port_of(pos(1, "A", 100)), view_of(groups), None, [], TODAY))["discipline"]
    assert c["score"] == 60 and "10.0 points away" in c["note"]


def test_discipline_without_targets_is_neutral():
    groups = [{"key": d.GRP_EQ_IN, "gap": None}]
    c = by_key(health.score(port_of(pos(1, "A", 100)), view_of(groups), None, [], TODAY))["discipline"]
    assert c["score"] == 50 and c["note"] == "No targets set yet"


def test_no_goals_is_neutral_with_its_note():
    c = by_key(health.score(port_of(pos(1, "A", 100)), view_of(), None, [], TODAY))["goals"]
    assert c["score"] == 50 and c["note"] == "No goals yet" and c["missing"] == 7.5
    # only paused goals count as none
    c = by_key(health.score(port_of(pos(1, "A", 100)), view_of(), None, [goal("on_track", paused=True)], TODAY))["goals"]
    assert c["score"] == 50 and c["note"] == "No goals yet"


def test_goals_score_counts_on_track_and_unassigned_money():
    goals = [goal("on_track"), goal("achieved"), goal("off_track"), goal(None)]
    funding = {"total": 100000.0, "unassigned_value": 40000.0, "free": 40000.0}
    c = by_key(health.score(port_of(pos(1, "A", 100)), view_of(), funding, goals, TODAY))["goals"]
    # 2 of 4 on track → 35, and 60% assigned → 18
    assert c["score"] == 53 and c["note"] == "2 of 4 goals on track; ₹40,000 is not assigned to any goal."
    # without a funding summary the share on track is everything
    c = by_key(health.score(port_of(pos(1, "A", 100)), view_of(), None, goals, TODAY))["goals"]
    assert c["score"] == 50 and c["note"] == "2 of 4 goals on track."
    # the funding "free" key serves when unassigned_value is missing; nothing free → everything assigned
    c = by_key(health.score(port_of(pos(1, "A", 100)), view_of(), {"total": 100.0, "free": 0.0}, [goal("on_track")], TODAY))["goals"]
    assert c["score"] == 100 and c["note"] == "1 of 1 goal on track; everything is assigned to a goal."


def test_risk_penalises_unpriced_overdue_lending_and_an_extreme_equity_share():
    p = port_of(pos(1, "A", 50), pos(2, "B", 50))
    c = by_key(health.score(p, view_of(), None, [], TODAY))["risk"]
    assert c["score"] == 80 and c["note"] == "Equity is 100% of everything."   # 10 points above 90 → −20
    p = port_of(pos(1, "A", 1000, has_price=False), pos(2, "FD", 1000, ac=d.FIXED_DEPOSIT),
                pos(3, "Loan", 500, ac=d.P2P, outstanding=500, overdue_days=30, at_risk=0.0),
                pos(4, "Loan ok", 500, ac=d.P2P, outstanding=500, overdue_days=0, at_risk=0.0))
    c = by_key(health.score(p, view_of(missing=["A"]), None, [], TODAY))["risk"]
    # one unpriced −5; 500 of 3000 overdue = 16.7% → −83.3; equity 33% is inside the band
    assert c["score"] == 12
    assert c["note"] == "Equity is 33% of everything; 1 holding has no price; ₹500 of P2P lending is overdue or at risk."
    # an instrument-level equity share overrides the category default
    p = port_of(pos(1, "Hybrid", 100, ac=d.MUTUAL_FUND, category="Hybrid", equity_pct=10))
    c = by_key(health.score(p, view_of(), None, [], TODAY))["risk"]
    assert c["note"].startswith("Equity is 10% of everything") and c["score"] == 80   # 10 points below 20 → −20


def test_returns_use_the_market_gap_when_there_is_one():
    p = port_of(pos(1, "A", 100))
    c = by_key(health.score(p, view_of(diff=2.5, xirr=30.0), None, [], TODAY))["returns"]
    assert c["score"] == 70 and c["note"] == "Ahead of the market by 2.5 points a year on the same money."
    c = by_key(health.score(p, view_of(diff=-3.0), None, [], TODAY))["returns"]
    assert c["score"] == 48 and c["note"].startswith("Behind the market by 3.0 points")
    c = by_key(health.score(p, view_of(xirr=10.0), None, [], TODAY))["returns"]
    assert c["score"] == 80 and c["note"] == "Return a year is 10.0%; no market comparison yet."
    c = by_key(health.score(p, view_of(), None, [], TODAY))["returns"]
    assert c["score"] == 50 and c["note"] == "No return a year yet."


def test_overall_is_the_weighted_mean_and_the_grade_follows():
    groups = [{"key": d.GRP_EQ_IN, "gap": 0.0}]
    p = port_of(*[pos(i, f"H{i}", 1000) for i in range(1, 13)])
    h = health.score(p, view_of(groups, diff=10.0), {"total": 100.0, "free": 0.0}, [goal("on_track")], TODAY)
    # diversification 100, discipline 100, risk 80 (all equity), goals 100, returns 100
    assert h["score"] == round((100 * 25 + 100 * 20 + 80 * 20 + 100 * 15 + 100 * 20) / 100) == 96
    assert h["grade"] == "Excellent" and h["focus"]["key"] == "risk"
    assert health.grade_of(84.9) == "Good" and health.grade_of(70) == "Good" and health.grade_of(55) == "Fair" and health.grade_of(54) == "Needs care"


def test_empty_book_is_neutral_everywhere():
    h = health.score({"positions": [], "totals": {}}, view_of(), None, [], TODAY)
    assert [c["score"] for c in h["components"]] == [50, 50, 50, 50, 50] and h["score"] == 50 and h["grade"] == "Needs care"
    assert by_key(h)["diversification"]["note"] == "No holdings yet."


def test_scores_the_demo_book_through_the_real_overview():
    insts, txns = book()
    port = compute_portfolio(insts, txns, USD_INR, today=TODAY)
    view = ov.group_view(port, txns, {}, BENCH_HIST, FX_HIST, today=TODAY)
    h = health.score(port, view, None, [], TODAY)
    assert [c["key"] for c in h["components"]] == list(KEYS) and 0 <= h["score"] <= 100
    c = by_key(h)
    assert c["discipline"]["note"] == "No targets set yet" and c["goals"]["note"] == "No goals yet"
    assert c["diversification"]["score"] > 0 and "act like about" in c["diversification"]["note"]
    assert h["focus"]["key"] == max(h["components"], key=lambda x: x["missing"])["key"]
