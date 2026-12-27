"""Forward-looking analysis: portfolio projection with SIPs, stress tests, a retirement planner and
the expected cash flows of the next twelve months.

Projections and retirement run on the plan engine v2, `simulate.run` (SPEC §6.13 P2, AMENDMENTS K8–K11):
a per-asset-class correlated Monte Carlo with common random numbers, SIPs routed to their own class and
deterministic FD, P2P and EPF ladders. The headline μ and σ still come from `blended_assumptions` (the
Assumption Book over the portfolio's Book keys, blended with the portfolio's own record once there are two
years of it, or a return override); each stochastic class is shifted and scaled so the mix matches them
(K9). Every number here is an estimate under stated assumptions, never a promise.

Every forward payload (projection, retirement, cash flow, stress) carries the §6.0 rule-2 block
(AMENDMENTS G5): `assumptions` {return_pct, typical_pct, volatility_pct, inflation_pct, basis, hash},
`honesty` and `note`. `hash` is `book_hash` of the Book the numbers came from: `rated_book(positions, book)`
when the payload had positions, else the base Book. Every engine takes keyword-only `book=` (AMENDMENTS R4), the
caller's `effective_book(settings)`; None is `effective_book(None)`, so existing calls reproduce their numbers.

Honesty (SPEC §1.9): the median (p50) is "typical", p10/p90 are the 1-in-10 bad and good cases, and the
mean (`expected`) is reported only as the average that the best cases pull up. Probabilities decide
status words (`assumptions.status_for`); a gap at the mean never does.

Imports (AMENDMENTS G3, K8): `assumptions`, `mc`, `plans` and `simulate` at module top, never `goals`.
`simulate` never imports this module.
"""
from __future__ import annotations

import math
from datetime import date

from .. import domain as d
from . import assumptions as A
from . import mc, plans
from . import simulate as S
from .assumptions import book_hash, book_key, effective_book, mu_sigma, rated_book, status_for, typical, weights_from_positions
from .portfolio import _f

# Re-exports (AMENDMENTS G4): one source in assumptions / plans, read here by older callers and tests.
INFLATION = A.INFLATION
P2P_LOSS = A.P2P_LOSS
HONESTY = A.HONESTY          # the {sims} template in p50 is formatted per payload
SIP_PER_MONTH = plans.SIP_PER_MONTH
# H16/K8: the one EPF monthly-contribution helper, shared by cash_flow_forecast and simulate's EPF ladder. It lives
# in simulate (which may not import this module) and is re-exported here under the name callers know.
epf_monthly_average = S.epf_monthly_average

MAX_YEARS = 40
REQUIRED_PROB = 0.75         # retirement's required_sip reaches the corpus in 75 of 100 futures (§6.5)
RETIREMENT_SEED = 7          # §6.0 rule 4
OWN_RECORD_DAYS = 730        # the portfolio's own record counts from two years of history
OWN_WEIGHT = 0.3             # ... pulling μ and σ 30% of the way towards it
SIGMA_FLOOR = 0.02


def _honesty(sims: int) -> dict:
    """assumptions.HONESTY with p50 formatted for the simulations used."""
    return {**HONESTY, "p50": HONESTY["p50"].format(sims=f"{int(sims or 0):,}")}


# Payloads with no simulated distribution (cash flow, stress) carry only the labels that apply to them.


def monthly_sip_total(sips: list[dict], today: date | None = None) -> float:
    """Monthly equivalent of the SIP plans running today: active, already started (a plan whose
    `start_date` is after today is excluded) and not yet ended."""
    today_s = (today or date.today()).isoformat()
    total = 0.0
    for s in sips:
        if not s.get("active", 1):
            continue
        start, end = str(s.get("start_date") or "")[:10], str(s.get("end_date") or "")[:10]
        if (start and start > today_s) or (end and end < today_s):
            continue
        total += _f(s.get("amount")) * SIP_PER_MONTH.get((s.get("frequency") or "monthly").lower(), 1)
    return round(total, 2)

# Segment shocks (fraction of value) for stress scenarios, loosely modelled on past episodes

# The market-exposed keys (stress `market_exposed_pct`). MF_DEBT is not one of them (G8). Recovery reads each
# key's μ from the Book; this map keeps the old name for those keys and holds the same numbers.


def _pct(v, n=1):
    return None if v is None else round(v * 100, n)


def _base(book: dict | None) -> dict:
    """The base Book an engine reads (AMENDMENTS R4): the caller's `effective_book(settings)`, else the default."""
    return book if book else effective_book(None)


def book_inflation_pct(book: dict | None) -> float:
    """The base Book's inflation in percent (R4: the default wherever the user named none); 6 by default."""
    raw = (book or {}).get("inflation_pct")
    try:
        return float(raw) if raw not in (None, "") else INFLATION * 100
    except (TypeError, ValueError):
        return INFLATION * 100


def _book_weights(segments: list[dict] | None, positions: list[dict] | None,
                  book: dict | None = None) -> tuple[dict[str, float], dict, str]:
    """(weights over Book keys summing to 1, the Book they are read against, source).

    With open valued positions: `weights_from_positions` (a debt fund lands on MF_DEBT) and
    `rated_book(positions, base)`, source 'holdings'. Otherwise the segment value weights and the base Book,
    source 'segments'. The base Book is `book` (R4: `effective_book(settings)`), else the default Book. A key the
    Book does not know is dropped before normalising, so it never dilutes μ.
    """
    base = _base(book)
    w = {k: v for k, v in (weights_from_positions(positions) if positions else {}).items() if k in A.ASSUMPTIONS}
    if w:
        book, source = rated_book(positions, base), "holdings"
    else:
        book, source = base, "segments"
        for s in segments or []:
            k, v = s.get("segment"), _f(s.get("value"))
            if k in A.ASSUMPTIONS and v > 0:
                w[k] = w.get(k, 0.0) + v
    tot = sum(w.values())
    return ({k: v / tot for k, v in w.items()} if tot > 0 else {}), book, source


def _row_of(book: dict, key: str) -> tuple[float, float]:
    """(μ, σ) of one key in a §6.1-shaped Book, as fractions (the default row when the Book lacks it)."""
    row = (book.get("segments") or {}).get(key)
    if row is None:
        return A.ASSUMPTIONS.get(key, A.ASSUMPTIONS[d.SEG_MF])
    return float(row.get("return_pct") or 0) / 100, float(row.get("vol_pct") or 0) / 100


def _fold(w: dict[str, float]) -> dict[str, float]:
    """Book-key weights reported by segment: MF_DEBT under 'Mutual Funds' (G5)."""
    out: dict[str, float] = {}
    for k, x in w.items():
        seg = d.SEG_MF if k == A.MF_DEBT else k
        out[seg] = out.get(seg, 0.0) + x
    return out


def _mix_rows(w: dict[str, float], book: dict) -> list[dict]:
    """Display rows by segment: weight, and return and volatility as the weighted mean of the keys folded in."""
    acc: dict[str, list[float]] = {}
    for k, x in w.items():
        mu, sg = _row_of(book, k)
        a = acc.setdefault(d.SEG_MF if k == A.MF_DEBT else k, [0.0, 0.0, 0.0])
        a[0] += x
        a[1] += x * mu
        a[2] += x * sg
    rows = [{"segment": seg, "weight_pct": round(x * 100, 1), "return_pct": round(m / x * 100, 1) if x else 0.0,
             "volatility_pct": round(s / x * 100, 1) if x else 0.0} for seg, (x, m, s) in acc.items()]
    return sorted(rows, key=lambda r: -r["weight_pct"])


def _block(mu: float, sigma: float, inflation: float, basis: str, book: dict) -> dict:
    """The §6.0 rule-2 assumptions block (G5)."""
    return {"return_pct": round(mu * 100, 2), "typical_pct": round(typical(mu, sigma) * 100, 2),
            "volatility_pct": round(sigma * 100, 2), "inflation_pct": round(inflation * 100, 2), "basis": basis,
            "hash": book_hash(book)}


def blended_assumptions(segments: list[dict], perf_metrics: dict | None = None, *,
                        positions: list[dict] | None = None, book: dict | None = None) -> dict:
    """Expected annual return (μ) and volatility (σ) for the whole portfolio, from the Assumption Book.

    - μ and σ are `assumptions.mu_sigma` over Book keys: `weights_from_positions(positions)` against
      `rated_book(positions, book)` when positions are given (FD, EPF and P2P at their holding rates, debt funds
      on MF_DEBT), otherwise the segment value weights against the base Book (`book`, R4: the caller's
      `effective_book(settings)`; None = the default Book, so existing calls are unchanged).
    - An empty portfolio is assumed to be a diversified mutual fund (the Book's 'Mutual Funds' row).
    - With two or more years of history (≥ 730 days), the portfolio's own annualised TWR and volatility
      pull both 30% of the way towards what happened, clamped (μ to −5%..25%, σ to 2%..35%) so one great
      year is not extrapolated. σ never goes below 2%.

    Returns {mu, sigma, basis, mix (by segment, MF_DEBT folded into 'Mutual Funds'), weights (Book keys),
    rows (display rows), own, typical_pct, hash, book}.
    """
    w, book, source = _book_weights(segments, positions, book)
    if w:
        mu, sigma = mu_sigma(w, book)
        basis = "holdings mix" if source == "holdings" else "segment mix"
    else:
        mu, sigma = _row_of(book, d.SEG_MF)
        basis = A.NO_HOLDINGS_BASIS
    own_mu = own_sigma = None
    m = perf_metrics or {}
    if m.get("days") and m["days"] >= OWN_RECORD_DAYS and m.get("twr_annualised") is not None and m.get("volatility") is not None:
        own_mu = max(min(m["twr_annualised"] / 100, 0.25), -0.05)
        own_sigma = max(min(m["volatility"] / 100, 0.35), SIGMA_FLOOR)
        mu = (1 - OWN_WEIGHT) * mu + OWN_WEIGHT * own_mu
        sigma = (1 - OWN_WEIGHT) * sigma + OWN_WEIGHT * own_sigma
        basis += " blended with your record"
    sigma = max(sigma, SIGMA_FLOOR)
    return {"mu": mu, "sigma": sigma, "basis": basis, "mix": _fold(w), "weights": w, "rows": _mix_rows(w, book),
            "own": {"return_pct": _pct(own_mu), "volatility_pct": _pct(own_sigma)} if own_mu is not None else None,
            "typical_pct": round(typical(mu, sigma) * 100, 2), "hash": book_hash(book), "book": book}


def _fv(pv: float, sip: float, mu: float, months: int, step_up: float = 0.0) -> float:
    rm = (1 + mu) ** (1 / 12) - 1
    v, s = pv, sip
    for k in range(months):
        if k and k % 12 == 0:
            s *= 1 + step_up
        v = v * (1 + rm) + s
    return v


_SEG_ASSET_CLASS = {d.SEG_EQ_IN: d.EQUITY, d.SEG_EQ_US: d.EQUITY, d.SEG_MF: d.MUTUAL_FUND, d.SEG_COMMODITY: d.COMMODITY,
                    d.SEG_P2P: d.P2P, d.SEG_FD: d.FIXED_DEPOSIT, d.SEG_EPF: d.EPF, d.SEG_NPS: d.NPS}


def _sim_positions(port: dict) -> list[dict]:
    """The positions the simulation starts from: the port's own when any is open and valued; otherwise one
    pseudo-position per valued segment (a segment-only port, as in the tests), so an FD segment accrues at the
    Book's FD rate with no maturity and an EPF segment at the EPF rate."""
    positions = port.get("positions") or []
    if any(p.get("is_open", True) and _f(p.get("value")) > 0 for p in positions):
        return positions
    return [{"id": None, "segment": s["segment"], "asset_class": _SEG_ASSET_CLASS[s["segment"]], "value": _f(s.get("value")),
             "is_open": True} for s in port.get("segments") or [] if s.get("segment") in _SEG_ASSET_CLASS and _f(s.get("value")) > 0]


def _calibrate(book: dict, weights: dict[str, float], mu_star: float, sigma_star: float,
               base: dict | None = None) -> tuple[dict, float, float]:
    """(book', δ, s): the Book with every stochastic key's μ shifted by δ and σ scaled by s, so the mix matches
    the headline (μ*, σ*) from `blended_assumptions` (K9). Ladders keep their rates.

    With (μ_mix, σ_mix) = `mu_sigma(weights, book)` and w_s the stochastic share of the weights:
    δ = (μ* − μ_mix)/w_s clamped to ±0.05 (0 when w_s < 0.05); s = σ*/σ_mix clamped to 0.5–2 (1 when σ_mix = 0).
    With no override and no record blend δ = 0 and s = 1 (unless the σ floor bites). A stochastic key `book`
    lacks takes its row from the base Book (`base`, R4; None = the default Book)."""
    w = weights or A.NO_HOLDINGS_MIX
    mu_mix, sig_mix = mu_sigma(w, book)
    ws = sum(x for k, x in w.items() if k in S.STOCH)
    delta = 0.0 if ws < 0.05 else max(min((mu_star - mu_mix) / ws, 0.05), -0.05)
    scale = 1.0 if sig_mix <= 0 else max(min(sigma_star / sig_mix, 2.0), 0.5)
    default = _base(base)["segments"]
    segs = {k: dict(v) for k, v in (book.get("segments") or {}).items()}
    for k in S.STOCH:
        row = segs.get(k) or dict(default.get(k) or effective_book(None)["segments"][k])
        segs[k] = {**row, "return_pct": float(row.get("return_pct") or 0) + delta * 100,
                   "vol_pct": float(row.get("vol_pct") or 0) * scale}
    return {**book, "segments": segs}, delta, scale


def _simulated_mu(weights: dict[str, float], cal_book: dict, mu_star: float, *, override: bool) -> tuple[float, str | None]:
    """(μ_sim, note): the portfolio return the calibrated simulation actually uses, Σ w_k μ'_k over `cal_book`
    (`mu_sigma`, the same weights `_calibrate` used), and a note when it is not the headline μ* (wave-6 review).

    They differ when δ hit its ±5-point cap, or when under 5% of the money is market-linked (δ = 0), because
    ladders keep their rates. Payloads report μ_sim as `return_pct`, so the copy never names a return that was
    not simulated; `requested_return_pct` keeps μ*. The note is None when the two agree to 0.005 points."""
    mu_sim = mu_sigma(weights or A.NO_HOLDINGS_MIX, cal_book)[0]
    if abs(mu_sim - mu_star) < 5e-5:
        return mu_star, None
    asked = f"Your {round(mu_star * 100, 2):g}% a year" if override else \
        f"The {round(mu_star * 100, 2):g}% a year your record points to"
    return mu_sim, (f"{asked} was limited to {mu_sim * 100:.2f}% for the simulation: it shifts market-linked holdings "
                    "by at most 5 points a year, and FDs, P2P and EPF keep their own rates.")


def _plan_weights(sips: list[dict], state: dict, today: date) -> dict[str, float] | None:
    """{key: monthly equivalent} of the plans running today, by the Book key each invests in (K9 'mix' split);
    an EPF plan is left out when EPF is averaged from the ledger. None when nothing is running."""
    w: dict[str, float] = {}
    today_s = today.isoformat()
    for s in sips or []:
        if not s.get("active", 1) or _f(s.get("amount")) <= 0:
            continue
        start, end = str(s.get("start_date") or "")[:10], str(s.get("end_date") or "")[:10]
        if (start and start > today_s) or (end and end < today_s):
            continue
        key = S.plan_key(s, state)
        if key == d.SEG_EPF and (state.get("epf") or {}).get("from_ledger"):
            continue
        w[key] = w.get(key, 0.0) + _f(s.get("amount")) * SIP_PER_MONTH.get((s.get("frequency") or "monthly").lower(), 1)
    return w or None


def _extra_flows(extra, *, state: dict, today: date, horizon_months: int,
                 weights: dict[str, float] | None) -> list[dict]:
    """One-off flows (AMENDMENTS R6 `extra_flows` [{date, amount}]) routed like the SIP they ride with: split over
    `weights` ({key: share}), else pro rata over today's market-linked value. A lump dated on or before today, or
    past the horizon, is ignored; a non-positive amount or an unreadable date is skipped. One flow per key."""
    w = {k: float(x) for k, x in (weights or S.stochastic_weights(state)).items() if x and float(x) > 0}
    tot = sum(w.values())
    if tot <= 0:
        w, tot = {d.SEG_MF: 1.0}, 1.0
    by_key: dict[str, dict[int, float]] = {}
    for item in extra or []:
        day = S._date((item or {}).get("date"))
        amt = _f((item or {}).get("amount"))
        if day is None or amt <= 0:
            continue
        m = S.month_index(today, day)
        if not 1 <= m <= int(horizon_months):
            continue
        for k, x in w.items():
            months = by_key.setdefault(k, {})
            months[m] = months.get(m, 0.0) + amt * x / tot
    return [{"key": k, "months": months, "id": None, "goal_id": None, "label": "lump sum"} for k, months in by_key.items()]


def _extra_fv(extra, *, today: date, mu: float, months: int) -> float:
    """The deterministic value after `months` of the lump sums dated inside them, each compounded monthly at μ."""
    rm = (1 + mu) ** (1 / 12) - 1
    out = 0.0
    for item in extra or []:
        day = S._date((item or {}).get("date"))
        amt = _f((item or {}).get("amount"))
        if day is None or amt <= 0:
            continue
        m = S.month_index(today, day)
        if 1 <= m <= months:
            out += amt * (1 + rm) ** (months - m)
    return out


def annuity_due_factor(real: float, n: int) -> float:
    """ä_n: today's value of n yearly payments of 1 made at the start of each year, discounted at the
    real rate. Equals n when the real rate is (almost) zero."""
    if n <= 0:
        return 0.0
    if abs(real) < 1e-9:
        return float(n)
    return (1 - (1 + real) ** -n) / real * (1 + real)


def _drawdown(start: float, first_withdrawal: float, inflation: float, post_return: float, years: int) -> list[float]:
    """Balances C_0 … C_n of a retirement corpus: each year withdraws W₁(1+i)^k at its start, then the
    rest grows at the post-retirement return, C_{k+1} = (C_k − W₁(1+i)^k)(1+r). With C_0 = W₁·ä_n
    the last balance C_n is zero (to rounding)."""
    out = [start]
    c = start
    for k in range(years):
        c = (c - first_withdrawal * (1 + inflation) ** k) * (1 + post_return)
        out.append(c)
    return out


RETIREMENT_DEFAULTS = {"current_age": 30, "retire_age": 60, "life_expectancy": 85, "monthly_expenses": 50000.0,
                       "inflation_pct": INFLATION * 100, "post_return_pct": 7.0, "monthly_sip": 0.0, "step_up_pct": 0.0,
                       "return_pct": None, "other_income_monthly": 0.0}
GLIDE = {"start_age": 45, "floor": 0.30, "step": 0.01}     # K8 glide defaults, used by retirement
NPS_ANNUITY = {"share": S.ANNUITY_SHARE, "rate": S.ANNUITY_RATE}


def _retirement_basics(params: dict, inflation_default: float | None = None) -> dict:
    """The P0 deterministic inputs (SPEC §6.5): the merged params, ages, Y, n, i, r, W₁ and corpus_needed.
    `inflation_default` (percent; R4: the base Book's) replaces the 6% default when the params name none.
    Raises ValueError when retire_age ≤ current_age."""
    p = dict(RETIREMENT_DEFAULTS)
    if inflation_default is not None:
        p["inflation_pct"] = float(inflation_default)
    for k, v in (params or {}).items():
        if k in p and v not in (None, ""):
            p[k] = float(v)
    cur_age, ret_age, life = int(p["current_age"]), int(p["retire_age"]), int(p["life_expectancy"])
    if ret_age <= cur_age:
        raise ValueError("Retirement age must be after your current age")
    life = max(life, ret_age + 1)
    yrs, ret_years = ret_age - cur_age, life - ret_age
    infl, post = p["inflation_pct"] / 100, p["post_return_pct"] / 100
    annual_exp_today = p["monthly_expenses"] * 12
    other = p["other_income_monthly"] * 12
    first_withdrawal = max(annual_exp_today * (1 + infl) ** yrs - other, 0.0)  # W₁
    real = (1 + post) / (1 + infl) - 1
    return {"p": p, "cur_age": cur_age, "ret_age": ret_age, "life": life, "years": yrs, "ret_years": ret_years,
            "infl": infl, "post": post, "annual_exp_today": annual_exp_today, "other": other,
            "net_annual_today": max(annual_exp_today - other, 0.0), "first_withdrawal": first_withdrawal,
            "corpus_needed": first_withdrawal * annuity_due_factor(real, ret_years)}


def _funded_positions(positions: list[dict], funding: dict) -> tuple[list[dict], dict]:
    """K10: the money retirement may use. EPF and NPS always (locked for retirement), plus the goal-free share of
    everything else, spread pro rata over those holdings. `funding.free` counts EPF and NPS too when no goal
    claims them, so the free share of the other money is free − EPF − NPS, floored at 0 and capped at the other
    money; what is left (goal earmarks and the cushion) is `excluded`."""
    epf = nps = other = 0.0
    for p in positions:
        v = _f(p.get("value"))
        if not p.get("is_open", True) or v <= 0:
            continue
        k = book_key(p)
        if k == d.SEG_EPF:
            epf += v
        elif k == d.SEG_NPS:
            nps += v
        else:
            other += v
    free = min(max(_f(funding.get("free")) - epf - nps, 0.0), other)
    f = free / other if other > 0 else 0.0
    scaled = []
    for p in positions:
        k = book_key(p) if _f(p.get("value")) > 0 else None
        if k in (d.SEG_EPF, d.SEG_NPS) or k is None:
            scaled.append(p)
            continue
        q = dict(p)
        for fld in ("value", "cost", "invested", "outstanding", "maturity_value"):
            if q.get(fld) not in (None, ""):
                q[fld] = _f(q[fld]) * f
        scaled.append(q)
    return scaled, {"epf": round(epf, 2), "nps": round(nps, 2), "free": round(free, 2), "excluded": round(other - free, 2)}


def _order_stat(xs: list[float], p: float) -> float:
    """The exact p-th order statistic: the smallest x with at least p of the values ≤ x."""
    ys = sorted(xs)
    return ys[max(math.ceil(p * len(ys)) - 1, 0)]


def retirement_plan(port: dict, perf_metrics: dict | None, params: dict, today: date | None = None, sims: int = 1000, *,
                    funding: dict | None = None, txns: list[dict] | None = None, instruments: list[dict] | None = None,
                    sips: list[dict] | None = None, book: dict | None = None, extra_flows: list[dict] | None = None,
                    sip_weights: dict[str, float] | None = None, plans_scale: float = 1.0,
                    plans_step_pct: float = 0.0) -> dict:
    """Corpus needed, projected corpus, the chances of reaching it and of the money lasting, required SIP, FIRE
    number and a year-by-year path (SPEC §6.5 P0 + P2, AMENDMENTS K10).

    One convention everywhere: withdrawals are made at the start of each retirement year (annuity-due), at ages
    `retire_age` … `life_expectancy` − 1.

    Deterministic (P0, unchanged):
    - W₁ = 12 × monthly_expenses × (1+i)^Y − 12 × other_income_monthly, the first year's net withdrawal.
    - `corpus_needed` = W₁ × ä_n at the real post-retirement rate (1+r)/(1+i) − 1.
    - `projected` is today's money plus the SIP (with step-up) compounded monthly to retirement at μ.
    - `path`: while saving, the same monthly compounding sampled each birthday, so the row at `retire_age`
      equals `projected`; once retired, the drawdown C_{k+1} = (C_k − W_k)(1+r) from `projected`. `runs_out_at`
      is the first age whose balance is below zero (₹1 tolerance), or None.

    Simulated (P2, one `simulate.run`, seed 7, `sims` paths): every class on its own correlated path, the glide
    from age 45 (equity share −1 point a year, floor 30%), EPF locked until retirement and joining the corpus
    there, 60% of NPS joining it and 40% buying an annuity at 6% that offsets each year's withdrawal, then the
    yearly withdrawals W₁(1+i)^k.
    - `probability`: the share of paths whose money at the retirement month is ≥ corpus_needed.
    - `probability_lasts`: the share of paths that pay every withdrawal to life expectancy.
    - `depletion_age_p10`: the 10th-percentile age the money runs out, when at least 10% of paths run out.
    - `path_bands` [{age, p10, p50, p90}] from today's age to life expectancy.
    - `status` = `status_for(min(probability, probability_lasts))`; the gap only when there is no simulation.
    - `required_sip` / `required_sip_typical`: the accumulation is exactly linear in the SIP, so each path's
      need is (corpus_needed − A_i)/B_i (A_i its money at retirement with no SIP, B_i from ₹1 a month with the
      same step-up), floored at 0; they are the exact 75th and 50th percentiles, rounded up to ₹1. So the
      probability at `required_sip` is ≥ 75, and < 75 at ₹100 less (unless the need is 0).
    - μ and σ: the headline from `blended_assumptions` (a `return_pct` input replaces μ), each class shifted and
      scaled to match it (K9). `corpus_needed` keeps `post_return_pct`; the simulation's retirement years grow
      at the Book mix with the glide. The deterministic figures (`projected`, `gap`, `path`, `fire`) and
      `inputs.return_pct` use the return the simulation actually uses (`_simulated_mu`), so they and the chances
      describe one assumption; `requested_return_pct` keeps μ* and `return_note` says when the two differ.
    - SIP: the plans (`sips`, each on its own dates and class) only when `params` names no `monthly_sip`;
      otherwise `monthly_sip` with `step_up_pct`, split by the plans' monthly equivalents when `sips` is given.
      The deterministic figures use the same basis (the plans' monthly total, `monthly_sip_total`), and
      `inputs.monthly_sip` / `flows_basis` ('plans' | 'input') report it.
    - `funding` (`/plan`'s funding summary): the money used is EPF + NPS + the goal-free share of the rest
      (`sources` {epf, nps, free, excluded}); without it the whole portfolio is used and `sources` is None.
      With `funding`, plans linked to a goal (`goal_id`) are left out of the SIP too: they fund their goal.
    - `assumptions` is the §6.0 rule-2 block; `honesty` the HONESTY copy with p50 formatted for `sims`.
    - `book` (R4) is the base Book (`effective_book(settings)`; None = the default); its `inflation_pct` is the
      inflation when `params` names none.
    - `extra_flows` (R6) [{date, amount}]: one-off sums before retirement, routed like the SIP and added to the
      deterministic figures at μ; `sip_weights` ({Book key: share}) replaces the plans' split of a typed SIP.
    - `plans_scale` / `plans_step_pct` / `sip_weights` on the plans basis: as `project_portfolio` (compare's
      changed SIP over the plans); the deterministic monthly figure is the plans' total × `plans_scale`.
      With extra flows the required SIP reads A_i (money at retirement with no SIP) from a second, accumulation-only
      run of the state and the lump sums on the same draws; it is exact unless the glide applies, which trims the
      flows layer as one.

    Raises ValueError when retire_age ≤ current_age.
    """
    today = today or date.today()
    rb = _retirement_basics(params, inflation_default=book_inflation_pct(book) if book else None)
    p, cur_age, ret_age, life = rb["p"], rb["cur_age"], rb["ret_age"], rb["life"]
    yrs, ret_years, infl, post = rb["years"], rb["ret_years"], rb["infl"], rb["post"]
    first_withdrawal, corpus_needed = rb["first_withdrawal"], rb["corpus_needed"]
    a = blended_assumptions(port["segments"], perf_metrics, positions=port.get("positions"), book=book)
    mu_star = p["return_pct"] / 100 if p["return_pct"] is not None else a["mu"]
    sigma = a["sigma"]
    # one μ for the whole payload: the return the calibrated simulation uses (wave-6 review)
    cal_book, _delta, _scale = _calibrate(a["book"], a["weights"], mu_star, sigma, base=book)
    mu, return_note = _simulated_mu(a["weights"], cal_book, mu_star, override=p["return_pct"] is not None)
    positions = _sim_positions(port)
    sources = None
    current = float(port["totals"]["value"] or 0)
    if funding:
        positions, sources = _funded_positions(positions, funding)
        current = sources["epf"] + sources["nps"] + sources["free"]
        if sips:
            # a plan linked to a goal funds that goal (K15), as the goal's earmarked money does: neither counts
            # for retirement, so one rupee is never planned twice (final pass; stress plan_impact's goal_only rule)
            sips = [s for s in sips if s.get("goal_id") in (None, "")]
    # one SIP basis for the whole payload (K9's rule): the plans only when the params name no monthly_sip
    use_plans = sips is not None and (params or {}).get("monthly_sip") in (None, "")
    sip = round(monthly_sip_total(sips, today) * max(float(plans_scale), 0.0), 2) if use_plans else p["monthly_sip"]
    step = p["step_up_pct"] / 100
    net_annual_today = rb["net_annual_today"]
    projected = _fv(current, sip, mu, yrs * 12, step) + _extra_fv(extra_flows, today=today, mu=mu, months=yrs * 12)
    gap = corpus_needed - projected

    prob = lasts = dep_p10 = None
    path_bands: list[dict] = []
    required = required_typ = None
    annuity = None
    sims = int(sims or 0)
    if sims:
        ret_m, horizon = yrs * 12, (life - cur_age) * 12
        state = S.build_state(positions, book=a["book"], today=today, txns=txns, instruments=instruments)
        plan_w = _plan_weights(sips, state, today) if sips else None
        weights = sip_weights or plan_w
        if use_plans:
            flows = S.flows_from_sips(sips, state=state, today=today, horizon_months=ret_m, stop_month=ret_m)
            if plans_scale != 1.0 or plans_step_pct or sip_weights:
                flows = S.adjust_flows(flows, scale=plans_scale, step_up_pct=plans_step_pct, weights=sip_weights)
        else:
            flows = S.lump_flow(sip, state=state, step_up_pct=step * 100, today=today, horizon_months=ret_m, stop_month=ret_m,
                                weights=weights)
        extra = _extra_flows(extra_flows, state=state, today=today, horizon_months=ret_m,
                             weights=weights) if extra_flows else []
        flows = flows + extra
        glide = {"current_age": cur_age, **GLIDE}
        wd = {"start_month": ret_m, "annual": first_withdrawal, "growth": infl, "until_month": horizon,
              "annuity": dict(NPS_ANNUITY) if state["values"].get(d.SEG_NPS, 0) > 0 else None}
        # B_i, the value of ₹1 a month at retirement: the lump flows' own layer when the SIP is one lump (> 0) and
        # nothing else flows; otherwise a probe of ₹1 a month (same step-up and split) on the same draws
        lump_sip = not use_plans and sip > 0 and not extra
        probe = None if lump_sip else S.lump_flow(1.0, state=state, step_up_pct=step * 100, today=today,
                                                  horizon_months=ret_m, stop_month=ret_m, weights=weights)
        r = S.run(state, flows, cal_book, horizon_months=horizon, sims=sims, seed=RETIREMENT_SEED, glide=glide,
                  withdrawals=wd, sample_months=[ret_m], keep_paths=True, probe=probe)
        sims = r["sims"]
        totals, base = r["paths"][ret_m]["total"], r["paths"][ret_m]["state"]
        if extra:
            # A_i with the lump sums: the state and the lump sums alone, accumulated on the same draws (CRN)
            aux = S.run(state, extra, cal_book, horizon_months=ret_m, sims=sims, seed=RETIREMENT_SEED, glide=glide,
                        sample_months=[ret_m], keep_paths=True)
            base = aux["paths"][ret_m]["total"]
        prob = sum(1 for v in totals if v >= corpus_needed) / len(totals) * 100
        lasts = r["depletion"]["lasts_pct"]
        ages = r["depletion"]["ages"]
        k10 = max(math.ceil(0.10 * len(ages)) - 1, 0)
        if ages[k10] is not None:
            dep_p10 = cur_age + ages[k10] // 12
        path_bands = [{"age": cur_age + row["year"], "p10": row["p10"], "p50": row["p50"], "p90": row["p90"]}
                      for row in r["years"]]
        annuity = r["annuity"]
        # required SIP: exact on these draws, A_i + sip × B_i at retirement (K10)
        if lump_sip:
            unit = [(t - s) / sip for t, s in zip(totals, base)]
        else:
            unit = r["paths"][ret_m]["probe"]
        need = [max((corpus_needed - a_i) / b_i, 0.0) if b_i > 0 else (0.0 if a_i >= corpus_needed else float("inf"))
                for a_i, b_i in zip(base, unit)]
        q75, q50 = _order_stat(need, REQUIRED_PROB), _order_stat(need, 0.5)
        required = float(math.ceil(q75)) if math.isfinite(q75) else None
        required_typ = float(math.ceil(q50)) if math.isfinite(q50) else None
    else:
        # no simulation asked for: the helper's yearly draws keep a required SIP on the page (G8)
        req = mc.required_sip_for(current, yrs * 12, mu, sigma, corpus_needed, REQUIRED_PROB, step, seed=RETIREMENT_SEED)
        required = float(req["sip_75"]) if req["sip_75"] is not None else None
        required_typ = float(req["sip_typical"]) if req["sip_typical"] is not None else None

    # FIRE: the corpus that could fund today's expenses indefinitely at a 3.5% real withdrawal rate
    fire_number = net_annual_today / 0.035
    fire_year = None
    v, s = current, sip
    for y in range(0, MAX_YEARS + 1):
        if v >= fire_number * (1 + infl) ** y:
            fire_year = y
            break
        v = v * (1 + mu) + s * 12
        s *= 1 + step
    coast_now = corpus_needed / (1 + mu) ** yrs

    # year-by-year path: monthly accumulation sampled each birthday, then the annuity-due drawdown
    path = []
    for age in range(cur_age, ret_age):
        path.append({"age": age, "year": today.year + (age - cur_age), "phase": "saving",
                     "corpus": round(max(_fv(current, sip, mu, (age - cur_age) * 12, step)
                                         + _extra_fv(extra_flows, today=today, mu=mu, months=(age - cur_age) * 12), 0.0), 2),
                     "expenses": 0.0})
    balances = _drawdown(projected, first_withdrawal, infl, post, ret_years)
    ran_out = None
    for k, c in enumerate(balances):
        age = ret_age + k
        if c < -1 and ran_out is None:
            ran_out = age
        path.append({"age": age, "year": today.year + (age - cur_age), "phase": "retired", "corpus": round(max(c, 0.0), 2),
                     "expenses": round(first_withdrawal * (1 + infl) ** k, 2) if k < ret_years else 0.0})

    probability = round(prob, 1) if prob is not None else None
    lasts_r = round(lasts, 1) if lasts is not None else None
    known = [x for x in (probability, lasts_r) if x is not None]
    status = status_for(min(known)) if known else None
    if status is None:
        status = "on_track" if gap <= 0 else "at_risk" if projected >= corpus_needed * 0.75 else "off_track"
    basis = "your input" if p["return_pct"] is not None else a["basis"]
    asked = f"your return of {mu_star * 100:g}%" + (" (limited)" if return_note else "")
    block_basis = basis if p["return_pct"] is None else f"{asked}; volatility from your {a['basis']}"
    requested = round(mu_star * 100, 2)
    return {
        "inputs": {**p, "current_age": cur_age, "retire_age": ret_age, "life_expectancy": life, "return_pct": round(mu * 100, 2),
                   "volatility_pct": round(sigma * 100, 2), "return_basis": basis, "monthly_sip": sip,
                   "requested_return_pct": requested, "return_note": return_note},
        "assumptions": {**_block(mu, sigma, infl, block_basis, a["book"]), "requested_return_pct": requested,
                        "return_note": return_note},
        "flows_basis": "plans" if use_plans else "input",
        "years_to_retire": yrs, "retirement_years": ret_years, "current": round(current, 2),
        "monthly_expenses_at_retirement": round(p["monthly_expenses"] * (1 + infl) ** yrs, 2),
        "first_year_withdrawal": round(first_withdrawal, 2), "corpus_needed": round(corpus_needed, 2),
        "projected": round(projected, 2), "gap": round(gap, 2), "required_sip": required,
        "required_sip_typical": required_typ,
        "probability": probability, "probability_lasts": lasts_r, "depletion_age_p10": dep_p10,
        "path_bands": path_bands, "sources": sources, "annuity": annuity, "engine": "simulate" if sims else None,
        "sims": sims, "status": status,
        "fire": {"number": round(fire_number, 2), "progress_pct": round(min(current / fire_number * 100, 100), 1) if fire_number else None,
                 "years_to_fi": fire_year, "fi_age": cur_age + fire_year if fire_year is not None else None,
                 "coast_amount_now": round(coast_now, 2), "coasting": current >= coast_now},
        "runs_out_at": ran_out, "path": path,
        "honesty": _honesty(sims),
        "note": "Withdrawals are taken at the start of each retirement year and grow with inflation. The corpus needed and the "
                "path use the post-retirement return you set; the chances (reaching the corpus, and the money lasting to "
                f"{life}) come from simulating each asset class, with EPF joining at retirement, 60% of NPS as a lump sum and "
                "40% buying a 6% annuity that offsets withdrawals, and an equity share that falls a point a year from 45. "
                "Status follows the lower of the two chances, never the average path; the monthly investing needed reaches "
                "the corpus in 75 of 100 futures. The FIRE number assumes a 3.5% real withdrawal rate, the conservative end "
                "for Indian inflation.",
    }
