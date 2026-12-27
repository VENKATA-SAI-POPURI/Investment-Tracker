"""Forecasting, risk, allocation lab and SIP plans: offline unit tests plus API round trips."""
import math
import random
from datetime import date, timedelta

import pytest

from tracker import domain as d
from tracker import prices as px
from tracker.analytics import assumptions as A
from tracker.analytics import forecast


def walk(start_price: float, days: int, drift: float = 0.0005, vol: float = 0.015, seed: int = 1, end: date | None = None):
    """Weekday closes ending today (or `end`), a geometric random walk."""
    rng = random.Random(seed)
    end = end or date.today()
    out, p = [], start_price
    day = end - timedelta(days=int(days * 1.45))
    while day <= end:
        if day.weekday() < 5:
            p *= math.exp(rng.gauss(drift, vol))
            out.append((day.isoformat(), round(p, 4)))
        day += timedelta(days=1)
    return out


PORT = {"totals": {"value": 160000}, "segments": [
    {"segment": d.SEG_EQ_IN, "value": 90000}, {"segment": d.SEG_EQ_US, "value": 20000},
    {"segment": d.SEG_FD, "value": 50000}, {"segment": d.SEG_EPF, "value": 0}]}


# ── quant ──


# ── forecast ──


def test_projection_blends_own_record_when_history_is_long_enough():
    base = forecast.blended_assumptions(PORT["segments"], None)
    own = forecast.blended_assumptions(PORT["segments"], {"days": 1000, "twr_annualised": 25.0, "volatility": 30.0})
    assert own["mu"] > base["mu"] and own["sigma"] > base["sigma"] and "record" in own["basis"]
    short = forecast.blended_assumptions(PORT["segments"], {"days": 300, "twr_annualised": 25.0, "volatility": 30.0})
    assert short["mu"] == base["mu"]
    # the blend is 70/30 with the record, clamped (25% and 35% at most)
    hot = forecast.blended_assumptions(PORT["segments"], {"days": 1000, "twr_annualised": 80.0, "volatility": 90.0})
    assert hot["mu"] == pytest.approx(0.7 * base["mu"] + 0.3 * 0.25) and hot["sigma"] == pytest.approx(0.7 * base["sigma"] + 0.3 * 0.35)
    assert hot["own"] == {"return_pct": 25.0, "volatility_pct": 35.0}


def test_blended_assumptions_come_from_the_book():
    """§6.13 P1: μ and σ are mu_sigma over Book keys; segment weights against the default Book without positions."""
    a = forecast.blended_assumptions(PORT["segments"], None)
    w = {d.SEG_EQ_IN: 90 / 160, d.SEG_EQ_US: 20 / 160, d.SEG_FD: 50 / 160}   # the empty EPF segment is left out
    mu, sigma = A.mu_sigma(w, A.effective_book(None))
    assert a["weights"] == pytest.approx(w) and a["mu"] == pytest.approx(mu) and a["sigma"] == pytest.approx(sigma)
    assert a["basis"] == "segment mix" and a["hash"] == A.book_hash(A.effective_book(None))
    assert a["typical_pct"] == pytest.approx(A.typical(mu, sigma) * 100, abs=0.01)
    # σ never drops below the 2% floor, even for an all-EPF portfolio (Book σ 0.5%)
    epf = forecast.blended_assumptions([{"segment": d.SEG_EPF, "value": 100000}], None)
    assert epf["sigma"] == 0.02 and epf["mu"] == pytest.approx(0.0825)
    # no holdings at all: a diversified mutual fund (the Book row), never a local copy of the numbers
    empty = forecast.blended_assumptions([], None)
    assert (empty["mu"], empty["sigma"]) == A.ASSUMPTIONS[d.SEG_MF] and empty["mix"] == {}


def _mf(iid, name, category, value, tax_class=d.TAX_EQUITY):
    return {"id": iid, "asset_class": d.MUTUAL_FUND, "segment": d.SEG_MF, "name": name, "category": category,
            "tax_class": tax_class, "value": value, "is_open": True}


def _fd_pos(iid, value, rate):
    return {"id": iid, "asset_class": d.FIXED_DEPOSIT, "segment": d.SEG_FD, "name": f"FD {iid}", "value": value,
            "rate": rate, "is_open": True}


def _book_port():
    """A port with positions: an equity fund, a debt fund, Indian equity and an FD at 8%."""
    pos = [_mf(1, "Flexi cap", "Equity: Flexi Cap", 60000), _mf(2, "Short duration", "Debt: Short Duration", 40000, d.TAX_DEBT),
           {"id": 3, "asset_class": d.EQUITY, "segment": d.SEG_EQ_IN, "name": "ITC", "value": 100000, "is_open": True},
           _fd_pos(4, 50000, 8.0)]
    segs = [{"segment": d.SEG_MF, "value": 100000}, {"segment": d.SEG_EQ_IN, "value": 100000}, {"segment": d.SEG_FD, "value": 50000}]
    return {"totals": {"value": 250000}, "segments": segs, "positions": pos}


def _half_fd_port():
    """₹5 L Indian equity (Book μ 12%) and a ₹5 L FD at 7% maturing after any horizon here: the mix is 9.5%, and δ's
    ±5-point cap on the half that is market-linked stops the simulation at 12.0%."""
    pos = [{"id": 1, "asset_class": d.EQUITY, "segment": d.SEG_EQ_IN, "name": "Eq", "value": 500000, "is_open": True},
           {**_fd_pos(2, 500000, 7.0), "maturity_date": "2060-01-01"}]
    segs = [{"segment": d.SEG_EQ_IN, "value": 500000}, {"segment": d.SEG_FD, "value": 500000}]
    return {"totals": {"value": 1e6}, "segments": segs, "positions": pos}


def test_retirement_uses_one_sip_basis_for_the_whole_payload():
    """Wave-6 review (K9's rule): the plans replace the SIP only when the params name no monthly_sip, and the
    deterministic figures follow the same basis as the chances."""
    today = date(2026, 11, 14)
    port = {"totals": {"value": 2e6}, "segments": [{"segment": d.SEG_EQ_IN, "value": 2e6}],
            "positions": [{"id": 1, "asset_class": d.EQUITY, "segment": d.SEG_EQ_IN, "name": "Eq", "value": 2e6, "is_open": True}]}
    base = {"current_age": 35, "retire_age": 60, "life_expectancy": 85, "monthly_expenses": 60000}
    plan = [{"id": 1, "name": "Eq SIP", "instrument_id": 1, "amount": 30000, "frequency": "monthly", "day_of_month": 5,
             "active": 1, "start_date": "2026-01-05", "step_up_pct": 0}]
    keys = ("projected", "gap", "probability", "probability_lasts", "status", "required_sip")

    typed = forecast.retirement_plan(port, None, {**base, "monthly_sip": 50000}, today=today, sims=400)
    for sips in ([], plan):           # a typed monthly_sip wins over the plans, empty or not
        r = forecast.retirement_plan(port, None, {**base, "monthly_sip": 50000}, today=today, sims=400, sips=sips)
        assert r["flows_basis"] == "input" and r["inputs"]["monthly_sip"] == 50000
        assert [r[k] for k in keys] == [typed[k] for k in keys]

    planned = forecast.retirement_plan(port, None, base, today=today, sims=400, sips=plan)
    lump = forecast.retirement_plan(port, None, {**base, "monthly_sip": 30000}, today=today, sims=400)
    assert planned["flows_basis"] == "plans" and planned["inputs"]["monthly_sip"] == 30000
    assert planned["projected"] == lump["projected"] and planned["gap"] == lump["gap"]   # deterministic: the plans' total
    assert planned["probability"] == pytest.approx(lump["probability"], abs=3)
    nothing = forecast.retirement_plan(port, None, base, today=today, sims=400, sips=[])
    assert nothing["inputs"]["monthly_sip"] == 0 and nothing["projected"] < planned["projected"]


def _beta_port():
    """Two Indian stocks, an equity fund, a debt fund, a US stock and an FD."""
    pos = [{"id": 11, "asset_class": d.EQUITY, "segment": d.SEG_EQ_IN, "name": "High beta", "value": 100000, "is_open": True},
           {"id": 12, "asset_class": d.EQUITY, "segment": d.SEG_EQ_IN, "name": "Low beta", "value": 100000, "is_open": True},
           _mf(13, "Flexi cap", "Equity: Flexi Cap", 50000), _mf(14, "Short duration", "Debt: Short Duration", 40000, d.TAX_DEBT),
           {"id": 15, "asset_class": d.EQUITY, "segment": d.SEG_EQ_US, "market": "USA", "name": "Apple", "value": 30000, "is_open": True},
           _fd_pos(16, 80000, 7.5)]
    segs = [{"segment": d.SEG_EQ_IN, "value": 200000}, {"segment": d.SEG_MF, "value": 90000}, {"segment": d.SEG_EQ_US, "value": 30000},
            {"segment": d.SEG_FD, "value": 80000}]
    return {"totals": {"value": 400000}, "segments": segs, "positions": pos}


RETIRE = {"current_age": 35, "retire_age": 60, "life_expectancy": 85, "monthly_expenses": 50000, "monthly_sip": 20000, "return_pct": 10}


def test_retirement_plan_corpus_required_sip_and_fire():
    rp = forecast.retirement_plan(PORT, None, RETIRE)
    assert rp["years_to_retire"] == 25 and rp["retirement_years"] == 25
    assert rp["monthly_expenses_at_retirement"] == pytest.approx(50000 * 1.06 ** 25, rel=1e-6)
    # annuity-due: W₁ × ä_n at the real post-retirement rate, withdrawals at the start of each year
    w1 = 12 * 50000 * 1.06 ** 25
    real = 1.07 / 1.06 - 1
    assert rp["first_year_withdrawal"] == pytest.approx(w1, rel=1e-6)
    assert rp["corpus_needed"] == pytest.approx(w1 * (1 - (1 + real) ** -25) / real * (1 + real), rel=1e-6)
    assert rp["corpus_needed"] > rp["monthly_expenses_at_retirement"] * 12 * 15
    # the required SIP reaches the corpus in 75 of 100 futures, so above the SIP that reaches it on the mean path
    assert forecast._fv(160000, rp["required_sip"], 0.10, 300) > rp["corpus_needed"]
    assert rp["required_sip_typical"] < rp["required_sip"]
    assert forecast._fv(160000, rp["required_sip_typical"], 0.10, 300) > rp["corpus_needed"]  # mean > typical
    assert rp["fire"]["number"] == pytest.approx(50000 * 12 / 0.035)
    assert rp["path"][0]["age"] == 35 and rp["path"][-1]["age"] == 85 and rp["path"][25]["phase"] == "retired"
    assert rp["path"][24]["phase"] == "saving" and rp["sims"] == 1000
    # status follows the probability band, never the gap
    assert rp["status"] == A.status_for(rp["probability"])
    rich = forecast.retirement_plan({"totals": {"value": 5e7}, "segments": [{"segment": d.SEG_FD, "value": 5e7}]}, None,
                                    {"current_age": 50, "retire_age": 55, "monthly_expenses": 40000})
    assert rich["status"] == "on_track" and rich["probability"] >= 75
    assert rich["fire"]["coasting"] and rich["runs_out_at"] is None


def test_retirement_corpus_needed_drains_to_zero_at_life_expectancy():
    rp = forecast.retirement_plan(PORT, None, RETIRE)
    w1, n = rp["first_year_withdrawal"], rp["retirement_years"]
    balances = forecast._drawdown(rp["corpus_needed"], w1, 0.06, 0.07, n)
    assert len(balances) == n + 1 and abs(balances[-1]) < 1
    assert all(c > 0 for c in balances[:-1])
    # zero real return: ä_n = n
    assert forecast.annuity_due_factor(0.0, 20) == 20
    flat = forecast._drawdown(12 * 20 * 1000.0, 12000.0, 0.05, 0.05, 20)
    assert abs(flat[-1]) < 1


def test_retirement_path_is_monthly_and_meets_projected_at_retire_age():
    rp = forecast.retirement_plan(PORT, None, {**RETIRE, "step_up_pct": 10})
    at = next(r for r in rp["path"] if r["age"] == 60)
    assert at["corpus"] == pytest.approx(rp["projected"], rel=0.005)
    assert rp["projected"] == pytest.approx(forecast._fv(160000, 20000, 0.10, 300, 0.10), rel=1e-9)
    # drawdown rows follow C_{k+1} = (C_k − W_k)(1 + r)
    retired = [r for r in rp["path"] if r["phase"] == "retired"]
    for a, b in zip(retired, retired[1:]):
        if b["corpus"] > 0:
            assert b["corpus"] == pytest.approx((a["corpus"] - a["expenses"]) * 1.07, abs=1)
    assert retired[-1]["expenses"] == 0  # no withdrawal at life expectancy


def test_retirement_runs_out_at_first_negative_balance():
    lean = forecast.retirement_plan(PORT, None, {**RETIRE, "monthly_sip": 1000, "life_expectancy": 90})
    assert lean["runs_out_at"] is not None and 60 < lean["runs_out_at"] <= 90
    first_zero = next(r["age"] for r in lean["path"] if r["phase"] == "retired" and r["corpus"] == 0)
    assert lean["runs_out_at"] == first_zero
    assert lean["status"] == "off_track"


def test_retirement_status_comes_from_probability():
    """K10: status follows the lower of reaching the corpus and the money lasting, never the gap."""
    seen = set()
    for sip in (5000, 30000, 60000, 90000, 150000, 300000):
        rp = forecast.retirement_plan(PORT, None, {**RETIRE, "monthly_sip": sip})
        prob = min(rp["probability"], rp["probability_lasts"])
        assert rp["status"] == A.status_for(prob)
        assert (rp["status"] == "on_track") == (prob >= 75)
        assert (rp["status"] == "at_risk") == (40 <= prob < 75)
        assert (rp["status"] == "off_track") == (prob < 40)
        seen.add(rp["status"])
    assert seen == {"on_track", "at_risk", "off_track"}
    # projected meets the corpus at the mean, yet the typical future falls short: not "on track"
    req = forecast.retirement_plan(PORT, None, RETIRE)["required_sip_typical"]
    at_mean = forecast.retirement_plan(PORT, None, {**RETIRE, "monthly_sip": req + 1})
    assert at_mean["gap"] <= 0 and at_mean["probability"] < 75 and at_mean["status"] != "on_track"
    assert [A.status_for(p) for p in (74.9, 75, 39.9, 40)] == ["at_risk", "on_track", "off_track", "at_risk"]
    # only without a probability does the status fall back to the gap
    no_mc = forecast.retirement_plan(PORT, None, RETIRE, sims=0)
    assert no_mc["probability"] is None and no_mc["status"] == ("on_track" if no_mc["gap"] <= 0 else
                                                                "at_risk" if no_mc["projected"] >= 0.75 * no_mc["corpus_needed"]
                                                                else "off_track")


@pytest.mark.parametrize("step_up,sip", [(0, 20000), (10, 20000), (0, 0)])
def test_retirement_required_sip_is_exact_on_the_same_draws(step_up, sip):
    """K10 (replaces the D3 75 ± 8 cross-check): the accumulation is linear in the SIP on every path, so the
    required SIP is the exact 75th percentile of the per-path need. At it the engine's own probability is ≥ 75,
    at ₹100 less it is < 75; the typical SIP is the 50th percentile, so it lands on at least half the paths."""
    params = {**RETIRE, "step_up_pct": step_up, "monthly_sip": sip}
    rp = forecast.retirement_plan(PORT, None, params)
    req, typ = rp["required_sip"], rp["required_sip_typical"]
    assert req == math.ceil(req) and typ == math.ceil(typ) and req > typ > 0
    at = forecast.retirement_plan(PORT, None, {**params, "monthly_sip": req})
    below = forecast.retirement_plan(PORT, None, {**params, "monthly_sip": req - 100})
    assert at["probability"] >= 75 and below["probability"] < 75
    # the need does not depend on the SIP the plan already has (same draws, same routing)
    assert at["required_sip"] == req and below["required_sip"] == req
    assert forecast.retirement_plan(PORT, None, {**params, "monthly_sip": typ})["probability"] >= 50
    assert at["status"] == A.status_for(min(at["probability"], at["probability_lasts"]))


def _zero_growth(monkeypatch):
    """Every Book row at μ = 0, σ = 0 (the simulation is then deterministic)."""
    for k in list(A.ASSUMPTIONS):
        monkeypatch.setitem(A.ASSUMPTIONS, k, (0.0, 0.0))
    monkeypatch.setattr(A, "P2P_LOSS", 0.0)


def test_retirement_lasting_is_never_likelier_than_reaching_with_zero_growth(monkeypatch):
    """K10: with σ = 0 and μ = 0, money that reaches a corpus sized for 7% growth cannot last 25 years of
    inflating withdrawals, so probability_lasts ≤ probability, and status follows the lower one."""
    _zero_growth(monkeypatch)
    port = {"totals": {"value": 1e6}, "segments": [{"segment": d.SEG_EQ_IN, "value": 1e6}]}
    for sip in (0, 50000, 200000, 400000):
        rp = forecast.retirement_plan(port, None, {**RETIRE, "monthly_sip": sip, "return_pct": 0}, sims=200)
        assert rp["probability"] in (0.0, 100.0) and rp["probability_lasts"] in (0.0, 100.0)   # σ = 0: one path
        assert rp["probability_lasts"] <= rp["probability"]
        assert rp["status"] == A.status_for(min(rp["probability"], rp["probability_lasts"]))
    reached = forecast.retirement_plan(port, None, {**RETIRE, "monthly_sip": 400000, "return_pct": 0}, sims=200)
    assert reached["probability"] == 100 and reached["probability_lasts"] == 0 and reached["status"] == "off_track"


def test_retirement_far_above_the_need_lasts_and_a_tiny_corpus_runs_out():
    rich = forecast.retirement_plan({"totals": {"value": 5e8}, "segments": [{"segment": d.SEG_EQ_IN, "value": 5e8}]}, None,
                                    {"current_age": 50, "retire_age": 55, "monthly_expenses": 40000}, sims=400)
    assert rich["probability"] == 100 and rich["probability_lasts"] == 100 and rich["depletion_age_p10"] is None
    assert rich["status"] == "on_track"
    tiny = forecast.retirement_plan(PORT, None, {**RETIRE, "monthly_sip": 0}, sims=400)
    assert tiny["probability_lasts"] < 10 and tiny["depletion_age_p10"] is not None
    assert 60 <= tiny["depletion_age_p10"] < 85 and tiny["status"] == "off_track"
    # path bands: one row per age from today to life expectancy, ordered
    bands = tiny["path_bands"]
    assert [b["age"] for b in bands] == list(range(35, 86))
    assert all(b["p10"] <= b["p50"] <= b["p90"] for b in bands)
    assert bands[-1]["p50"] == 0                           # the typical future ran out before 85


def test_retirement_status_follows_the_minimum():
    """A plan that reaches its corpus but whose money does not last is not on track, whatever the probability.
    An optimistic 12% post-retirement return shrinks corpus_needed; the simulated retirement mix does not earn it."""
    rp = forecast.retirement_plan(PORT, None, {**RETIRE, "monthly_sip": 45000, "post_return_pct": 12}, sims=400)
    assert rp["probability"] >= 75 > rp["probability_lasts"]
    assert rp["status"] == "at_risk" == A.status_for(rp["probability_lasts"])
    assert rp["depletion_age_p10"] is not None and 60 < rp["depletion_age_p10"] < 85
    no_mc = forecast.retirement_plan(PORT, None, RETIRE, sims=0)
    assert no_mc["probability_lasts"] is None and no_mc["path_bands"] == [] and no_mc["engine"] is None


def test_retirement_epf_and_nps_are_product_facts_and_funding_ends_the_double_count():
    """K10: EPF and NPS join at retirement (40% of NPS buys a 6% annuity that offsets withdrawals); with funding
    the money used is EPF + NPS + the goal-free share of the rest, and `sources` says so."""
    pos = [{"id": 1, "asset_class": d.EQUITY, "segment": d.SEG_EQ_IN, "name": "ITC", "value": 600000, "cost": 400000, "is_open": True},
           {"id": 2, "asset_class": d.EPF, "segment": d.SEG_EPF, "name": "EPF", "value": 300000, "rate": 8.25, "is_open": True},
           {"id": 3, "asset_class": d.NPS, "segment": d.SEG_NPS, "name": "NPS", "value": 100000, "cost": 80000, "is_open": True}]
    segs = [{"segment": d.SEG_EQ_IN, "value": 600000}, {"segment": d.SEG_EPF, "value": 300000}, {"segment": d.SEG_NPS, "value": 100000}]
    port = {"totals": {"value": 1e6}, "segments": segs, "positions": pos}
    whole = forecast.retirement_plan(port, None, RETIRE, sims=400)
    assert whole["sources"] is None and whole["current"] == 1e6
    assert whole["annuity"]["share"] == 0.4 and whole["annuity"]["rate"] == 0.06 and whole["annuity"]["income_p50"] > 0
    # goals earmark 400k of the equity: free = 1e6 − 400k = 600k, of which EPF + NPS are 400k
    funding = {"total": 1e6, "free": 600000, "cushion": {"amount": 0}, "earmarked": [{"amount": 400000}]}
    funded = forecast.retirement_plan(port, None, RETIRE, sims=400, funding=funding)
    assert funded["sources"] == {"epf": 300000, "nps": 100000, "free": 200000, "excluded": 400000}
    assert funded["current"] == 600000 and funded["projected"] < whole["projected"]
    assert funded["probability"] <= whole["probability"] and funded["required_sip"] >= whole["required_sip"]
    # the deterministic outputs are the P0 ones, on the money used
    assert funded["corpus_needed"] == whole["corpus_needed"]
    assert funded["projected"] == pytest.approx(forecast._fv(600000, 20000, 0.10, 300), rel=1e-9)


def test_retirement_with_funding_leaves_out_plans_linked_to_a_goal():
    """Final pass: a plan linked to a goal funds that goal (K15), like the goal's earmarked money, so with `funding`
    retirement neither counts it nor lets /plan's gap subtract the same rupees twice. Without funding (the whole
    portfolio is used) every plan counts, as before."""
    segs = [{"segment": d.SEG_EQ_IN, "value": 1e6}]
    pos = [{"id": 1, "asset_class": d.EQUITY, "segment": d.SEG_EQ_IN, "name": "ITC", "value": 1e6, "cost": 8e5, "is_open": True}]
    port = {"totals": {"value": 1e6}, "segments": segs, "positions": pos}
    sips = [{"id": 1, "name": "Index", "segment": d.SEG_EQ_IN, "amount": 10000, "frequency": "monthly", "day_of_month": 5,
             "active": 1, "goal_id": None},
            {"id": 2, "name": "House", "segment": d.SEG_EQ_IN, "amount": 15000, "frequency": "monthly", "day_of_month": 5,
             "active": 1, "goal_id": 7}]
    params = {k: v for k, v in RETIRE.items() if k != "monthly_sip"}
    funding = {"total": 1e6, "free": 1e6, "cushion": {"amount": 0}, "earmarked": []}
    funded = forecast.retirement_plan(port, None, params, sims=200, funding=funding, sips=sips)
    assert funded["inputs"]["monthly_sip"] == 10000
    whole = forecast.retirement_plan(port, None, params, sims=200, sips=sips)
    assert whole["inputs"]["monthly_sip"] == 25000


def test_retirement_already_funded_needs_no_sip():
    rich = forecast.retirement_plan({"totals": {"value": 5e8}, "segments": [{"segment": d.SEG_FD, "value": 5e8}]}, None,
                                    {"current_age": 50, "retire_age": 55, "monthly_expenses": 40000})
    assert rich["required_sip"] == 0 and rich["required_sip_typical"] == 0 and rich["status"] == "on_track"


def test_retirement_age_must_be_after_current_age():
    for ret in (35, 30):
        with pytest.raises(ValueError, match="Retirement age must be after your current age"):
            forecast.retirement_plan(PORT, None, {**RETIRE, "retire_age": ret})


CF_TODAY = date(2026, 6, 15)


def _txn(i, iid, dt, typ, qty=None, amt=0.0, principal=None):
    return {"id": i, "instrument_id": iid, "date": dt, "type": typ, "quantity": qty, "amount": amt, "amount_fc": None,
            "principal": principal, "fees": None, "owner": "a"}


def _stock(iid=1, name="ITC"):
    return {"id": iid, "owner": "a", "asset_class": d.EQUITY, "name": name, "currency": "INR", "status": "active", "last_price": 400.0,
            "tax_class": d.TAX_EQUITY, "market": "India"}


def _payout_fd(iid, maturity):
    return {"id": iid, "owner": "a", "asset_class": d.FIXED_DEPOSIT, "name": f"FD {iid}", "currency": "INR", "status": "active",
            "rate": 7.0, "maturity_date": maturity, "tax_class": d.TAX_INCOME}


def _plan(pid, freq, amount, start, day=10, step=0, **kw):
    return {"id": pid, "name": f"Plan {pid}", "instrument_id": 1, "amount": amount, "frequency": freq, "day_of_month": day,
            "active": 1, "start_date": start, "end_date": None, "step_up_pct": step, **kw}


# The optimizer test that lived here moved to test_optimizer.py with the K14 expectations (AMENDMENTS K1, A2).


# ── API ──

@pytest.fixture
def offline_prices(monkeypatch):
    hist = {"TCS.NS": walk(3000, 800, seed=5), "INFY.NS": walk(1500, 800, seed=6), "^NSEI": walk(24000, 800, vol=0.009, seed=7),
            "USDINR=X": walk(84, 800, drift=0.0, vol=0.003, seed=8), "^CRSLDX": walk(22000, 800, vol=0.009, seed=9),
            "^GSPC": walk(5000, 800, vol=0.01, seed=10), "GOLDBEES.NS": walk(60, 800, vol=0.008, seed=11)}
    monkeypatch.setattr(px, "ensure_history", lambda db, syms, start, max_age_hours=12: {s: hist.get(s, []) for s in syms})
    monkeypatch.setattr(px, "history_fast", lambda db, syms, start, max_age_hours=12, on_refreshed=None: {s: hist.get(s, []) for s in syms})
    monkeypatch.setattr(px, "fetch_quotes", lambda syms, timeout=15: {s: None for s in syms})
    return hist


# ── the base Book in stress and cash flow (AMENDMENTS R4) ──

