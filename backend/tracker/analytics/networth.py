"""Net worth over time (Phase 3; design/upgrade/analysis/phase3/contract.md, sections C and F).

history(series, assets, asset_values, today) -> NetHistory = {
    points: [{date (ISO), investments, owned, owed, total}], since (first date), note}

* Dates: every month end from the earlier of the first performance point and the first recorded asset value up to
  today, plus today itself when it is not a month end (overview.month_ends). No series and no values → no points.
* investments = the performance series value at or before that date (0 before the first point).
* owned = Σ over non-loan assets of the latest recorded value at or before the date; an asset counts only from its
  first recorded value, nothing is back-filled.
* owed = Σ over loans of tracker.assets.value_on, run from the latest recorded figure at or before the date (so an
  EMI loan pays itself down month by month from that figure); again nothing before the first record.
* total = investments + owned − owed. Money is rounded to 2 dp.

`series` = performance series points [{date, value, net_invested, ...}]; `assets` = the raw asset rows for the scope
(ledger tables()["assets"] filtered by owner; each with id, kind, value, as_of, rate, emi); `asset_values` =
[{asset_id, date, value}] for those assets. An asset's own (as_of, value) counts as a record too, so an asset saved
before asset_values existed still shows from its as_of.
"""
from __future__ import annotations

from bisect import bisect_right
from datetime import date

from .overview import month_ends
from .portfolio import to_date

NOTE = "Assets and loans count from the day they were first recorded; nothing is back-filled."
LOAN = "loan"


def _f(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _day(v) -> date | None:
    if isinstance(v, date):
        return v
    try:
        return to_date(str(v)[:10])
    except (TypeError, ValueError):
        return None


def _records(assets: list[dict], asset_values: list[dict]) -> dict[int, list[tuple[date, float]]]:
    """Each asset's recorded figures, sorted by date, one a day (the later write wins)."""
    by: dict[int, dict[date, float]] = {}
    for a in assets:
        dt = _day(a.get("as_of"))
        if dt is not None and a.get("value") is not None:
            by.setdefault(a["id"], {})[dt] = _f(a["value"])
    for v in asset_values:
        dt = _day(v.get("date"))
        if dt is not None:
            by.setdefault(v["asset_id"], {})[dt] = _f(v.get("value"))
    return {aid: sorted(rows.items()) for aid, rows in by.items()}


def _latest(records: list[tuple[date, float]], day: date) -> tuple[date, float] | None:
    i = bisect_right([dt for dt, _ in records], day)
    return records[i - 1] if i else None


def history(series: list[dict], assets: list[dict], asset_values: list[dict], today: date) -> dict:
    """NetHistory (module docstring)."""
    from ..assets import value_on   # late import: tracker.assets imports the ledger, which this module must not pull in at load

    pts = sorted(((_day(p.get("date")), _f(p.get("value"))) for p in series or [] if _day(p.get("date"))), key=lambda x: x[0])
    rows = {a["id"]: a for a in assets or []}
    records = {aid: r for aid, r in _records(list(rows.values()), asset_values or []).items() if aid in rows}
    firsts = [pts[0][0]] if pts else []
    firsts += [r[0][0] for r in records.values() if r]
    if not firsts:
        return {"points": [], "since": None, "note": NOTE}
    first = min(min(firsts), today)
    series_dates = [dt for dt, _ in pts]

    points = []
    for day in month_ends(first, today):
        i = bisect_right(series_dates, day)
        investments = pts[i - 1][1] if i else 0.0
        owned = owed = 0.0
        for aid, recs in records.items():
            hit = _latest(recs, day)
            if hit is None:
                continue
            a = rows[aid]
            if a.get("kind") == LOAN:
                owed += value_on({**a, "value": hit[1], "as_of": hit[0].isoformat()}, day)
            else:
                owned += hit[1]
        points.append({"date": day.isoformat(), "investments": round(investments, 2), "owned": round(owned, 2),
                       "owed": round(owed, 2), "total": round(investments + owned - owed, 2)})
    return {"points": points, "since": points[0]["date"] if points else None, "note": NOTE}
