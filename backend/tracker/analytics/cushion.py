"""Emergency money: which holdings can stand as a cushion and how many months of spending they cover."""
from __future__ import annotations

import re
from datetime import date

from .. import domain as d
from . import assumptions as A

DEFAULT_CUSHION_TARGET = 6
CUSHION_FD_DAYS = 365
_LIQUID_MF = re.compile(r"liquid|overnight|money market", re.I)


def _f(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _is_debt_mf(p: dict) -> bool:
    """A debt mutual fund in the Book's sense (G15, E15): `assumptions.book_key` maps it to MF_DEBT. The name is
    never read, so "Liquid" in a fund's name alone does not make it a cushion candidate."""
    return p.get("asset_class") == d.MUTUAL_FUND and A.book_key(p) == A.MF_DEBT


# ── exported helpers (A6) ──
def cushion_state(port: dict, settings: dict | None, today: date) -> dict:
    """The emergency cushion (A6 `Cushion`, A25).

    months = (Σ value of `emergencyFund.instrument_ids` + `emergencyFund.cash_amount`) / `monthly_expenses`.
    `cash_amount` is bank money the user declares; it counts toward the cushion only, never toward the
    portfolio. With no `monthly_expenses` the cushion is not set (`months` None).

    Candidates (SPEC §7.7 auto-suggest), sorted by liquidity: the USD wallet, then liquid MFs, then other debt
    MFs, then FDs maturing within a year by maturity date.
    """
    ef = (settings or {}).get("emergencyFund") or {}
    if not isinstance(ef, dict):
        ef = {}
    positions = port.get("positions") or []
    ids = [int(i) for i in (ef.get("instrument_ids") or []) if str(i).lstrip("-").isdigit()]
    chosen = set(ids)
    held = sum(_f(p.get("value")) for p in positions if p.get("id") in chosen and p.get("is_open"))
    cash = max(_f(ef.get("cash_amount")), 0.0)
    expenses = _f(ef.get("monthly_expenses")) or None
    target = int(ef.get("months_target") or DEFAULT_CUSHION_TARGET)
    amount = held + cash

    ranked: list[tuple[tuple, dict]] = []
    for p in positions:
        if not p.get("is_open") or _f(p.get("value")) <= 0:
            continue
        ac = p.get("asset_class")
        row = {"instrument_id": p.get("id"), "name": p.get("name"), "value": round(_f(p.get("value")), 2)}
        if ac == d.CASH:
            ranked.append(((0, 0, ""), {**row, "kind": "usd"}))
        elif _is_debt_mf(p):
            liquid = any(_LIQUID_MF.search(p.get(k) or "") for k in ("category", "sub_category", "name"))
            ranked.append(((1, 0 if liquid else 1, p.get("name") or ""), {**row, "kind": "mf_debt"}))
        elif ac == d.FIXED_DEPOSIT and p.get("days_to_maturity") is not None and 0 <= p["days_to_maturity"] <= CUSHION_FD_DAYS:
            ranked.append(((2, p["days_to_maturity"], p.get("maturity_date") or ""), {**row, "kind": "fd"}))
    candidates = [r for _, r in sorted(ranked, key=lambda x: x[0])]
    is_set = bool(expenses and expenses > 0)
    return {
        "set": is_set,
        "months": round(amount / expenses, 2) if is_set else None,
        "target_months": target,
        "monthly_expenses": round(expenses, 2) if expenses else None,
        "amount": round(amount, 2),
        "cash_amount": round(cash, 2),
        "instrument_ids": ids,
        "candidates": candidates,
        "candidates_amount": round(sum(c["value"] for c in candidates), 2),
    }
