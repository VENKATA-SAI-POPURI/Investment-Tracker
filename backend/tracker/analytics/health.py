"""The portfolio health score (Phase 3; design/upgrade/analysis/phase3/contract.md, sections C and F).

score(port, view, funding, goals, today) -> Health = {
    score (0-100 int), grade ('Excellent' >= 85, 'Good' >= 70, 'Fair' >= 55, else 'Needs care'),
    components: [{key, label, weight, score, note, missing (weight × (100 − score) / 100, 1 dp)}],
    focus: {key, label, note}}

Five components, each scored 0-100 and weighted (WEIGHTS):

* diversification 25: over the open, non-cash positions with value > 0, weights = value ÷ their total (positions may
  not carry "weight", so it is derived). Effective holdings = 1 ÷ HHI (HHI = Σ weight²). Base = effective ÷ 10 × 100
  (ten effective holdings is full marks), less 2 points for every point the largest weight sits above 15%. One
  holding scores 0; no holdings scores 50 with 'No holdings yet'.
* discipline 20: Σ|gap| over view.groups whose gap is not None, score = 100 − 4 × Σ|gap|. No group with a gap →
  50 and 'No targets set yet'. Targets met → 100.
* risk 20: 100 less 5 a holding without a price (view.totals.missing_prices, else counted from positions), less
  5 a point of the portfolio that is P2P lending overdue or at risk (outstanding of P2P positions with
  overdue_days > 0 or at_risk > 0), less 2 a point the effective equity share sits above 90% or below 20%.
  Effective equity = Σ value × equity share (instrument.equity_pct ÷ 100 when the position carries it, else
  analytics.sips.equity_share(asset_class, category)). Nothing to measure → 50.
* goals 15: goals that are not paused, share with projection.status in (on_track, achieved) × 70, plus
  (1 − unassigned share) × 30 where unassigned share = funding.unassigned_value (or free) ÷ funding.total; without a
  funding summary the share of goals on track counts for everything. No goals → 50 and 'No goals yet'.
* returns 20: view.market.diff not None → 60 + diff × 4 (points a year ahead of the same money in the market);
  else 50 + view.totals.xirr × 3 (xirr None → 50).

score = Σ score × weight ÷ Σ weight, rounded; focus = the component with the most points missing (first in WEIGHTS
order on a tie). Notes are one plain sentence each, rupees in Indian grouping (domain.inr). `view` is the overview
dict being built (without "health"); `funding` may be None; `goals` are the projected goal rows (each with
"projection"; a bare projection dict is read too).
"""
from __future__ import annotations

from datetime import date

from .. import domain as d
from .sips import equity_share

GRADES = ((85, "Excellent"), (70, "Good"), (55, "Fair"), (0, "Needs care"))
WEIGHTS = (("diversification", "Diversification", 25), ("discipline", "Discipline", 20), ("risk", "Risk", 20),
           ("goals", "Goals", 15), ("returns", "Returns", 20))
FULL_EFFECTIVE = 10.0      # effective holdings that earn full diversification marks
LARGEST_OK_PCT = 15.0      # the largest weight may reach this before it costs points
EQUITY_HIGH_PCT, EQUITY_LOW_PCT = 90.0, 20.0
OK_STATUSES = ("on_track", "achieved")


def grade_of(score: float) -> str:
    return next(g for lo, g in GRADES if score >= lo)


def _f(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _clamp(v: float) -> float:
    return max(0.0, min(100.0, v))


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _open(port: dict) -> list[dict]:
    return [p for p in port.get("positions") or []
            if p.get("is_open") and p.get("asset_class") != d.CASH and p.get("status") != "wallet" and _f(p.get("value")) > 0]


def _equity_of(p: dict) -> float:
    pct = p.get("equity_pct")
    if pct is not None:
        try:
            return max(0.0, min(100.0, float(pct))) / 100
        except (TypeError, ValueError):
            pass
    return equity_share(p.get("asset_class"), p.get("category"))


def _diversification(positions: list[dict]) -> tuple[float, str]:
    total = sum(_f(p["value"]) for p in positions)
    if total <= 0:
        return 50.0, "No holdings yet."
    weights = [_f(p["value"]) / total for p in positions]
    hhi = sum(w * w for w in weights)
    effective = 1 / hhi if hhi > 0 else 0.0
    largest = max(weights) * 100
    s = _clamp(effective / FULL_EFFECTIVE * 100 - max(largest - LARGEST_OK_PCT, 0) * 2)
    verb = "acts" if len(positions) == 1 else "act"
    note = f"{_plural(len(positions), 'holding')} {verb} like about {effective:.1f}; the largest is {largest:.0f}% of everything."
    return s, note


def _discipline(view: dict) -> tuple[float, str]:
    gaps = [abs(_f(g.get("gap"))) for g in view.get("groups") or [] if g.get("gap") is not None]
    if not gaps:
        return 50.0, "No targets set yet"
    total = sum(gaps)
    if total < 0.5:
        return 100.0, "Your mix matches your targets."
    return _clamp(100 - total * 4), f"Your mix is {total:.1f} points away from your targets in all."


def _risk(port: dict, view: dict, positions: list[dict]) -> tuple[float, str]:
    total = sum(_f(p["value"]) for p in positions)
    missing = (view.get("totals") or {}).get("missing_prices")
    if missing is None:
        missing = [p["name"] for p in positions if p.get("asset_class") in d.TRADABLE and not p.get("has_price")]
    unpriced = len(missing)
    if total <= 0:
        return 50.0, "Nothing to measure yet."
    at_risk = sum(_f(p.get("outstanding", p.get("value"))) for p in positions
                  if p.get("asset_class") == d.P2P and (_f(p.get("overdue_days")) > 0 or _f(p.get("at_risk")) > 0))
    at_risk_pct = at_risk / total * 100
    equity_pct = sum(_f(p["value"]) * _equity_of(p) for p in positions) / total * 100
    s = _clamp(100 - unpriced * 5 - at_risk_pct * 5
               - max(equity_pct - EQUITY_HIGH_PCT, 0) * 2 - max(EQUITY_LOW_PCT - equity_pct, 0) * 2)
    parts = [f"Equity is {equity_pct:.0f}% of everything"]
    if unpriced:
        parts.append(f"{_plural(unpriced, 'holding has', 'holdings have')} no price")
    if at_risk > 0:
        parts.append(f"{d.inr(at_risk)} of P2P lending is overdue or at risk")
    return s, "; ".join(parts) + "."


def _goals(goals: list[dict], funding: dict | None) -> tuple[float, str]:
    live = [g for g in goals or [] if (g.get("status") or "active") != "paused"]
    if not live:
        return 50.0, "No goals yet"
    ok = sum(1 for g in live if (g.get("projection") or g).get("status") in OK_STATUSES)
    share_ok = ok / len(live)
    note = f"{ok} of {_plural(len(live), 'goal')} on track"
    total = _f((funding or {}).get("total"))
    if funding is None or total <= 0:
        return _clamp(share_ok * 100), note + "."
    unassigned = _f(funding.get("unassigned_value", funding.get("free")))
    share_free = max(0.0, min(1.0, unassigned / total))
    note += f"; {d.inr(unassigned)} is not assigned to any goal." if unassigned > 0.5 else "; everything is assigned to a goal."
    return _clamp(share_ok * 70 + (1 - share_free) * 30), note


def _returns(view: dict) -> tuple[float, str]:
    diff = (view.get("market") or {}).get("diff")
    if diff is not None:
        diff = _f(diff)
        side = "Ahead of" if diff >= 0 else "Behind"
        return _clamp(60 + diff * 4), f"{side} the market by {abs(diff):.1f} points a year on the same money."
    x = (view.get("totals") or {}).get("xirr")
    if x is None:
        return 50.0, "No return a year yet."
    return _clamp(50 + _f(x) * 3), f"Return a year is {_f(x):.1f}%; no market comparison yet."


def score(port: dict, view: dict, funding: dict | None, goals: list[dict], today: date) -> dict:
    """Health (module docstring)."""
    positions = _open(port)
    raw = {
        "diversification": _diversification(positions),
        "discipline": _discipline(view),
        "risk": _risk(port, view, positions),
        "goals": _goals(goals, funding),
        "returns": _returns(view),
    }
    comps = []
    for key, label, weight in WEIGHTS:
        s, note = raw[key]
        s = int(round(_clamp(s)))
        comps.append({"key": key, "label": label, "weight": weight, "score": s, "note": note,
                      "missing": round(weight * (100 - s) / 100, 1)})
    total_w = sum(c["weight"] for c in comps)
    overall = int(round(sum(c["score"] * c["weight"] for c in comps) / total_w)) if total_w else 0
    focus = max(comps, key=lambda c: c["missing"]) if comps else {"key": "", "label": "", "note": ""}
    return {"score": overall, "grade": grade_of(overall), "components": comps,
            "focus": {"key": focus["key"], "label": focus["label"], "note": focus["note"]}}
