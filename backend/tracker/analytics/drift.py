"""Rebalance extras: where the SIP money should go, market shocks and each goal's drift from its glide path
(Phase 3; design/upgrade/analysis/phase3/contract.md, sections C and F).

sip_plan(rows, monthly_total, sip_by_group) -> SipPlan = {
    monthly, redirect: [{from_key, from_label, to_key, to_label, amount}] (move SIP money from groups over target to
    the ones under, largest first, never from EPF; SIP in a group at target counts as movable too), months_to_close (whole months to close every deficit when all SIP
    goes gap-first; None when no SIP or no deficit), after: {group_key: pct} (the mix once the gaps are closed),
    text (one plain sentence, amounts as plain rupees with Indian grouping)}
    `rows` are overview.rebalance rows (key, label, current, current_pct, target_pct, after_pct, action, amount, ...),
    `monthly_total` the monthly SIP of the active plans, `sip_by_group` {group_key: Σ monthly of the active plans
    whose instrument is in that group}. It also sets rows[].sip_now and rows[].months_to_close in place (the same
    figures overview.rebalance(sip_by_group=...) writes), so a caller that passes bare rows still gets them.
    Deficits are measured against today's total (target % × total − current); money added to close a gap lifts every
    target a little, so the real wait is a touch longer than months_to_close. EPF cannot be topped up, so its gap is
    left out of the count and its months_to_close is None.
shocks(rows, positions) -> [Shock] = [{shock_pct (−20, −10, −5, 5, 10, 20), now_value, now_equity_pct, after_value,
    after_equity_pct}] where the equity share is the portfolio's effective equity (sips.equity_share per position,
    the holding's own equity_pct first) and the "after" mix is the rows' after_pct with each group's equity share
    (India and Global stocks 100, Mutual funds by the positions' effective share, EPF, P2P and FDs & NPS 0, Gold 0 but
    alternate). The shock hits the equity part only; now_value and after_value both start from today's value, so the
    two columns compare like for like (after = today's money in the rebalanced mix).
goal_drift(goals, positions, today) -> [GoalDrift] = [{id, name, years_left, equity_now_pct, equity_path_pct,
    alternate_pct, drift_pct (now − path), tolerance_pct: 5, action: 'hold' | 'add debt' | 'add equity', amount
    (rupees to move inside the goal's current value to land on the path), unmapped}]; `goals` are the projected goal
    dicts from Services.goals (each with "holdings", "allocation" and "projection"). Glide: equity_path = the goal's
    equity_now held while years_left >= 10, then equity_now_at_10y × years_left / 10 down to 0 at the date. No mix
    history is kept yet, so the start mix (equity_now_at_10y) is today's mix: a goal inside ten years is measured
    against today's equity share scaled down by years_left / 10. Achieved goals are left out.
Money is rounded to 2 dp, percentages to 2 dp.
"""
from __future__ import annotations

import math
from datetime import date

from .. import domain as d
from . import sips as sips_mod

SHOCKS = (-20, -10, -5, 5, 10, 20)
TOLERANCE_PCT = 5
_STOCK_GROUPS = (d.GRP_EQ_IN, d.GRP_EQ_GLOBAL)


def _f(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _r(v: float, n: int = 2) -> float:
    return round(v + 0.0, n)


def effective_equity(p: dict) -> float:
    """How much of a rupee in this position is equity (0..1): the holding's own equity_pct when set, else the
    category default (sips.equity_share)."""
    ep = p.get("equity_pct")
    if ep not in (None, ""):
        try:
            return min(max(float(ep), 0.0), 100.0) / 100
        except (TypeError, ValueError):
            pass
    return sips_mod.equity_share(p.get("asset_class"), p.get("category"))


def is_alternate(p: dict) -> bool:
    return p.get("asset_class") == d.COMMODITY


def _open(positions: list[dict] | None) -> list[dict]:
    return [p for p in positions or [] if p.get("is_open", True) and _f(p.get("value")) > 0]


def mix_of(weighted: list[tuple[dict, float]]) -> dict:
    """{equity, debt, alternate} shares in % of Σ value over (position, value) pairs; zeros when nothing."""
    total = sum(v for _, v in weighted)
    if total <= 0:
        return {"equity": 0.0, "debt": 0.0, "alternate": 0.0}
    eq = sum(v * effective_equity(p) for p, v in weighted if not is_alternate(p))
    alt = sum(v for p, v in weighted if is_alternate(p))
    e, a = eq / total * 100, alt / total * 100
    return {"equity": _r(e), "debt": _r(max(100 - e - a, 0.0)), "alternate": _r(a)}


# ── the SIP plan ──

def _join(labels: list[str]) -> str:
    if not labels:
        return ""
    return labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]


def sip_plan(rows: list[dict], monthly_total: float, sip_by_group: dict[str, float]) -> dict:
    """SipPlan (module docstring)."""
    monthly = _f(monthly_total)
    sip_by_group = sip_by_group or {}
    total = sum(_f(r.get("current")) for r in rows)
    deficit: dict[str, float] = {}
    for r in rows:
        key = r["key"]
        r["sip_now"] = _r(_f(sip_by_group.get(key)))
        gap = total * _f(r.get("target_pct")) / 100 - _f(r.get("current"))
        if gap > 0.5 and key not in (d.GRP_EPF,):
            deficit[key] = gap
            r["months_to_close"] = math.ceil(gap / monthly) if monthly > 0 else None
        else:
            r["months_to_close"] = None
    dsum = sum(deficit.values())
    months = math.ceil(dsum / monthly) if dsum > 0 and monthly > 0 else None

    # after: every under group topped up to its target share of today's total; nothing sold
    after_val = {r["key"]: _f(r.get("current")) + deficit.get(r["key"], 0.0) for r in rows}
    atot = sum(after_val.values())
    after = {k: _r(v / atot * 100) if atot > 0 else 0.0 for k, v in after_val.items()}

    # redirect: the SIP in groups at or over target (never EPF), largest first, to the groups under, largest gap first
    label = {r["key"]: r.get("label") or d.GROUP_LABELS.get(r["key"], r["key"]) for r in rows}
    overs = sorted(((r["key"], r["sip_now"]) for r in rows
                    if r["sip_now"] > 0 and r["key"] != d.GRP_EPF and r["key"] not in deficit),
                   key=lambda kv: -kv[1])
    unders = sorted(deficit.items(), key=lambda kv: -kv[1])
    redirect: list[dict] = []
    pool = sum(a for _, a in overs)
    if pool > 0 and unders:
        want = [(k, pool * g / dsum) for k, g in unders]   # each under group's share of the moved money
        i, j = 0, 0
        avail = overs[0][1]
        need = want[0][1]
        while i < len(overs) and j < len(want):
            amt = min(avail, need)
            if amt >= 0.5:
                redirect.append({"from_key": overs[i][0], "from_label": label[overs[i][0]],
                                 "to_key": want[j][0], "to_label": label[want[j][0]], "amount": _r(amt)})
            avail -= amt
            need -= amt
            if avail < 0.5:
                i += 1
                avail = overs[i][1] if i < len(overs) else 0.0
            if need < 0.5:
                j += 1
                need = want[j][1] if j < len(want) else 0.0

    to_labels = _join([label[k] for k, _ in unders])
    under_sip = sum(r["sip_now"] for r in rows if r["key"] in deficit)
    if monthly <= 0 and dsum > 0:
        text = "No SIP is running, so the gaps close only with new money."
    elif dsum <= 0:
        text = "Every group is at or above its target, so the SIP can carry on as it is."
    elif not redirect and under_sip <= 0:
        text = "The running SIP cannot be pointed elsewhere, so the gaps close only with new money."
    elif redirect:
        moved = sum(x["amount"] for x in redirect)
        text = (f"Point your {d.inr(moved)} a month at {to_labels} and the gap closes in about {months} "
                f"month{'s' if months != 1 else ''}, with no sale and no tax.")
    else:
        text = (f"Keep your {d.inr(monthly)} a month going to {to_labels} and the gap closes in about {months} "
                f"month{'s' if months != 1 else ''}, with no sale and no tax.")
    return {"monthly": _r(monthly), "redirect": redirect, "months_to_close": months, "after": after, "text": text}


# ── market shocks ──

def group_equity_shares(positions: list[dict]) -> dict[str, float]:
    """Equity share (0..1) of a rupee in each group: stocks 1, mutual funds by the open positions' effective share
    (1 when there are none), everything else 0."""
    mf = [(p, _f(p.get("value"))) for p in positions if p.get("group") == d.GRP_MF]
    mf_total = sum(v for _, v in mf)
    mf_share = sum(v * effective_equity(p) for p, v in mf) / mf_total if mf_total > 0 else 1.0
    return {g: (1.0 if g in _STOCK_GROUPS else mf_share if g == d.GRP_MF else 0.0) for g in d.GROUPS}


def shocks(rows: list[dict], positions: list[dict] | None) -> list[dict]:
    """[Shock] (module docstring); empty when the portfolio has no open value."""
    pos = _open(positions)
    now_value = sum(_f(p.get("value")) for p in pos)
    if now_value <= 0:
        return []
    now_eq = sum(_f(p.get("value")) * effective_equity(p) for p in pos if not is_alternate(p)) / now_value
    shares = group_equity_shares(pos)
    after_eq = sum(_f(r.get("after_pct")) / 100 * shares.get(r["key"], 0.0) for r in rows)
    after_eq = min(max(after_eq, 0.0), 1.0)
    out = []
    for s in SHOCKS:
        k = s / 100
        out.append({"shock_pct": s, "now_value": _r(now_value * (1 + k * now_eq)), "now_equity_pct": _r(now_eq * 100),
                    "after_value": _r(now_value * (1 + k * after_eq)), "after_equity_pct": _r(after_eq * 100)})
    return out


# ── each goal's drift from its glide path ──

def _goal_mix(goal: dict, positions: list[dict], proj: dict) -> tuple[dict, float, bool]:
    """(mix {equity, debt, alternate}, current value, unmapped) from the projection when it carries a mix, else
    worked out from the goal's holdings, else from its segment allocation."""
    holdings = [h for h in goal.get("holdings") or [] if _f(h.get("pct")) > 0]
    alloc = goal.get("allocation") or {}
    if isinstance(alloc, str):
        try:
            import json
            alloc = json.loads(alloc)
        except ValueError:
            alloc = {}
    alloc = {k: _f(v) for k, v in alloc.items() if _f(v) > 0}
    unmapped = bool(proj.get("unmapped")) if "unmapped" in proj else not holdings and not alloc
    mix = proj.get("mix")
    if isinstance(mix, dict) and all(k in mix for k in ("equity", "debt", "alternate")):
        return ({k: _f(mix[k]) for k in ("equity", "debt", "alternate")}, _f(proj.get("current")), unmapped)
    by_id = {p.get("id"): p for p in positions}
    weighted: list[tuple[dict, float]] = []
    if holdings:
        for h in holdings:
            p = by_id.get(h.get("instrument_id"))
            if p:
                weighted.append((p, _f(p.get("value")) * _f(h["pct"]) / 100))
    elif alloc:
        for p in positions:
            seg = p.get("segment")
            if seg in alloc:
                weighted.append((p, _f(p.get("value")) * alloc[seg] / 100))
    current = _f(proj.get("current")) if "current" in proj else sum(v for _, v in weighted)
    return mix_of(weighted), current, unmapped


def glide_equity(equity_now: float, years_left: float) -> float:
    """The equity share the goal should hold now: equity_now while 10 or more years are left, then straight down
    to 0 at the target date. The start mix is today's mix because no mix history exists yet."""
    if years_left >= 10:
        return equity_now
    return equity_now * max(years_left, 0.0) / 10


def goal_drift(goals: list[dict], positions: list[dict] | None, today: date) -> list[dict]:
    """[GoalDrift] (module docstring)."""
    pos = _open(positions)
    out = []
    for g in goals or []:
        if (g.get("status") or "active") == "achieved":
            continue
        proj = g.get("projection") or {}
        if "months_left" in proj:
            months = int(_f(proj.get("months_left")))
        else:
            try:
                td = date.fromisoformat(str(g.get("target_date"))[:10])
                months = max((td.year - today.year) * 12 + (td.month - today.month), 0)
            except (TypeError, ValueError):
                months = 0
        years = months / 12
        mix, current, unmapped = _goal_mix(g, pos, proj)
        eq_now = mix["equity"]
        eq_path = glide_equity(eq_now, years)
        drift = eq_now - eq_path
        if drift > TOLERANCE_PCT:
            action = "add debt"
        elif drift < -TOLERANCE_PCT:
            action = "add equity"
        else:
            action = "hold"
        amount = abs(drift) * current / 100 if action != "hold" else 0.0
        out.append({"id": g.get("id"), "name": g.get("name"), "years_left": _r(years), "equity_now_pct": _r(eq_now),
                    "equity_path_pct": _r(eq_path), "alternate_pct": _r(mix["alternate"]), "drift_pct": _r(drift),
                    "tolerance_pct": TOLERANCE_PCT, "action": action, "amount": _r(amount), "unmapped": bool(unmapped)})
    return out
