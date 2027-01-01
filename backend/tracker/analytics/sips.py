"""The SIP page's read model: every plan with what it costs a month, what has been paid against it and when the
next instalment falls; the funds bought every month without a plan; the lump sums; and the totals by goal and
by category.

Pure functions over (plans, instruments, txns, goals, today). Imports only ``domain``, ``plans``, ``smart`` and the
standard library; it never touches the database or services.

Rules, in one place:

* ``monthly`` = ``plans.planned_amount(plan, today)`` × instalments a month (``plans.SIP_PER_MONTH``): the step-up
  the plan has reached by today, spread over a month.
* An instalment is a plain BUY (``kind`` NULL) on the plan's instrument that lands inside the window the Add screen
  already uses to call a due date "recorded" (``smart.expected``): up to ``min(gap, 5)`` days before the due date
  and ``gap`` days after, ``gap`` being 3 for a weekly plan and 12 otherwise. ``instalments`` counts them in the
  last ``smart.BACK_DAYS`` (100) days; ``last_instalment`` is the latest of them ever.
* ``next_due`` is the first due date later than the last instalment (and than yesterday) within the next 62 days.
* ``equity_share`` is how much of a rupee into the plan is equity, by the instrument's class and category:

  ====================  ================================  =====
  asset class           category                          share
  ====================  ================================  =====
  mutual_fund           Equity, ELSS, none                1.0
  mutual_fund           Hybrid (or "balanced")            0.55
  mutual_fund           Debt (or "liquid", "gilt")        0.0
  equity                any                               1.0
  nps                   any                               0.5
  epf, fixed_deposit    any                               0.0
  p2p                   any                               0.0
  commodity             any                               0.0, counted as "alternate"
  ====================  ================================  =====

* A detected habit is an active mutual fund, EPF, NPS or equity instrument with no active plan where
  ``smart._monthly_habit`` finds one similar purchase in each of the last three months.
* ``manual_buys`` are the plain BUYs of the last three months that were neither a plan's instalment nor part of a
  detected habit: the lump sums. Cash wallets and P2P lends are left out (an FX transfer and a loan are not
  investments one chooses a fund for).
"""
from __future__ import annotations

import calendar
import re
from collections import defaultdict
from datetime import date, timedelta

from .. import domain as d
from . import plans as P

BACK_DAYS = 100          # the window smart.expected looks back over (kept equal by a test)
AHEAD_DAYS = 62          # how far ahead next_due looks
MANUAL_MONTHS = 3        # how far back manual_buys looks
NOT_EARMARKED = "Not earmarked"
UNCATEGORISED = "Uncategorised"
_FOLIO = re.compile(r"^Folio\s+(\S+)", re.I)
# Segments a plan can carry when it has no instrument, and the class each stands for.
_SEGMENT_CLASS = {d.SEG_EQ_IN: d.EQUITY, d.SEG_EQ_US: d.EQUITY, d.SEG_MF: d.MUTUAL_FUND, d.SEG_COMMODITY: d.COMMODITY,
                  d.SEG_P2P: d.P2P, d.SEG_FD: d.FIXED_DEPOSIT, d.SEG_EPF: d.EPF, d.SEG_NPS: d.NPS}
_HABIT_CLASSES = (d.MUTUAL_FUND, d.EPF, d.NPS, d.EQUITY)
_NOT_MANUAL = (d.CASH, d.P2P)


# ── small helpers ──

def _f(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _r(v: float) -> float:
    return round(v + 0.0, 2)


def _day(v) -> date | None:
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


def _iso(v: date | None) -> str | None:
    return v.isoformat() if v else None


def _in_month(y: int, m: int, dom: int) -> date:
    return date(y, m, min(dom, calendar.monthrange(y, m)[1]))


def _plain_buy(t: dict) -> bool:
    return t.get("type") == d.BUY and not t.get("kind") and not d.carried_money(t)


def _gap(plan: dict) -> tuple[int, int]:
    """(days early, days late) a BUY may land around a due date and still be that instalment (smart.expected)."""
    gap = 3 if (plan.get("frequency") or "").lower() == "weekly" else 12
    return min(gap, 5), gap


def folio_of(inst: dict | None) -> str | None:
    """The folio a CAS import wrote into the instrument's notes, if any."""
    m = _FOLIO.match(str((inst or {}).get("notes") or "").strip())
    return m.group(1) if m else None


def equity_share(asset_class: str | None, category: str | None = None) -> float:
    """How much of a rupee into this instrument is equity (the table in the module docstring)."""
    cat = (category or "").lower()
    if asset_class == d.MUTUAL_FUND:
        if "debt" in cat or "liquid" in cat or "gilt" in cat:
            return 0.0
        if "hybrid" in cat or "balanced" in cat:
            return 0.55
        return 1.0
    return {d.EQUITY: 1.0, d.NPS: 0.5}.get(asset_class or "", 0.0)


def _class_of(plan: dict, inst: dict | None) -> str | None:
    return inst["asset_class"] if inst else _SEGMENT_CLASS.get(plan.get("segment") or "")


def _group_of(plan: dict, inst: dict | None) -> str | None:
    if inst:
        try:
            return d.group_of(inst)
        except KeyError:
            return None
    return d.SEGMENT_GROUP.get(plan.get("segment") or "")


# ── one plan ──

def _instalments(plan: dict, buys: list[dict], today: date) -> tuple[list[int], date | None, date | None]:
    """(ids of the BUYs that are instalments of this plan, the latest one's date, the due date it paid)."""
    if not buys:
        return [], None, None
    early, late = _gap(plan)
    first = min(_day(t["date"]) for t in buys) or today
    dues = P.due_dates(plan, first - timedelta(days=late), today + timedelta(days=early))
    if not dues:
        return [], None, None
    matched: list[int] = []
    last: date | None = None
    last_due: date | None = None
    for t in buys:
        day = _day(t["date"])
        if day is None:
            continue
        hit = next((due for due in dues if -early <= (day - due).days <= late), None)
        if hit is None:
            continue
        matched.append(t["id"])
        if last is None or day > last:
            last, last_due = day, hit
    return matched, last, last_due


def _next_due(plan: dict, after: date, today: date) -> date | None:
    lo = max(after, today - timedelta(days=1)) + timedelta(days=1)
    dues = P.due_dates(plan, lo, today + timedelta(days=AHEAD_DAYS))
    return dues[0] if dues else None


def enrich(plan: dict, inst: dict | None, buys: list[dict], goal_names: dict[int, str], today: date) -> tuple[dict, list[int]]:
    """The plan row with the SIP page's extra keys, and the ids of the BUYs that were its instalments."""
    ac, cat = _class_of(plan, inst), (inst or {}).get("category")
    matched, last, last_due = _instalments(plan, buys, today)
    since = today - timedelta(days=BACK_DAYS)
    recent = {t["id"] for t in buys if (_day(t["date"]) or since) >= since}
    monthly = P.planned_amount(plan, today) * P.SIP_PER_MONTH[P._freq(plan)]
    gid = plan.get("goal_id")
    row = {**plan,
           "monthly": _r(monthly), "category": cat, "folio": folio_of(inst), "group": _group_of(plan, inst),
           "last_instalment": _iso(last), "instalments": sum(1 for i in matched if i in recent),
           "next_due": _iso(_next_due(plan, max(x for x in (last, last_due, today - timedelta(days=1)) if x), today)),
           "equity_share": equity_share(ac, cat), "goal_name": goal_names.get(gid) if gid is not None else None}
    return row, matched


# ── a fund bought every month without a plan ──

def detect(inst: dict, ts: list[dict], today: date) -> dict | None:
    """A row for an instrument bought the same way three months running, else None."""
    from .. import smart
    habit = smart._monthly_habit(ts, today)
    if not habit:
        return None
    amount, dom = habit
    buys = [t for t in ts if _plain_buy(t)]
    last = max((_day(t["date"]) for t in buys if _day(t["date"])), default=None)
    since = today - timedelta(days=BACK_DAYS)
    nxt = None
    if last:
        y, m = (last.year + 1, 1) if last.month == 12 else (last.year, last.month + 1)
        nxt = _in_month(y, m, dom)
    return {"instrument_id": inst["id"], "name": inst["name"], "asset_class": inst["asset_class"],
            "category": inst.get("category"), "folio": folio_of(inst), "group": _group_of({}, inst),
            "amount": _r(amount), "day_of_month": dom, "last_instalment": _iso(last),
            "instalments": sum(1 for t in buys if (_day(t["date"]) or since) >= since), "next_due": _iso(nxt),
            "equity_share": equity_share(inst["asset_class"], inst.get("category"))}


# ── the view ──

def view(plans: list[dict], instruments: list[dict], txns: list[dict], goals: list[dict], today: date) -> dict:
    """{plans, detected, manual_buys, totals, by_goal, by_category}: see the module docstring."""
    inst = {i["id"]: i for i in instruments}
    goal_names = {g["id"]: g["name"] for g in goals}
    by_inst: dict[int, list[dict]] = defaultdict(list)
    for t in sorted(txns, key=lambda t: (str(t.get("date") or ""), t.get("id") or 0)):
        by_inst[t["instrument_id"]].append(t)
    buys = {k: [t for t in v if _plain_buy(t)] for k, v in by_inst.items()}

    rows: list[dict] = []
    counted: set[int] = set()
    planned: set[int] = set()
    for p in plans:
        i = inst.get(p.get("instrument_id"))
        row, matched = enrich(p, i, buys.get(p.get("instrument_id"), []), goal_names, today)
        rows.append(row)
        if P._is_active(p):
            counted.update(matched)
            if i:
                planned.add(i["id"])

    detected: list[dict] = []
    for i in instruments:
        if i["asset_class"] not in _HABIT_CLASSES or i["id"] in planned or (i.get("status") or "active") != "active":
            continue
        row = detect(i, by_inst.get(i["id"], []), today)
        if row:
            detected.append(row)
            counted.update(t["id"] for t in buys.get(i["id"], []))
    detected.sort(key=lambda r: (-r["amount"], r["name"]))

    y, m0 = divmod(today.year * 12 + today.month - 1 - MANUAL_MONTHS, 12)
    since = _in_month(y, m0 + 1, today.day)
    manual = [t for ts in buys.values() for t in ts
              if t["id"] not in counted and (_day(t["date"]) or since) >= since
              and (inst.get(t["instrument_id"]) or {}).get("asset_class") not in _NOT_MANUAL]

    live = [r for r in rows if P._is_active(r)]
    monthly = sum(r["monthly"] for r in live)
    equity = sum(r["monthly"] * r["equity_share"] for r in live)
    alternate = sum(r["monthly"] for r in live if _class_of(r, inst.get(r.get("instrument_id"))) == d.COMMODITY)
    not_earmarked = sum(r["monthly"] for r in live if r.get("goal_id") is None)
    totals = {"monthly": _r(monthly), "yearly": _r(monthly * 12), "active": len(live), "equity": _r(equity),
              "debt": _r(monthly - equity - alternate), "alternate": _r(alternate), "not_earmarked": _r(not_earmarked)}

    by_goal: dict[int, float] = defaultdict(float)
    for r in live:
        if r.get("goal_id") is not None:
            by_goal[r["goal_id"]] += r["monthly"]
    goal_rows = [{"goal_id": gid, "name": goal_names.get(gid) or f"Goal {gid}", "monthly": _r(v)} for gid, v in by_goal.items()]
    goal_rows.sort(key=lambda r: (-r["monthly"], r["name"]))
    if not_earmarked > 0:
        goal_rows.append({"goal_id": None, "name": NOT_EARMARKED, "monthly": _r(not_earmarked)})

    by_cat: dict[str, float] = defaultdict(float)
    for r in live:
        by_cat[r.get("category") or UNCATEGORISED] += r["monthly"]
    cat_rows = [{"category": c, "monthly": _r(v)} for c, v in by_cat.items()]
    cat_rows.sort(key=lambda r: (-r["monthly"], r["category"]))

    def pct(items: list[dict]) -> list[dict]:
        return [{**r, "pct": _r(100 * r["monthly"] / monthly) if monthly else 0.0} for r in items]

    return {"plans": rows, "detected": detected,
            "manual_buys": {"count": len(manual), "amount": _r(sum(_f(t["amount"]) for t in manual)), "months": MANUAL_MONTHS},
            "totals": totals, "by_goal": pct(goal_rows), "by_category": pct(cat_rows)}
