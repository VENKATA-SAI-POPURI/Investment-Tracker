"""The household: each person's share of what the family holds, and everyone together (Phase 5, contract C).

view(members, data, port, usd_inr, p2p_recovery, today) -> FamilyView = {
    people: [{owner, name, relation, self, login, role, count, put_in, value, day_change, day_change_pct, gain, xirr,
              share, equity_value, mix: {equity, debt, alternate}}],
    household: {count, put_in, value, day_change, day_change_pct, gain, xirr, equity_value, mix},
    note
}

Rules
- A person's figures are compute_portfolio over the instruments, transactions and cash movements that carry their
  email as owner, exactly as reports.r_summary(group='member') does, with the household's usd_inr and p2p_recovery.
  count = open positions, put_in = cost of what they hold, gain = unrealised + realised + income, xirr = their pooled
  yearly return. A person with no holdings is listed with zeros, share 0 and no XIRR.
- share = value ÷ household value × 100; equity_value = Σ open position value × its effective equity share
  (buckets.equity_of); mix follows buckets._mix (a commodity is alternate, the rest is debt), adding to 100.
- day_change_pct = day_change ÷ (value − day_change) × 100 when that base is positive.
- household comes from the scope's portfolio totals: its pooled XIRR is the family's own, not an average.
- Order: self first, then by value descending.
Money is rounded to 2 dp, percentages to 2 dp.
"""
from __future__ import annotations

from datetime import date

from .buckets import _mix, equity_of
from .portfolio import EPS, _f, compute_portfolio, r2

NOTE = ("A person is a label on holdings: whoever imports or types an entry owns it. Someone who can sign in sees only "
        "their own; an admin sees everyone.")


def _zero_totals() -> dict:
    return {"count": 0, "put_in": 0.0, "value": 0.0, "day_change": None, "day_change_pct": None, "gain": 0.0, "xirr": None,
            "equity_value": 0.0, "mix": {"equity": 0.0, "debt": 0.0, "alternate": 0.0}}


def _exposure(positions: list[dict]) -> tuple[float, dict]:
    """(equity_value, mix) over the open positions that are worth something."""
    held = [{"value": _f(p.get("value")), "_pos": p} for p in positions if p.get("is_open", True) and _f(p.get("value")) > EPS]
    equity = sum(h["value"] * equity_of(h["_pos"]) for h in held)
    return r2(equity), _mix(held)


def _figures(totals: dict, positions: list[dict]) -> dict:
    """The money figures of one portfolio (a person's or the household's) in the FamilyView shape."""
    value, day_change = _f(totals.get("value")), totals.get("day_change")
    base = value - _f(day_change)
    equity_value, mix = _exposure(positions)
    return {"count": int(totals.get("open_positions") or 0), "put_in": r2(_f(totals.get("cost"))), "value": r2(value),
            "day_change": r2(day_change) if day_change is not None else None,
            "day_change_pct": r2(_f(day_change) / base * 100) if day_change is not None and base > EPS else None,
            "gain": r2(_f(totals.get("total_gain"))), "xirr": totals.get("xirr"), "equity_value": equity_value, "mix": mix}


def view(members: list[dict], data: dict, port: dict, usd_inr: float | None, p2p_recovery: float, today: date) -> dict:
    """FamilyView (contract C) for the people the caller may see.

    members: members_view()['members'] rows ({email, name, role, self, relation?, login?}; the route passes them in so
             this module and services.py stay flask-free).
    data:    the scope's ledger data: {instruments, transactions, cash_movements} (Services.portfolio's second value;
             SHARED AND READ-ONLY).
    port:    the scope's memoised portfolio (compute_portfolio output; SHARED AND READ-ONLY); its totals give the
             household's pooled XIRR, usd_inr and p2p_recovery.
    usd_inr, p2p_recovery: passed to compute_portfolio per person exactly as reports.r_summary(group='member') does.
    today:   the day the figures are for.
    """
    instruments = data.get("instruments") or []
    transactions = data.get("transactions") or []
    cash = data.get("cash_movements") or []
    by_owner: dict[str, list[dict]] = {}
    for i in instruments:
        by_owner.setdefault((i.get("owner") or "").lower(), []).append(i)
    household = _figures(port["totals"], port.get("positions") or []) if port.get("totals") else _zero_totals()
    total_value = household["value"]

    people = []
    for m in members:
        email = m.get("email") or ""
        key = email.lower()
        insts = by_owner.get(key, [])
        if insts:
            ids = {i["id"] for i in insts}
            sub = compute_portfolio(insts, [t for t in transactions if t.get("instrument_id") in ids], usd_inr, today=today,
                                    p2p_recovery=p2p_recovery, cash=[c for c in cash if (c.get("owner") or "").lower() == key])
            fig = _figures(sub["totals"], sub["positions"])
        else:
            fig = _zero_totals()
        fig["share"] = r2(fig["value"] / total_value * 100) if total_value > EPS else 0.0
        people.append({"owner": email, "name": m.get("name") or email.split("@")[0], "relation": m.get("relation") or None,
                       "self": bool(m.get("self")), "login": bool(m.get("login", True)), "role": m.get("role") or "user", **fig})
    people.sort(key=lambda p: (not p["self"], -p["value"], p["name"].lower()))
    return {"people": people, "household": household, "note": NOTE}
