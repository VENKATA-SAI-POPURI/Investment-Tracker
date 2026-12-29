"""Buckets: user-defined groups of holdings (Phase 3; design/upgrade/analysis/phase3/contract.md, sections C and F).

view(port, txns, buckets, today) -> BucketsView = {
    buckets: Bucket[], unbucketed: Bucket (id None, name 'Not in a bucket', expected_return None, vs_expected None),
    totals: {value (the portfolio), grouped (Σ value of open positions in at least one bucket), not_in_bucket,
             count (open positions in the portfolio)}
}
Bucket = {id, name, description, expected_return, position, members: [instrument_id], value, day_change, day_change_pct,
          gain, gain_pct, xirr, xirr_est (True when no member has flows and xirr is the gain-based estimate), count,
          share_pct (of the portfolio value), vs_expected (xirr − expected_return; None when either is None),
          mix: {equity, debt, alternate}, holdings: [{instrument_id, name, group, asset_class, value, invested, gain,
          gain_pct, xirr, weight_pct}]}.

Rules
- A bucket's holdings are its members that are open positions today; a member that was sold out stays in `members`
  but adds nothing. A holding may sit in several buckets, so bucket values need not add up to the portfolio.
- gain = value − money put in, where money put in = −Σ flows (buys less sales, payouts and repayments), the same
  figure overview.group_view uses for a group; gain_pct = gain / put in. A holding's gain is its total_return
  (realised + income + unrealised) over its invested.
- Pooled XIRR = xirr over each member's flows (BUY = −amount, every other cash type = +amount, as portfolio.py does
  for the position; FX_IN/FX_OUT for a USD wallet) plus (today, Σ value). When that is undefined (no member has
  flows, or everything was bought today) xirr is the gain-based yearly estimate over the value-weighted holding
  period since each holding's first_date, flagged xirr_est; None when no holding has a first_date.
- mix: a holding's equity share = instrument.equity_pct/100 when set (positions carry "equity_pct" once
  portfolio._base exposes it; until then the category default), else analytics.sips.equity_share(asset_class,
  category); a commodity is alternate; the rest is debt. Shares of the bucket's value in %, adding to 100.
- day_change_pct = day_change / (value − day_change), as the portfolio totals do.
Money is rounded to 2 dp, percentages to 2 dp.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from .. import domain as d
from .portfolio import EPS, _f, position_flows, r2, to_date
from .sips import equity_share
from .xirr import xirr

UNBUCKETED = "Not in a bucket"
MIN_YEARS = 1 / 365.0   # a holding period shorter than a day gives no yearly estimate


def empty_bucket(bid: int | None = None, name: str = UNBUCKETED, position: int = 0) -> dict:
    """A Bucket with every figure at zero and no holdings."""
    return {"id": bid, "name": name, "description": None, "expected_return": None, "position": position, "members": [],
            "value": 0.0, "day_change": 0.0, "day_change_pct": None, "gain": 0.0, "gain_pct": None, "xirr": None,
            "xirr_est": False, "count": 0, "share_pct": 0.0, "vs_expected": None,
            "mix": {"equity": 0.0, "debt": 0.0, "alternate": 0.0}, "holdings": []}


def _flows(p: dict, ts: list[dict], today: date) -> list[tuple[date, float]]:
    """One position's cash flows from the investor's side, the way its own XIRR is measured."""
    if p["asset_class"] == d.CASH:
        return [(to_date(t["date"]), -_f(t["amount"]) if t["type"] == d.FX_IN else _f(t["amount"]))
                for t in ts if t["type"] in (d.FX_IN, d.FX_OUT)]
    if p.get("status") == "wallet" and p.get("wallet_flows") is not None:   # the synthetic P2P wallet
        return [(to_date(dt), float(a)) for dt, a in p.get("wallet_flows") or []]
    return position_flows(p, ts, today)


def equity_of(p: dict) -> float:
    """Effective equity share (0..1) of one position: the instrument's equity_pct when set, else the category default."""
    e = p.get("equity_pct")
    if e is not None:
        try:
            return min(max(float(e), 0.0), 100.0) / 100
        except (TypeError, ValueError):
            pass
    return equity_share(p.get("asset_class"), p.get("category"))


def _mix(holdings: list[dict]) -> dict:
    total = sum(h["value"] for h in holdings)
    if total <= EPS:
        return {"equity": 0.0, "debt": 0.0, "alternate": 0.0}
    equity = alternate = 0.0
    for h in holdings:
        p = h["_pos"]
        if p["asset_class"] == d.COMMODITY:
            alternate += h["value"]
        else:
            equity += h["value"] * equity_of(p)
    eq, alt = round(equity / total * 100, 2), round(alternate / total * 100, 2)
    return {"equity": eq, "debt": round(100 - eq - alt, 2), "alternate": alt}


def _estimate(holdings: list[dict]) -> float | None:
    """Yearly return implied by gain over invested, across the value-weighted holding period since first_date."""
    weighted = sum(h["value"] * h["_years"] for h in holdings if h["_years"] is not None)
    weight = sum(h["value"] for h in holdings if h["_years"] is not None)
    invested = sum(h["invested"] for h in holdings)
    gain = sum(h["gain"] for h in holdings)
    if weight <= EPS or invested <= EPS:
        return None
    years = weighted / weight
    if years < MIN_YEARS:
        return None
    ratio = (invested + gain) / invested
    if ratio <= 0:
        return -100.0
    return round((ratio ** (1 / years) - 1) * 100, 2)


def _holding(p: dict, today: date) -> dict:
    invested = _f(p.get("invested"))
    gain = _f(p.get("total_return"))
    first = p.get("first_date")
    return {"instrument_id": p["id"], "name": p["name"], "group": p.get("group"), "asset_class": p["asset_class"],
            "value": _f(p["value"]), "invested": r2(invested), "gain": r2(gain),
            "gain_pct": r2(gain / invested * 100) if invested > EPS else None, "xirr": p.get("xirr"), "weight_pct": 0.0,
            "_pos": p, "_years": (today - to_date(first)).days / 365.0 if first else None}


def _bucket(row: dict, positions: list[dict], flows_of: dict[int, list], total_value: float, today: date,
            position: int) -> dict:
    out = empty_bucket(row.get("id"), row.get("name") or UNBUCKETED, position)
    out["description"] = row.get("description")
    out["expected_return"] = row.get("expected_return")
    out["members"] = list(row.get("members") or [])
    holdings = [_holding(p, today) for p in positions]
    value = sum(h["value"] for h in holdings)
    day_change = sum(_f(h["_pos"].get("day_change")) for h in holdings)
    flows = [f for h in holdings for f in flows_of.get(h["instrument_id"], [])]
    put_in = -sum(a for _, a in flows)
    gain = value - put_in
    pooled = xirr(flows + ([(today, value)] if value > EPS else []))
    est = False
    if pooled is not None:
        rate: float | None = round(pooled * 100, 2)
    else:
        rate = _estimate(holdings)
        est = rate is not None
    mix = _mix(holdings)
    for h in holdings:
        h["weight_pct"] = round(h["value"] / value * 100, 2) if value > EPS else 0.0
        h["value"] = r2(h["value"])
        h.pop("_pos"); h.pop("_years")
    expected = row.get("expected_return")
    out.update({
        "value": r2(value), "day_change": r2(day_change),
        "day_change_pct": r2(day_change / (value - day_change) * 100) if value - day_change > EPS else None,
        "gain": r2(gain), "gain_pct": r2(gain / put_in * 100) if put_in > EPS else None,
        "xirr": rate, "xirr_est": est, "count": len(holdings),
        "share_pct": round(value / total_value * 100, 2) if total_value > EPS else 0.0,
        "vs_expected": round(rate - float(expected), 2) if rate is not None and expected is not None else None,
        "mix": mix, "holdings": holdings,
    })
    return out


def view(port: dict, txns: list[dict], buckets: list[dict], today: date) -> dict:
    """BucketsView over the memoised portfolio (`port`, read-only), its transactions and the ledger's bucket rows
    (each with "members")."""
    positions = port.get("positions") or []
    total_value = sum(_f(p["value"]) for p in positions)
    open_by_id = {p["id"]: p for p in positions if p.get("is_open") and isinstance(p.get("id"), int) and p["id"] > 0}
    by_inst: dict[int, list[dict]] = defaultdict(list)
    for t in txns or []:
        by_inst[t["instrument_id"]].append(t)
    flows_of = {iid: _flows(p, sorted(by_inst.get(iid, []), key=lambda x: (str(x["date"])[:10], x.get("id") or 0)), today)
                for iid, p in open_by_id.items()}

    rows, grouped_ids = [], set()
    for n, b in enumerate(buckets or []):
        members = [m for m in (b.get("members") or []) if m in open_by_id]
        grouped_ids.update(members)
        rows.append(_bucket(b, [open_by_id[m] for m in members], flows_of, total_value, today,
                            b.get("position") if b.get("position") is not None else n))
    rest = [p for iid, p in open_by_id.items() if iid not in grouped_ids]
    unbucketed = _bucket({"id": None, "name": UNBUCKETED, "members": [p["id"] for p in rest]}, rest, flows_of, total_value,
                         today, len(rows))
    unbucketed["vs_expected"] = None
    grouped = sum(_f(open_by_id[i]["value"]) for i in grouped_ids)
    return {"buckets": rows, "unbucketed": unbucketed,
            "totals": {"value": r2(total_value), "grouped": r2(grouped), "not_in_bucket": unbucketed["value"],
                       "count": len(open_by_id)}}
