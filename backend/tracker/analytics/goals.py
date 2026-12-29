"""Goal projections, the funding summary and rebalancing plans (SPEC §6.4; AMENDMENTS G3–G7).

Goals read every return, volatility and correlation from the Assumption Book (`assumptions.py`, SPEC
§6.0 rule 1). A goal's μ and σ come from `assumptions.mu_sigma` over the Book keys of its allocation;
`required_sip` is the SIP that reaches the target in 75 of 100 futures (`mc.required_sip_for`), and the
status comes from `assumptions.status_for` (§6.0 rule 5). Every projection carries the forward block
{assumptions, honesty, note} (§6.0 rule 2, G5).

P2 (AMENDMENTS K13, K15): a goal funded by linked SIP plans uses their monthly total, and the rebalance
plan with selling never sells FD/P2P (they are left to mature) or EPF/NPS (locked), never spends money
it does not free, and costs its sells lowest tax first through `tax.plan_sales`.

Phase 3 (design/upgrade/analysis/phase3/contract.md, section F): a goal mapped to holdings (`goal["holdings"]` =
[{instrument_id, pct}]) owns pct% of each, so `current`, the μ/σ weights, the pooled XIRR, the effective mix and the
detected SIP come from those positions; the target can be stated in today's money and inflated to the date; the SIP
can step up yearly; what-if overrides replace the SIP, the step-up, μ and σ. `funding_summary` reports the holding
claims next to the legacy segment earmarks.

Imports: `assumptions` and `xirr` are leaf modules, so they are imported at the top, and so is `plans` (domain
only). `mc` is imported inside the functions that use it (G3): `mc` imports `quant`, and a top-level `mc` import
here would risk the cycle goals → mc → quant → goals. `sips`, `smart` and `portfolio` are imported inside the
helpers that read them for the same reason.
"""
from __future__ import annotations

import json
import math
import random
from datetime import date

from .. import domain as d
from . import assumptions as A
from . import plans
from .xirr import xirr

# Re-export of the Book's 8 segment rows (G4): {segment: (mu, sigma)}, without the internal MF_DEBT row.
# `forecast` and `quant` read it at import time, so it must stay a module-level name.
ASSUMPTIONS = {k: A.ASSUMPTIONS[k] for k in d.SEGMENTS}

_DEFAULT_KEY = d.SEG_MF   # the mix assumed when a goal has no allocation and there is no portfolio


def _months_between(a: date, b: date) -> int:
    return max((b.year - a.year) * 12 + (b.month - a.month), 0)


def _f(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def parse_allocation(raw) -> dict[str, float]:
    if not raw:
        return {}
    alloc = json.loads(raw) if isinstance(raw, str) else raw
    return {k: float(v) for k, v in alloc.items() if float(v or 0) > 0}


def _segment_of(p: dict) -> str | None:
    try:
        return p.get("segment") or d.segment_of(p)
    except (KeyError, TypeError):
        return None


def _open_positions(positions) -> list[tuple[dict, float]]:
    """(position, value) for open positions with value > 0."""
    out = []
    for p in positions or []:
        v = _f(p.get("value"))
        if p.get("is_open", True) and v > 0:
            out.append((p, v))
    return out


def _goal_weights(alloc: dict[str, float], seg_val: dict[str, float], positions) -> tuple[dict[str, float], str]:
    """({Book key: weight} normalised to 1, basis) for a goal's allocation (G6).

    Each allocated segment's share is its value × pct, or the pct alone when every allocated segment is
    worth 0. With `positions`, a segment's share is split over Book keys by its open positions' value
    (a debt fund lands on MF_DEBT); a segment with no open position keeps its own key. Keys the Book does
    not know are dropped. With no allocation the goal is assumed to be invested like the whole portfolio
    (positions, else segment values), and like a diversified mutual fund when the portfolio is empty."""
    if not alloc:
        if positions:
            w = A.weights_from_positions(positions)
            if w:
                return w, "no allocation set: your portfolio's mix"
        tot = sum(v for v in seg_val.values() if v > 0)
        if tot > 0:
            return {k: v / tot for k, v in seg_val.items() if v > 0 and k in A.CORR}, "no allocation set: your portfolio's mix"
        return {_DEFAULT_KEY: 1.0}, "no allocation set: a diversified mutual fund"

    share = {seg: seg_val.get(seg, 0.0) * pct / 100 for seg, pct in alloc.items()}
    basis = "the goal's allocation, by value"
    if not sum(share.values()):
        share = dict(alloc)
        basis = "the goal's allocation"

    by_seg: dict[str, dict[str, float]] = {}
    if positions:
        for p, v in _open_positions(positions):
            seg = _segment_of(p)
            if seg in share:
                k = A.book_key(p)
                by_seg.setdefault(seg, {})
                by_seg[seg][k] = by_seg[seg].get(k, 0.0) + v
        if by_seg:
            basis += ", split by your holdings"

    w: dict[str, float] = {}
    for seg, s in share.items():
        if s <= 0:
            continue
        parts = by_seg.get(seg)
        tot = sum(parts.values()) if parts else 0.0
        if tot > 0:
            for k, v in parts.items():
                w[k] = w.get(k, 0.0) + s * v / tot
        else:
            w[seg] = w.get(seg, 0.0) + s
    w = {k: v for k, v in w.items() if k in A.CORR}
    tot = sum(w.values())
    if tot <= 0:
        return {_DEFAULT_KEY: 1.0}, "no known asset class in the allocation: a diversified mutual fund"
    return {k: v / tot for k, v in w.items()}, basis


def _forward_block(mu: float, sigma: float, book: dict, basis: str, sims: int) -> tuple[dict, dict]:
    """(assumptions, honesty) per G5: the numbers the projection used and the copy that labels them."""
    block = {
        "return_pct": round(mu * 100, 2),
        "typical_pct": round(A.typical(mu, sigma) * 100, 2),
        "volatility_pct": round(sigma * 100, 2),
        "inflation_pct": round(_f(book.get("inflation_pct", A.INFLATION * 100)), 2),
        "basis": basis,
        "hash": A.book_hash(book),
    }
    honesty = {**A.HONESTY, "p50": A.HONESTY["p50"].format(sims=f"{sims:,}")}
    return block, honesty


def linked_contribution(linked_sips: list[dict] | None, today: date) -> tuple[list[dict], float]:
    """([{id, name, amount, frequency, monthly_equiv}], monthly total) for the SIP plans linked to a goal
    (K15). A plan counts when it is active, started (start_date ≤ today) and not ended, at amount ×
    `plans.SIP_PER_MONTH[frequency]` with no step-up: the `monthly_sip_total` rule. Plans that are not
    running are listed with monthly_equiv 0."""
    rows = []
    for s in linked_sips or []:
        rows.append({"id": s.get("id"), "name": s.get("name"), "amount": round(_f(s.get("amount")), 2),
                     "frequency": plans._freq(s), "monthly_equiv": plans._monthly_equiv(s, today)})
    return rows, round(sum(r["monthly_equiv"] for r in rows), 2)


# ── Phase 3 helpers: holding-level mapping, the effective mix, pooled flows and stepped SIPs ──

PHASES = ((120, "Growth"), (36, "Balancing"), (0, "Preserving"))   # months left above which the phase applies
SCENARIO_POINTS = 0.015                                             # Low / High sit 1.5 points either side of μ
MAX_MORE_YEARS = 40
SIP_MISMATCH = 0.10                                                 # detected vs planned SIP apart by more than 10%


def _holdings_of(goal: dict) -> list[tuple[int, float]]:
    """[(instrument_id, pct)] from goal["holdings"], dropping rows that are not usable."""
    out = []
    for h in goal.get("holdings") or []:
        try:
            iid, pct = int(h["instrument_id"]), float(h.get("pct") or 0)
        except (KeyError, TypeError, ValueError):
            continue
        if pct > 0:
            out.append((iid, min(pct, 100.0)))
    return out


def _mapped_positions(holdings: list[tuple[int, float]], positions) -> list[tuple[dict, float, float]]:
    """[(position, value, pct)] for the mapped holdings that are open with value > 0, in the mapping's order."""
    by_id = {p.get("id"): (p, v) for p, v in _open_positions(positions)}
    return [(by_id[i][0], by_id[i][1], pct) for i, pct in holdings if i in by_id]


def equity_share_of(p: dict) -> float:
    """A holding's effective equity share: instrument.equity_pct/100 when set, else the category default
    (`sips.equity_share`). A commodity is reported as 'alternate' by `_mix`, so its share here does not matter."""
    from . import sips   # inside the function: sips reaches smart and portfolio, which must not load with goals
    e = p.get("equity_pct")
    if e not in (None, ""):
        try:
            return min(max(float(e), 0.0), 100.0) / 100
        except (TypeError, ValueError):
            pass
    return sips.equity_share(p.get("asset_class"), p.get("category"))


_SEGMENT_EQUITY = {d.SEG_EQ_IN: 1.0, d.SEG_EQ_US: 1.0, d.SEG_MF: 1.0, d.SEG_NPS: 0.5}


def _mix(parts: list[tuple[float, float, bool]]) -> dict:
    """{equity, debt, alternate} in % of Σ amount over parts = [(amount, equity share, is_alternate)]."""
    tot = sum(a for a, _, _ in parts)
    if tot <= 0:
        return {"equity": 0.0, "debt": 0.0, "alternate": 0.0}
    eq = sum(a * s for a, s, alt in parts if not alt)
    alt = sum(a for a, _, is_alt in parts if is_alt)
    return {"equity": round(eq / tot * 100, 2), "debt": round((tot - eq - alt) / tot * 100, 2), "alternate": round(alt / tot * 100, 2)}


def _mapped_mix(mapped: list[tuple[dict, float, float]]) -> dict:
    return _mix([(v * pct / 100, equity_share_of(p), p.get("asset_class") == d.COMMODITY) for p, v, pct in mapped])


def _allocation_mix(alloc: dict[str, float], seg_val: dict[str, float], positions) -> dict:
    """The legacy goal's mix: each allocated segment's value × pct, split by the open positions in that segment
    (their effective equity shares), or the segment's default when none is held."""
    by_seg: dict[str, list[tuple[dict, float]]] = {}
    for p, v in _open_positions(positions):
        seg = _segment_of(p)
        if seg in alloc:
            by_seg.setdefault(seg, []).append((p, v))
    parts: list[tuple[float, float, bool]] = []
    for seg, pct in alloc.items():
        amount = seg_val.get(seg, 0.0) * pct / 100
        if amount <= 0:
            continue
        held = by_seg.get(seg)
        tot = sum(v for _, v in held) if held else 0.0
        if tot > 0:
            parts += [(amount * v / tot, equity_share_of(p), p.get("asset_class") == d.COMMODITY) for p, v in held]
        else:
            parts.append((amount, _SEGMENT_EQUITY.get(seg, 0.0), seg == d.SEG_COMMODITY))
    return _mix(parts)


def _txns_by_instrument(txns, ids: set[int]) -> dict[int, list[dict]]:
    by: dict[int, list[dict]] = {}
    for t in txns or []:
        iid = t.get("instrument_id")
        if iid in ids:
            by.setdefault(iid, []).append(t)
    for ts in by.values():
        ts.sort(key=lambda t: (str(t.get("date") or "")[:10], t.get("id") or 0))
    return by


def pooled_xirr(mapped: list[tuple[dict, float, float]], by_inst: dict[int, list[dict]], today: date,
                current: float) -> tuple[float | None, dict]:
    """(XIRR in %, {with_flows, total}) over the mapped holdings' flows, each × pct/100, plus `current` today.
    The flows follow `portfolio.position_flows` (BUY out; SELL, DIVIDEND, INTEREST, REPAYMENT, MATURITY in)."""
    from .portfolio import position_flows   # inside the function: portfolio must not load with goals
    flows: list[tuple[date, float]] = []
    covered = 0
    for p, _v, pct in mapped:
        own = position_flows(p, by_inst.get(p.get("id")) or [], today)
        if own:
            covered += 1
            flows += [(dt, a * pct / 100) for dt, a in own]
    covers = {"with_flows": covered, "total": len(mapped)}
    if not flows:
        return None, covers
    if current > 0:
        flows.append((today, current))
    r = xirr(flows)
    return (round(r * 100, 2) if r is not None and math.isfinite(r) else None), covers


def detected_monthly(mapped: list[tuple[dict, float, float]], by_inst: dict[int, list[dict]], today: date) -> float:
    """Σ over the mapped holdings of the buying habit `smart._monthly_habit` finds (one similar purchase in each of
    the last three months) × pct/100; 0 when nothing repeats."""
    from .. import smart   # inside the function: smart loads portfolio, which must not load with goals
    total = 0.0
    for p, _v, pct in mapped:
        ts = by_inst.get(p.get("id"))
        if not ts:
            continue
        habit = smart._monthly_habit(ts, today)
        if habit:
            total += habit[0] * pct / 100
    return round(total, 2)


def _fv(pv: float, sip: float, n: int, rate: float, step: float = 0.0) -> float:
    """Value after `n` months at a flat yearly `rate`: `pv` compounds monthly, `sip` goes in at each month end and
    rises by `step` (a fraction) every 12 months. Without a step-up this is the closed annuity form."""
    if n <= 0:
        return pv
    rm = (1 + max(rate, -0.9999)) ** (1 / 12) - 1
    if not step:
        growth = (1 + rm) ** n
        return pv * growth + (sip * (growth - 1) / rm if rm else sip * n)
    v = pv
    for k in range(n):
        v = v * (1 + rm) + sip * (1 + step) ** (k // 12)
    return v


def _contributed(sip: float, n: int, step: float) -> float:
    if not step:
        return sip * n
    return sum(sip * (1 + step) ** (k // 12) for k in range(n))


def required_return(current: float, sip: float, step: float, months: int, target: float) -> float | None:
    """The flat yearly return (in %) at which `current` plus the stepped monthly SIP reaches `target` on the date:
    a bisection on `_fv` between −95% and 500%. None when the target is already met, there are no months left,
    nothing is invested or will be, or even 500% a year would not get there."""
    if months <= 0 or current >= target or (current <= 0 and sip <= 0):
        return None
    lo, hi = -0.95, 5.0
    if _fv(current, sip, months, hi, step) < target:
        return None
    if _fv(current, sip, months, lo, step) >= target:
        return round(lo * 100, 2)
    for _ in range(80):
        mid = (lo + hi) / 2
        if _fv(current, sip, months, mid, step) >= target:
            hi = mid
        else:
            lo = mid
        if hi - lo < 1e-7:
            break
    return round((lo + hi) / 2 * 100, 2)


def _phase(months: int) -> str:
    if months <= 0:
        return "Due"
    for floor, name in PHASES:
        if months > floor:
            return name
    return "Preserving"


def _month_start(today: date, n: int) -> str:
    """The first of the month `n` months from `today`, ISO."""
    y, m = divmod(today.year * 12 + today.month - 1 + n, 12)
    return date(y, m + 1, 1).isoformat()


def _override(overrides: dict | None, key: str) -> float | None:
    v = (overrides or {}).get(key)
    if v in (None, ""):
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def project_goal(goal: dict, segments: list[dict], today: date | None = None, sims: int = 1000, *,
                 positions: list[dict] | None = None, linked_sips: list[dict] | None = None,
                 book: dict | None = None, txns: list[dict] | None = None, overrides: dict | None = None) -> dict:
    """Project one goal on the Assumption Book (SPEC §6.4; AMENDMENTS G5, G6; Phase 3 contract F).

    Money in the goal
    - With `goal["holdings"]` = [{instrument_id, pct}] (Phase 3) the goal owns pct% of each mapped holding:
      `current`, `invested`, `gain`, `day_change` are Σ position figure × pct/100 over the mapped positions that are
      open with value > 0, `holdings_count` counts them, μ/σ weights are Σ value × pct per Book key, `xirr` pools
      the mapped holdings' flows (each × pct/100, plus `current` today) and `mix` is the effective equity / debt /
      alternate split (`equity_share_of`). Holdings win over a legacy allocation.
    - Without holdings `current` = Σ segment value × allocation pct, weights come from `_goal_weights`, exactly as
      before Phase 3; `xirr` is None and `holdings_count` 0.
    - `unmapped` is true when the goal has neither holdings nor an allocation.

    The target
    - `target_today` = goal.target_amount. With `today_money` set, `target` is that grown at `inflation_pct`
      (the goal's own, else the Book's) over the months left; otherwise `target` = `target_today`. Every projection
      figure (progress, shortfall, required SIP, probability, status) is against `target`.

    The SIP
    - `monthly_planned` = goal.monthly_contribution; `monthly_linked` = the running linked plans' monthly total
      (K15); `monthly_detected` = the buying habit on the mapped holdings (`detected_monthly`); `monthly_now` is the
      SIP the projection uses: `overrides["sip"]` when given, else the linked total when > 0, else the planned one
      (`contribution_source` = 'override' | 'linked' | 'goal').
    - `sip_mismatch` flags a detected habit that differs from the planned SIP by more than 10%.
    - `step_up_pct` (goal.step_up_pct, or `overrides["step_up_pct"]`) raises the SIP every 12 months in the
      deterministic projection, the Monte Carlo and `required_sip` / `required_sip_typical` (`mc.required_sip_for`).

    μ and σ
    - `mu_sigma(weights, rated_book(positions, book))`; `goal.expected_return` overrides μ only;
      `overrides["return_pct"]` replaces μ (the basis says so) and `overrides["vol_pct"]` replaces σ.

    What comes out
    - `projected` and `shortfall` at μ; `probability`, `p10`/`p50`/`p90` from a monthly log-normal Monte Carlo of
      `sims` paths seeded with the goal id (§6.0 rule 4); `status` = `assumptions.status_for`.
    - `required_sip` reaches the target in 75 of 100 futures, `required_sip_typical` at the typical return; both
      None with no months left.
    - `required_return` is the flat yearly % that reaches the target from `current` plus the stepped SIP
      (`required_return`); `required_return_no_sip` the same with no SIP at all; both None once the target is met.
    - `scenarios` Low / Expected / High at μ − 1.5, μ, μ + 1.5 points; `more_years` the whole extra years past the
      date until the μ path reaches the target (None when not needed or more than 40).
    - `path`: one point a year from today to the date, {date, projected, low, high, contributed}.
    - `phase`: 'Growth' with more than 10 years left, 'Balancing' 3–10, 'Preserving' under 3, 'Due' at 0.
    - The forward block {assumptions, honesty, note} (G5): `assumptions.inflation_pct` is the rate the target used.
    """
    from . import mc   # inside the function, never at module top: see AMENDMENTS G3 (import cycle)

    today = today or date.today()
    alloc = parse_allocation(goal.get("allocation"))
    seg_val = {s["segment"]: _f(s.get("value")) for s in segments or []}
    holdings = _holdings_of(goal)
    mapped = _mapped_positions(holdings, positions) if holdings else []
    ids = {i for i, _ in holdings}
    by_inst = _txns_by_instrument(txns, ids) if holdings and txns else {}

    def _gain(p: dict, v: float) -> float:
        if p.get("total_return") not in (None, ""):
            return _f(p.get("total_return"))
        base = p.get("cost") if p.get("cost") not in (None, "") else p.get("invested")
        return v - _f(base)

    if holdings:
        current = sum(v * pct / 100 for _, v, pct in mapped)
        invested = sum(_f(p.get("invested")) * pct / 100 for p, _, pct in mapped)
        gain = sum(_gain(p, v) * pct / 100 for p, v, pct in mapped)
        day_change = sum(_f(p.get("day_change")) * pct / 100 for p, _, pct in mapped)
        raw_w: dict[str, float] = {}
        for p, v, pct in mapped:
            k = A.book_key(p)
            raw_w[k] = raw_w.get(k, 0.0) + v * pct / 100
        raw_w = {k: v for k, v in raw_w.items() if k in A.CORR}
        tot_w = sum(raw_w.values())
        if tot_w > 0:
            weights, basis = {k: v / tot_w for k, v in raw_w.items()}, "the holdings mapped to this goal, by value"
        else:
            weights, basis = _goal_weights(alloc, seg_val, positions)
            basis = "no mapped holding is open: " + basis
        mix = _mapped_mix(mapped)
        xirr_pct, covers = pooled_xirr(mapped, by_inst, today, current)
        detected = detected_monthly(mapped, by_inst, today) if by_inst else 0.0
    else:
        current = sum(seg_val.get(seg, 0.0) * pct / 100 for seg, pct in alloc.items())
        seg_rows = {s["segment"]: s for s in segments or []}
        invested = sum(_f(seg_rows.get(seg, {}).get("invested")) * pct / 100 for seg, pct in alloc.items())
        gain = sum(sum(_f(seg_rows.get(seg, {}).get(k)) for k in ("unrealized", "realized", "income")) * pct / 100
                   for seg, pct in alloc.items())
        day_change = sum(_f(seg_rows.get(seg, {}).get("day_change")) * pct / 100 for seg, pct in alloc.items())
        weights, basis = _goal_weights(alloc, seg_val, positions)
        mix = _allocation_mix(alloc, seg_val, positions)
        xirr_pct, covers = None, {"with_flows": 0, "total": 0}
        detected = 0.0

    base = book if book else A.effective_book(None)
    book = A.rated_book(positions, base) if positions else base
    notes: list[str] = []
    mu, sigma = A.mu_sigma(weights, book, notes=notes)
    if goal.get("expected_return") not in (None, ""):
        mu = float(goal["expected_return"]) / 100
        basis = f"your expected return of {mu * 100:g}%; volatility from {basis}"
    ov_return, ov_vol = _override(overrides, "return_pct"), _override(overrides, "vol_pct")
    if ov_return is not None:
        mu = ov_return / 100
        basis = f"a what-if return of {ov_return:g}%; volatility from {basis}"
    if ov_vol is not None:
        sigma = max(ov_vol, 0.0) / 100

    target_today = float(goal["target_amount"])
    target_date = date.fromisoformat(str(goal["target_date"])[:10])
    months = _months_between(today, target_date)
    inflation = _f(book.get("inflation_pct", A.INFLATION * 100))
    if goal.get("inflation_pct") not in (None, ""):
        inflation = _f(goal.get("inflation_pct"))
    today_money = str(goal.get("today_money") or 0).strip().lower() in ("1", "true", "yes")
    target = target_today * (1 + inflation / 100) ** (months / 12) if today_money else target_today

    linked, linked_monthly = linked_contribution(linked_sips, today)
    planned = _f(goal.get("monthly_contribution"))
    ov_sip = _override(overrides, "sip")
    if ov_sip is not None:
        source, sip = "override", max(ov_sip, 0.0)
    elif linked_monthly > 0:
        source, sip = "linked", linked_monthly
    else:
        source, sip = "goal", planned
    ov_step = _override(overrides, "step_up_pct")
    step = max(ov_step if ov_step is not None else _f(goal.get("step_up_pct")), 0.0) / 100
    mismatch = detected > 0 and planned > 0 and abs(detected - planned) > SIP_MISMATCH * planned

    projected = _fv(current, sip, months, mu, step)
    seed = goal.get("id") or 7
    if months > 0:
        req = mc.required_sip_for(current, months, mu, sigma, target, 0.75, step_up=step, seed=seed)
        required_sip, required_typ = req["sip_75"], req["sip_typical"]
    else:
        required_sip = required_typ = None

    # Monte Carlo: monthly log-normal returns, contributions at month end, stepped up every 12 months
    rng = random.Random(seed)
    m_mu = math.log(1 + mu) / 12
    m_sd = sigma / math.sqrt(12)
    hits, finals = 0, []
    for _ in range(sims if months > 0 else 0):
        v = current
        for m in range(months):
            v = v * math.exp(rng.gauss(m_mu - m_sd * m_sd / 2, m_sd)) + sip * (1 + step) ** (m // 12)
        finals.append(v)
        hits += v >= target
    finals.sort()
    prob = hits / sims if months > 0 and sims > 0 else (1.0 if current >= target else 0.0)

    lo_mu, hi_mu = mu - SCENARIO_POINTS, mu + SCENARIO_POINTS
    path = []
    for y in range(0, months // 12 + 2):
        n = min(y * 12, months)
        path.append({"date": _month_start(today, n),
                     "projected": round(_fv(current, sip, n, mu, step), 2),
                     "low": round(_fv(current, sip, n, lo_mu, step), 2),
                     "high": round(_fv(current, sip, n, hi_mu, step), 2),
                     "contributed": round(current + _contributed(sip, n, step), 2)})
        if n == months:
            break
    scenarios = [{"label": label, "return_pct": round(r * 100, 2), "final": round(_fv(current, sip, months, r, step), 2)}
                 for label, r in (("Low", lo_mu), ("Expected", mu), ("High", hi_mu))]
    more_years = None
    if projected < target:
        for y in range(1, MAX_MORE_YEARS + 1):
            if _fv(current, sip, months + 12 * y, mu, step) >= target:
                more_years = y
                break

    progress = current / target * 100 if target else 0.0
    probability = round(prob * 100, 1)
    status = A.status_for(probability, achieved=current >= target)
    block, honesty = _forward_block(mu, sigma, book, basis, sims)
    block["inflation_pct"] = round(inflation, 2)
    note = ("Simulated over {sims} futures of monthly returns at the goal's mix. \"Needs\" is the monthly SIP "
            "that reaches the target in 75 of 100 futures; the typical SIP reaches it in about half. "
            .format(sims=f"{sims:,}") + A.HONESTY["disclaimer"])
    if today_money and months > 0:
        note += f" The target is in today's money, grown at {inflation:g}% a year to the date."
    if notes:
        note += " " + " ".join(notes)
    return {
        "current": round(current, 2), "invested": round(invested, 2), "gain": round(gain, 2),
        "gain_pct": round(gain / invested * 100, 2) if invested > 0 else None,
        "day_change": round(day_change, 2), "holdings_count": len(mapped),
        "xirr": xirr_pct, "xirr_covers": covers,
        "target": round(target, 2), "target_today": round(target_today, 2), "inflation_pct": round(inflation, 2),
        "progress_pct": round(min(progress, 100), 2), "months_left": months, "phase": _phase(months),
        "expected_return": round(mu * 100, 2), "volatility": round(sigma * 100, 2), "mix": mix,
        "monthly_now": round(sip, 2), "monthly_planned": round(planned, 2), "monthly_linked": linked_monthly,
        "monthly_detected": detected, "sip_mismatch": bool(mismatch), "step_up_pct": round(step * 100, 2),
        "projected": round(projected, 2), "shortfall": round(max(target - projected, 0), 2),
        "status": status, "probability": probability,
        "p10": round(finals[int(len(finals) * 0.1)], 2) if finals else None,
        "p50": round(finals[len(finals) // 2], 2) if finals else None,
        "p90": round(finals[int(len(finals) * 0.9)], 2) if finals else None,
        "required_sip": round(float(required_sip), 2) if required_sip is not None else None,
        "required_sip_typical": round(float(required_typ), 2) if required_typ is not None else None,
        "required_return": required_return(current, sip, step, months, target),
        "required_return_no_sip": (round(((target / current) ** (12 / months) - 1) * 100, 2)
                                   if months > 0 and 0 < current < target else None),
        "scenarios": scenarios, "more_years": more_years, "path": path,
        "basis": basis, "assumptions": block, "honesty": honesty, "note": note,
        "unmapped": not holdings and not alloc, "contribution_source": source,
        "linked_sips": linked, "linked_monthly": linked_monthly,
    }


def _cushion_ids(emergency) -> list[int]:
    if not isinstance(emergency, dict):
        return []
    out = []
    for i in emergency.get("instrument_ids") or []:
        try:
            out.append(int(i))
        except (TypeError, ValueError):
            continue
    return out


def funding_summary(goals: list[dict], segments: list[dict], positions: list[dict] | None, emergency: dict | None) -> dict:
    """Where the portfolio's money is spoken for (SPEC §6.4; AMENDMENTS G7; Phase 3 contract F).

    - `cushion`: the open positions whose id is in `emergency.instrument_ids`; `amount` = Σ their value.
      `emergency.cash_amount` (bank money outside the tracker, A25) is reported as `cash_amount` and never
      subtracted. `emergency` may be the `emergencyFund` setting or the brief's Cushion; None → no cushion.
    - A goal mapped to holdings (`holdings` = [{instrument_id, pct}]) earmarks Σ value × pct/100 over its mapped
      open positions; a cushion holding counts 0 there (the cushion is taken out first, as for segments).
    - A legacy goal (allocation by segment) earmarks as before: each segment's cushion-free value = max(0, segment
      value − Σ cushion value in that segment); `earmarked[].amount` = Σ over the goal's segments of cushion-free
      value × pct/100. In a segment whose goals claim more than 100%, every claim is scaled by 100/claimed_pct so no
      rupee counts twice; such a goal's row also carries `unscaled`.
    - `total` = Σ segment values; `free` = max(0, total − Σ earmarked − cushion.amount); `unassigned_value` = `free`.
    - `over_allocated` = [{segment, claimed_pct, goals[{goal_id, name, pct}]}] where claimed_pct > 100 (legacy
      allocations only: the ledger caps holding claims at 100%).
    - `claims` = {instrument_id: [{goal_id, name, pct}]} over the mapped goals; `by_holding` =
      [{instrument_id, name, value, claimed_pct, free_pct}] over the open positions with value > 0.
    """
    seg_val: dict[str, float] = {}
    for s in segments or []:
        seg_val[s["segment"]] = seg_val.get(s["segment"], 0.0) + _f(s.get("value"))
    total = sum(seg_val.values())

    ids = set(_cushion_ids(emergency))
    cushion_ids: list[int] = []
    cushion_by_seg: dict[str, float] = {}
    for p, v in _open_positions(positions):
        if p.get("id") in ids:
            cushion_ids.append(p["id"])
            seg = _segment_of(p)
            cushion_by_seg[seg] = cushion_by_seg.get(seg, 0.0) + v
    cushion_amount = sum(cushion_by_seg.values())
    cash = max(_f((emergency or {}).get("cash_amount")) if isinstance(emergency, dict) else 0.0, 0.0)
    free_val = {seg: max(0.0, v - cushion_by_seg.get(seg, 0.0)) for seg, v in seg_val.items()}

    mapped_goals = [(g, _holdings_of(g)) for g in goals or [] if _holdings_of(g)]
    allocs = [(g, parse_allocation(g.get("allocation"))) for g in goals or [] if not _holdings_of(g)]
    claimed: dict[str, float] = {}
    claims_by_seg: dict[str, list[dict]] = {}
    for g, alloc in allocs:
        for seg, pct in alloc.items():
            claimed[seg] = claimed.get(seg, 0.0) + pct
            claims_by_seg.setdefault(seg, []).append({"goal_id": g.get("id"), "name": g.get("name"), "pct": round(pct, 2)})
    scale = {seg: (100.0 / c if c > 100 + 1e-9 else 1.0) for seg, c in claimed.items()}

    claims: dict[int, list[dict]] = {}
    claimed_pct: dict[int, float] = {}
    for g, holdings in mapped_goals:
        for iid, pct in holdings:
            claims.setdefault(iid, []).append({"goal_id": g.get("id"), "name": g.get("name"), "pct": round(pct, 2)})
            claimed_pct[iid] = claimed_pct.get(iid, 0.0) + pct

    earmarked = []
    for g in goals or []:
        holdings = _holdings_of(g)
        if holdings:
            amount = sum(v * pct / 100 for p, v, pct in _mapped_positions(holdings, positions) if p.get("id") not in ids)
            earmarked.append({"goal_id": g.get("id"), "name": g.get("name"), "amount": round(amount, 2)})
            continue
        alloc = parse_allocation(g.get("allocation"))
        unscaled = sum(free_val.get(seg, 0.0) * pct / 100 for seg, pct in alloc.items())
        amount = sum(free_val.get(seg, 0.0) * pct / 100 * scale[seg] for seg, pct in alloc.items())
        row = {"goal_id": g.get("id"), "name": g.get("name"), "amount": round(amount, 2)}
        if any(scale[seg] < 1.0 for seg in alloc):
            row["unscaled"] = round(unscaled, 2)
        earmarked.append(row)

    order = {s: i for i, s in enumerate(d.SEGMENTS)}
    over = [{"segment": seg, "claimed_pct": round(c, 2), "goals": claims_by_seg[seg]}
            for seg, c in sorted(claimed.items(), key=lambda kv: (order.get(kv[0], len(order)), kv[0])) if c > 100 + 1e-9]
    by_holding = []
    for p, v in _open_positions(positions):
        c = claimed_pct.get(p.get("id"), 0.0)
        by_holding.append({"instrument_id": p.get("id"), "name": p.get("name"), "value": round(v, 2),
                           "claimed_pct": round(c, 2), "free_pct": round(max(100.0 - c, 0.0), 2)})
    earmarked_total = sum(r["amount"] for r in earmarked)
    free = round(max(0.0, total - earmarked_total - cushion_amount), 2)
    return {
        "total": round(total, 2),
        "cushion": {"amount": round(cushion_amount, 2), "cash_amount": round(cash, 2), "instrument_ids": cushion_ids},
        "earmarked": earmarked,
        "free": free,
        "unassigned_value": free,
        "over_allocated": over,
        "claims": claims,
        "by_holding": by_holding,
    }
