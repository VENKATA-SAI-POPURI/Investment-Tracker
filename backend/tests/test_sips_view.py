"""The SIP page's read model (analytics.sips.view) and GET /sips."""
from datetime import date, timedelta

import pytest
from conftest import USER, auth

from tracker import domain as d
from tracker import smart
from tracker.analytics import sips as S

TODAY = date(2026, 11, 14)
H = auth(USER, "user")

INSTRUMENTS = [
    {"id": 7, "owner": USER, "name": "Index Fund", "asset_class": d.MUTUAL_FUND, "category": "Equity", "notes": "Folio 1234/56", "status": "active"},
    {"id": 8, "owner": USER, "name": "Flexi Cap", "asset_class": d.MUTUAL_FUND, "category": "Equity", "notes": None, "status": "active"},
    {"id": 9, "owner": USER, "name": "EPF", "asset_class": d.EPF, "category": None, "notes": None, "status": "active"},
    {"id": 10, "owner": USER, "name": "Gold ETF", "asset_class": d.COMMODITY, "category": None, "notes": None, "status": "active"},
]
GOALS = [{"id": 1, "owner": USER, "name": "House"}]


def plan(pid=1, **kw):
    base = {"id": pid, "owner": USER, "name": f"Plan {pid}", "instrument_id": 7, "segment": d.SEG_MF, "amount": 5000,
            "frequency": "monthly", "day_of_month": 5, "step_up_pct": None, "start_date": "2026-01-01", "end_date": None,
            "active": 1, "notes": None, "goal_id": 1, "created_at": "2026-01-01T09:00:00"}
    base.update(kw)
    return base


def buy(tid, iid, day, amount, **kw):
    return {"id": tid, "owner": USER, "instrument_id": iid, "type": d.BUY, "date": day, "amount": amount, "kind": None, **kw}


# three instalments of plan 1 (one older than 100 days), a lump sum, a three-month habit on fund 8, EPF plan 2
TXNS = [
    buy(1, 7, "2026-03-05", 5000), buy(2, 7, "2026-09-05", 5000), buy(3, 7, "2026-10-06", 5000), buy(4, 7, "2026-11-04", 5000),
    buy(5, 7, "2026-10-20", 50000),
    buy(6, 8, "2026-09-10", 3000), buy(7, 8, "2026-10-12", 3000), buy(8, 8, "2026-11-10", 3000),
    buy(9, 9, "2026-11-01", 2000),
]
PLANS = [plan(1), plan(2, instrument_id=9, segment=d.SEG_EPF, amount=2000, day_of_month=1, goal_id=None)]


@pytest.fixture
def v():
    return S.view(PLANS, INSTRUMENTS, TXNS, GOALS, TODAY)


def row(v, pid):
    return next(p for p in v["plans"] if p["id"] == pid)


# ── one plan ──

def test_a_plan_with_three_monthly_instalments(v):
    p = row(v, 1)
    assert (p["instalments"], p["last_instalment"], p["next_due"]) == (3, "2026-11-04", "2026-12-05")
    assert (p["monthly"], p["category"], p["folio"], p["group"]) == (5000.0, "Equity", "1234/56", d.GRP_MF)
    assert (p["equity_share"], p["goal_name"]) == (1.0, "House")


def test_the_instalment_window_is_the_one_the_add_screen_uses():
    assert S.BACK_DAYS == smart.BACK_DAYS
    late = [buy(1, 7, "2026-11-18", 5000)]                       # 13 days after the 5th: not that instalment
    assert row(S.view([plan()], INSTRUMENTS, late, GOALS, TODAY), 1)["instalments"] == 0
    early = [buy(1, 7, "2026-10-31", 5000)]                      # 5 days before the 5th: is
    p = row(S.view([plan()], INSTRUMENTS, early, GOALS, TODAY), 1)
    assert (p["instalments"], p["last_instalment"], p["next_due"]) == (1, "2026-10-31", "2026-12-05")
    weekly = plan(frequency="weekly", start_date="2026-11-02")  # Mondays; a BUY on Friday the 13th pays the 16th's
    p = row(S.view([weekly], INSTRUMENTS, [buy(1, 7, "2026-11-13", 500)], GOALS, TODAY), 1)
    assert (p["instalments"], p["last_instalment"], p["next_due"]) == (1, "2026-11-13", "2026-11-23")


def test_next_due_looks_sixty_two_days_ahead_and_a_quiet_plan_is_due_today_or_later():
    p = row(S.view([plan()], INSTRUMENTS, [], GOALS, TODAY), 1)
    assert (p["instalments"], p["last_instalment"], p["next_due"]) == (0, None, "2026-12-05")
    yearly = plan(frequency="yearly", start_date="2026-03-01")
    assert row(S.view([yearly], INSTRUMENTS, [], GOALS, TODAY), 1)["next_due"] is None
    ended = plan(end_date="2026-11-30")
    assert row(S.view([ended], INSTRUMENTS, [], GOALS, TODAY), 1)["next_due"] is None


def test_monthly_spreads_the_frequency_and_the_step_up():
    q = plan(frequency="quarterly", amount=3000)
    assert row(S.view([q], INSTRUMENTS, [], GOALS, TODAY), 1)["monthly"] == 1000.0
    up = plan(step_up_pct=10, start_date="2025-01-01")
    assert row(S.view([up], INSTRUMENTS, [], GOALS, TODAY), 1)["monthly"] == 5500.0


def test_a_plan_without_an_instrument_still_has_a_group_and_share():
    p = row(S.view([plan(instrument_id=None, segment=d.SEG_NPS)], INSTRUMENTS, [], GOALS, TODAY), 1)
    assert (p["group"], p["equity_share"], p["category"], p["folio"], p["instalments"]) == (d.GRP_OTHERS, 0.5, None, None, 0)


# ── a habit without a plan ──

def test_a_fund_bought_every_month_without_a_plan_is_detected(v):
    (h,) = v["detected"]
    assert (h["instrument_id"], h["name"], h["amount"], h["day_of_month"]) == (8, "Flexi Cap", 3000.0, 10)
    assert (h["last_instalment"], h["instalments"], h["next_due"], h["equity_share"]) == ("2026-11-10", 3, "2026-12-10", 1.0)


def test_a_planned_fund_and_an_irregular_one_are_not_detected(v):
    assert all(h["instrument_id"] != 7 for h in v["detected"])
    odd = [buy(1, 8, "2026-09-10", 3000), buy(2, 8, "2026-10-12", 30000), buy(3, 8, "2026-11-10", 3000)]
    assert S.view([], INSTRUMENTS, odd, GOALS, TODAY)["detected"] == []


def test_detected_next_due_clamps_to_the_month_end():
    ts = [buy(1, 8, "2026-11-30", 3000), buy(2, 8, "2026-10-30", 3000), buy(3, 8, "2026-09-30", 3000)]
    (h,) = S.view([], INSTRUMENTS, ts, GOALS, date(2026, 12, 14))["detected"]
    assert (h["day_of_month"], h["next_due"]) == (30, "2026-12-30")
    ts = [buy(1, 8, "2027-01-31", 3000), buy(2, 8, "2026-12-31", 3000), buy(3, 8, "2026-11-30", 3000)]
    (h,) = S.view([], INSTRUMENTS, ts, GOALS, date(2027, 2, 14))["detected"]
    assert h["next_due"] == "2027-02-28"


# ── lump sums ──

def test_a_lump_sum_is_a_manual_buy_and_not_an_instalment(v):
    assert v["manual_buys"] == {"count": 1, "amount": 50000.0, "months": 3}
    assert row(v, 1)["instalments"] == 3                      # the 50,000 on the 20th was not one of the 5th's


def test_manual_buys_leave_out_old_moves_cash_and_p2p():
    insts = INSTRUMENTS + [{"id": 11, "owner": USER, "name": "Lender", "asset_class": d.P2P, "status": "active"},
                           {"id": 12, "owner": USER, "name": "USD wallet", "asset_class": d.CASH, "status": "active"}]
    ts = [buy(1, 7, "2026-07-20", 50000), buy(2, 7, "2026-10-20", 50000, kind=d.KIND_MERGER),
          buy(3, 11, "2026-10-20", 500), buy(4, 12, "2026-10-20", 500), buy(5, 10, "2026-10-20", 7000)]
    assert S.view([], insts, ts, GOALS, TODAY)["manual_buys"] == {"count": 1, "amount": 7000.0, "months": 3}


# ── totals ──

def test_totals_and_by_goal_with_one_linked_and_one_unlinked_plan(v):
    assert v["totals"] == {"monthly": 7000.0, "yearly": 84000.0, "active": 2, "equity": 5000.0, "debt": 2000.0,
                           "alternate": 0.0, "not_earmarked": 2000.0}
    assert v["by_goal"] == [{"goal_id": 1, "name": "House", "monthly": 5000.0, "pct": 71.43},
                            {"goal_id": None, "name": "Not earmarked", "monthly": 2000.0, "pct": 28.57}]
    assert v["by_category"] == [{"category": "Equity", "monthly": 5000.0, "pct": 71.43},
                                {"category": "Uncategorised", "monthly": 2000.0, "pct": 28.57}]


def test_a_stopped_plan_is_listed_but_not_counted_and_gold_is_alternate():
    plans = [plan(1), plan(2, active=0, amount=9000), plan(3, instrument_id=10, segment=d.SEG_COMMODITY, amount=1000, goal_id=None)]
    v = S.view(plans, INSTRUMENTS, [], GOALS, TODAY)
    assert [p["id"] for p in v["plans"]] == [1, 2, 3] and row(v, 2)["monthly"] == 9000.0
    assert v["totals"] == {"monthly": 6000.0, "yearly": 72000.0, "active": 2, "equity": 5000.0, "debt": 0.0,
                           "alternate": 1000.0, "not_earmarked": 1000.0}
    assert v["by_goal"][-1] == {"goal_id": None, "name": "Not earmarked", "monthly": 1000.0, "pct": 16.67}


def test_an_empty_book_is_a_quiet_view():
    assert S.view([], [], [], [], TODAY) == {
        "plans": [], "detected": [], "manual_buys": {"count": 0, "amount": 0.0, "months": 3},
        "totals": {"monthly": 0.0, "yearly": 0.0, "active": 0, "equity": 0.0, "debt": 0.0, "alternate": 0.0, "not_earmarked": 0.0},
        "by_goal": [], "by_category": []}


# ── the equity share table ──

@pytest.mark.parametrize("ac, cat, share", [
    (d.MUTUAL_FUND, "Equity", 1.0), (d.MUTUAL_FUND, "ELSS", 1.0), (d.MUTUAL_FUND, None, 1.0),
    (d.MUTUAL_FUND, "Hybrid", 0.55), (d.MUTUAL_FUND, "Debt", 0.0), (d.MUTUAL_FUND, "Liquid", 0.0),
    (d.EQUITY, None, 1.0), (d.NPS, None, 0.5), (d.EPF, None, 0.0), (d.FIXED_DEPOSIT, None, 0.0),
    (d.P2P, None, 0.0), (d.COMMODITY, None, 0.0), (None, None, 0.0)])
def test_equity_share_table(ac, cat, share):
    assert S.equity_share(ac, cat) == share


# ── the route ──

def test_get_sips_is_the_full_view_and_start_more_carries_the_same_plans(client):
    first = date.today() - timedelta(days=2)
    body = {"type": "BUY", "date": first.isoformat(), "amount": 10000, "quantity": 100,
            "instrument": {"name": "Flexi Fund", "asset_class": "mutual_fund", "category": "Equity"}}
    iid = client.post("/api/transactions", headers=H, json=body).json["instrument_id"]
    r = client.post("/api/sips", headers=H, json={"instrument_id": iid, "amount": 10000, "day_of_month": min(first.day, 28),
                                                  "start_date": (first - timedelta(days=40)).isoformat()})
    assert r.status_code == 201
    v = client.get("/api/sips", headers=H).json
    assert set(v) == {"plans", "detected", "manual_buys", "totals", "by_goal", "by_category"}
    (p,) = v["plans"]
    assert (p["instalments"], p["last_instalment"], p["monthly"], p["equity_share"], p["goal_name"]) == (1, first.isoformat(), 10000.0, 1.0, None)
    assert p["next_due"] and p["next_due"] > first.isoformat()
    assert v["totals"]["monthly"] == 10000.0 and v["by_goal"] == [{"goal_id": None, "name": "Not earmarked", "monthly": 10000.0, "pct": 100.0}]
    assert v["manual_buys"] == {"count": 0, "amount": 0.0, "months": 3}
    assert client.get("/api/start/more", headers=H).json["sips"] == v["plans"]
