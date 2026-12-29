"""Phase 4, contract E: the risk and benchmark-relative figures build_history adds — Sortino, the worst fall with its
dates, beta/alpha/r² against the chosen benchmark, up/down capture on monthly returns, coverage, rolling returns and
the series' drawdown and benchmark index. Everything runs on synthetic walks: no database, no network."""
from datetime import date, timedelta

import pytest

from conftest import USER, auth, walk
from tracker.analytics.history import build_history
from tracker.analytics.assumptions import RISK_FREE

TODAY = date(2026, 12, 28)
OWNER = "u@example.com"


def inst(iid, ac, name, **kw):
    base = {"id": iid, "owner": OWNER, "asset_class": ac, "name": name, "market": "India", "currency": "INR",
            "symbol": None, "last_price": None, "prev_close": None, "tax_class": None, "status": "active", "rate": None,
            "maturity_date": None, "notes": None}
    base.update(kw)
    return base


def txn(tid, iid, day, typ, amount, qty=None):
    return {"id": tid, "owner": OWNER, "instrument_id": iid, "date": day, "type": typ, "quantity": qty,
            "amount": amount, "amount_fc": None, "principal": None, "fees": None, "notes": None, "source": "manual"}


def bench(points, key="NIFTY50", currency="INR"):
    return {key: {"symbol": "^NSEI", "label": "Nifty 50", "currency": currency, "points": points}}


@pytest.fixture
def two_year_walk():
    """A fund whose price is the benchmark itself, bought at the first close of a two-year walk."""
    pts = walk(100, 500, drift=0.0006, vol=0.012, seed=21, end=TODAY)
    d0, p0 = pts[0]
    fund = inst(1, "equity", "Index fund", symbol="IDX.NS", tax_class="equity")
    txns = [txn(1, 1, d0, "BUY", round(100 * p0, 2), qty=100)]
    return [fund], txns, {"IDX.NS": pts}, bench(pts)


def history(two_year_walk, **kw):
    insts, txns, prices, bh = two_year_walk
    return build_history(insts, txns, prices, [], bh, today=TODAY, **kw)


def test_sortino_is_present_and_at_least_the_sharpe_on_a_rising_walk(two_year_walk):
    m = history(two_year_walk)["metrics"]
    assert m["sortino"] is not None and m["sharpe"] is not None
    assert m["sortino"] >= m["sharpe"]
    assert m["risk_free"] == 6.5


def test_sortino_on_a_known_series_only_counts_the_down_days():
    """Up 0.5% every trading day but two falls: the downside deviation is far below the total, so Sortino > Sharpe."""
    days, p, pts = [], 100.0, []
    day = TODAY - timedelta(days=420)
    while day <= TODAY:
        if day.weekday() < 5:
            p *= 0.97 if day.day in (10, 20) and day.month == 6 else 1.003
            pts.append((day.isoformat(), round(p, 4)))
        day += timedelta(days=1)
    fund = inst(1, "equity", "Steady", symbol="S.NS")
    h = build_history([fund], [txn(1, 1, pts[0][0], "BUY", 100 * pts[0][1], qty=100)], {"S.NS": pts}, [], {}, today=TODAY)
    m = h["metrics"]
    assert m["sortino"] > m["sharpe"] > 0
    assert m["worst_fall"]["depth_pct"] == pytest.approx(-3.0, abs=0.05)
    assert m["worst_fall"]["recovered"] is not None
    assert m["benchmark_key"] is None and m["beta"] is None and m["capture"] is None


def test_worst_fall_dates_are_ordered_and_match_max_drawdown(two_year_walk):
    m = history(two_year_walk)["metrics"]
    wf = m["worst_fall"]
    assert wf and wf["depth_pct"] == m["max_drawdown"] < 0
    assert wf["peak"] <= wf["trough"]
    if wf["recovered"] is not None:
        assert wf["trough"] <= wf["recovered"]
    # the window's current drawdown is 0 only when the fall was recovered
    if m["current_drawdown"] == 0:
        assert wf["recovered"] is not None


def test_a_portfolio_that_is_the_benchmark_has_beta_one_and_full_capture(two_year_walk):
    m = history(two_year_walk)["metrics"]
    assert m["benchmark_key"] == "NIFTY50"
    assert m["beta"] == pytest.approx(1.0, abs=0.02)
    assert m["r2_pct"] == pytest.approx(100.0, abs=0.5)
    assert m["alpha_pct"] == pytest.approx(0.0, abs=0.3)
    cap = m["capture"]
    assert cap["up"]["months"] > 0 and cap["down"]["months"] > 0
    assert cap["up"]["months"] + cap["down"]["months"] <= 26
    assert cap["up"]["pct"] == pytest.approx(100.0, abs=1.0)
    assert cap["down"]["pct"] == pytest.approx(100.0, abs=1.0)


def test_rolling_one_year_row_exists_for_a_two_year_walk(two_year_walk):
    h = history(two_year_walk)
    periods = [r["period"] for r in h["rolling"]]
    assert periods == ["1 year"]        # three and five years do not fit a two-year window
    r = h["rolling"][0]
    assert r["years"] == 1 and r["portfolio"]["starts"] > 200
    p, b = r["portfolio"], r["benchmark"]
    assert p["worst"] <= p["average"] <= p["best"]
    assert 0 <= p["made_money_pct"] <= 100 and 0 <= p["beat_risk_free_pct"] <= 100
    assert p["beat_risk_free_pct"] <= p["made_money_pct"]
    # the benchmark is the portfolio here, so the two sides agree
    assert b is not None and b["starts"] == p["starts"]
    assert b["average"] == pytest.approx(p["average"], abs=0.2)
    assert b["worst"] == pytest.approx(p["worst"], abs=0.2)


def test_rolling_is_empty_for_a_short_window(two_year_walk):
    assert history(two_year_walk, rng="6M")["rolling"] == []


def test_series_points_carry_drawdown_and_a_rebased_benchmark_index(two_year_walk):
    h = history(two_year_walk)
    s = h["series"]
    assert s[0]["bench_index"] == 1.0
    assert all(pt["drawdown"] <= 0 for pt in s)
    assert any(pt["drawdown"] == 0 for pt in s)
    assert any(pt["drawdown"] < 0 for pt in s)
    assert all(pt["bench_index"] is not None and pt["bench_index"] > 0 for pt in s)
    # the fund is the benchmark: its index and the benchmark's rebased price move together
    assert s[-1]["bench_index"] == pytest.approx(s[-1]["index"], rel=0.01)
    # the thinning rule is unchanged: step = days // 400, so a window under 800 days keeps every day
    assert len(s) == h["metrics"]["days"] + 1 < 800


def test_benchmark_annualised_is_the_yearly_return_over_the_window(two_year_walk):
    h = history(two_year_walk)
    b = h["benchmarks"][0]
    assert b["annualised"] is not None
    days = h["metrics"]["days"]
    want = ((1 + b["index_return"] / 100) ** (365 / days) - 1) * 100
    assert b["annualised"] == pytest.approx(want, abs=0.05)


def test_coverage_counts_priced_holdings_and_leaves_out_epf(two_year_walk):
    insts, txns, prices, bh = two_year_walk
    epf = inst(2, "epf", "EPF", rate=8.25)
    txns = txns + [txn(2, 2, (TODAY - timedelta(days=300)).isoformat(), "BUY", 50000)]
    m = build_history(insts + [epf], txns, prices, [], bh, today=TODAY)["metrics"]
    cov = m["coverage"]
    assert cov["priced"] == 1 and cov["total"] == 2
    assert cov["left_out"] == [{"id": 2, "name": "EPF"}]
    assert cov["value"] < cov["total_value"] and 0 < cov["value_pct"] < 100
    assert cov["value_pct"] == pytest.approx(cov["value"] / cov["total_value"] * 100, abs=0.01)


def test_the_benchmark_param_selects_the_key_used_for_beta(two_year_walk):
    insts, txns, prices, _ = two_year_walk
    other = walk(50, 500, vol=0.02, seed=99, end=TODAY)
    bh = {"GOLD": {"symbol": "GOLDBEES.NS", "label": "Gold", "currency": "INR", "points": other},
          **bench(prices["IDX.NS"])}
    first = build_history(insts, txns, prices, [], bh, today=TODAY)["metrics"]
    chosen = build_history(insts, txns, prices, [], bh, today=TODAY, benchmark="NIFTY50")["metrics"]
    assert first["benchmark_key"] == "GOLD" and chosen["benchmark_key"] == "NIFTY50"
    assert chosen["beta"] == pytest.approx(1.0, abs=0.02)
    assert first["beta"] != chosen["beta"] and first["r2_pct"] < 50


def test_usd_benchmark_is_valued_in_rupees(two_year_walk):
    insts, txns, prices, _ = two_year_walk
    fx = walk(84, 500, drift=0.0, vol=0.003, seed=8, end=TODAY)
    bh = {"SP500": {"symbol": "^GSPC", "label": "S&P 500 (in ₹)", "currency": "USD", "points": prices["IDX.NS"]}}
    h = build_history(insts, txns, prices, fx, bh, today=TODAY)
    # the same walk in dollars: the rupee version differs by the USD/INR move, so beta is near but not exactly 1
    assert h["metrics"]["benchmark_key"] == "SP500"
    assert h["metrics"]["beta"] == pytest.approx(1.0, abs=0.1)
    assert h["series"][0]["bench_index"] == 1.0
    assert h["benchmarks"][0]["annualised"] is not None


def test_performance_route_passes_the_benchmark_through(client, offline_prices):
    h = auth(USER, "user")
    client.post("/api/transactions", headers=h, json={
        "type": "BUY", "date": (TODAY - timedelta(days=500)).isoformat(), "quantity": 40, "amount": 120000,
        "instrument": {"asset_class": "equity", "name": "TCS", "market": "India", "symbol": "TCS.NS"}})
    p = client.get("/api/performance?benchmark=GOLD", headers=h).json
    m = p["metrics"]
    assert m["benchmark_key"] == "GOLD"
    assert m["beta"] is not None and m["r2_pct"] is not None and m["sortino"] is not None
    assert m["coverage"]["priced"] == 1 and m["coverage"]["total"] == 1 and m["coverage"]["value_pct"] == 100.0
    assert m["worst_fall"]["peak"] <= m["worst_fall"]["trough"]
    assert [r["period"] for r in p["rolling"]] == ["1 year"]
    assert p["series"][0]["bench_index"] == 1.0 and all(pt["drawdown"] <= 0 for pt in p["series"])
    assert client.get("/api/performance?benchmark=NIFTY50", headers=h).json["metrics"]["benchmark_key"] == "NIFTY50"
