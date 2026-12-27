"""SIP plans: the instalment schedule, adherence and what is due next.

Implements SPEC Part 1 §2 P1.6 (engine) and Part 2 §7.6, as amended by AMENDMENTS A11 and E18.
A pure module: it reads the plans, transactions and instruments it is handed and never touches the
database or services. It imports only ``domain`` and the standard library; ``forecast`` will import it
(W3-B5), so it must never import ``forecast``.

* ``due_dates(plan, start, end)`` lists a plan's instalment dates inside [start, end].
* ``sip_adherence(sips, txns, instruments, today, months=6, *, skipped=None)`` matches BUYs to instalments
  and scores each plan (the shape ``actions._rules_adherence`` and ``auto_done`` read).
* ``next_due(sips, today, horizon=90)`` lists the instalments due from today for `horizon` days.

Schedule rules (E18):

* monthly: ``day_of_month`` of every month, clamped to the month's last day (31 → 28 Feb).
* quarterly: every 3 months counted from the anchor's month, on ``day_of_month``.
* weekly: every 7 days from the anchor (``day_of_month`` is not used).
* yearly: once a year in the anchor's month, on ``day_of_month``.

The anchor is ``start_date``, or ``created_at[:10]`` when the plan has none. The anchor is also the first
day an instalment can fall on (see AMENDMENTS W2-B3 decisions), ``end_date`` is the last, and an inactive
plan (``active = 0``) has no instalments at all.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta


# Instalments per month by frequency. A local copy of forecast.SIP_PER_MONTH (E18); a test keeps them equal.
SIP_PER_MONTH = {"monthly": 1, "quarterly": 1 / 3, "weekly": 52 / 12, "yearly": 1 / 12}


# ── small helpers ──

def _f(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _date(v) -> date | None:
    """A date from a date, or the first 10 characters of an ISO string; None when unparseable."""
    if isinstance(v, date):
        return v
    if not v:
        return None
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _is_active(plan: dict) -> bool:
    a = plan.get("active", 1)
    if a is None:
        return True
    if isinstance(a, str):
        return a.strip().lower() not in ("0", "false", "no", "")
    return bool(a)


def _freq(plan: dict) -> str:
    f = str(plan.get("frequency") or "monthly").strip().lower()
    return f if f in SIP_PER_MONTH else "monthly"


def _dom(plan: dict) -> int:
    try:
        return min(max(int(plan.get("day_of_month") or 1), 1), 31)
    except (TypeError, ValueError):
        return 1


def _anchor(plan: dict) -> date | None:
    """start_date, or created_at's date when the plan has no start_date (E18)."""
    return _date(plan.get("start_date")) or _date(plan.get("created_at"))


def _on_day(y: int, m: int, dom: int) -> date:
    return date(y, m, min(dom, calendar.monthrange(y, m)[1]))


def _months_between(lo: date, hi: date):
    """(year, month) for every calendar month that overlaps [lo, hi]."""
    y, m = lo.year, lo.month
    while (y, m) <= (hi.year, hi.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _whole_years(a: date, b: date) -> int:
    """Whole years from a to b (0 when b is before a)."""
    if b <= a:
        return 0
    return b.year - a.year - ((b.month, b.day) < (a.month, a.day))


def step_up_factor(plan: dict, due: date) -> float:
    """(1 + step_up_pct/100) ^ whole years from the anchor to `due` (E18)."""
    step = _f(plan.get("step_up_pct"))
    anchor = _anchor(plan)
    if not step or anchor is None:
        return 1.0
    return (1 + step / 100) ** _whole_years(anchor, due)


def planned_amount(plan: dict, due: date) -> float:
    """The instalment due on `due`: amount × the step-up factor."""
    return _f(plan.get("amount")) * step_up_factor(plan, due)


# ── schedule ──

def due_dates(plan: dict, start: date, end: date) -> list[date]:
    """The plan's instalment dates inside [start, end], ascending.

    Respects ``active`` (an inactive plan has none), the anchor (``start_date``, else ``created_at``) as the
    first possible date and ``end_date`` as the last. See the module docstring for the cadence rules.
    """
    if not _is_active(plan):
        return []
    anchor = _anchor(plan)
    lo = max(start, anchor) if anchor else start
    stop = _date(plan.get("end_date"))
    hi = min(end, stop) if stop else end
    if lo > hi:
        return []
    freq, dom = _freq(plan), _dom(plan)
    out: list[date] = []
    if freq == "weekly":
        base = anchor or start
        k = max(0, -(-(lo - base).days // 7))   # first k with base + 7k ≥ lo
        day = base + timedelta(days=7 * k)
        while day <= hi:
            out.append(day)
            day += timedelta(days=7)
        return out
    anchor_month = anchor.month if anchor else 1
    for y, m in _months_between(lo, hi):
        if freq == "quarterly" and (m - anchor_month) % 3:
            continue
        if freq == "yearly" and m != anchor_month:
            continue
        day = _on_day(y, m, dom)
        if lo <= day <= hi:
            out.append(day)
    return out


# ── adherence ──


def _monthly_equiv(plan: dict, today: date) -> float:
    """amount × SIP_PER_MONTH for a plan running today (the rule forecast.monthly_sip_total uses), else 0."""
    if not _is_active(plan):
        return 0.0
    start, stop = _date(plan.get("start_date")), _date(plan.get("end_date"))
    if (start and start > today) or (stop and stop < today):
        return 0.0
    return round(_f(plan.get("amount")) * SIP_PER_MONTH[_freq(plan)], 2)
