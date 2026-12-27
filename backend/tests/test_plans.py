"""SIP schedule and adherence engine (SPEC §7.6, AMENDMENTS A11 and E18)."""
from datetime import date

from tracker import domain as d
from tracker.analytics import plans as P

TODAY = date(2026, 11, 14)

INSTRUMENTS = [
    {"id": 7, "name": "Index Fund", "asset_class": d.MUTUAL_FUND},
    {"id": 8, "name": "Flexi Cap", "asset_class": d.MUTUAL_FUND},
    {"id": 9, "name": "EPF", "asset_class": d.EPF},
    {"id": 10, "name": "Infosys", "asset_class": d.EQUITY, "market": "NSE"},
]


def plan(pid=1, **kw):
    base = {"id": pid, "name": f"Plan {pid}", "instrument_id": 7, "segment": d.SEG_MF, "amount": 5000,
            "frequency": "monthly", "day_of_month": 5, "step_up_pct": None, "start_date": "2026-01-01",
            "end_date": None, "active": 1, "created_at": "2026-01-01T09:00:00"}
    base.update(kw)
    return base


def buy(tid, iid, day, amount, **kw):
    return {"id": tid, "instrument_id": iid, "type": d.BUY, "date": day, "amount": amount, **kw}


def row(result, pid):
    return next(p for p in result["plans"] if p["id"] == pid)


def inst(result, pid, due):
    return next(m for m in row(result, pid)["months"] if m["due"] == due)


# ── due dates ──

def test_weekly_due_dates_respect_start_and_end():
    p = plan(frequency="weekly", start_date="2026-01-05", end_date="2026-02-02")
    got = P.due_dates(p, date(2026, 1, 1), date(2026, 3, 31))
    assert [x.isoformat() for x in got] == ["2026-01-05", "2026-01-12", "2026-01-19", "2026-01-26", "2026-02-02"]
    # a window that starts mid-cadence keeps the cadence anchored on start_date
    assert P.due_dates(p, date(2026, 1, 13), date(2026, 1, 31)) == [date(2026, 1, 19), date(2026, 1, 26)]


def test_weekly_without_start_date_anchors_on_created_at():
    p = plan(frequency="weekly", start_date=None, created_at="2026-03-04T18:22:01")
    assert P.due_dates(p, date(2026, 3, 1), date(2026, 3, 20)) == [date(2026, 3, 4), date(2026, 3, 11), date(2026, 3, 18)]


def test_quarterly_due_dates_count_from_start_month():
    p = plan(frequency="quarterly", start_date="2026-02-15", day_of_month=10)
    got = P.due_dates(p, date(2026, 1, 1), date(2026, 12, 31))
    # 10 Feb falls before start_date, so the first instalment is May
    assert got == [date(2026, 5, 10), date(2026, 8, 10), date(2026, 11, 10)]
    p2 = plan(frequency="quarterly", start_date=None, created_at="2026-03-01", day_of_month=1)
    assert P.due_dates(p2, date(2026, 1, 1), date(2026, 12, 31)) == [
        date(2026, 3, 1), date(2026, 6, 1), date(2026, 9, 1), date(2026, 12, 1)]


def test_yearly_due_dates_in_start_month_with_end_bound():
    p = plan(frequency="yearly", start_date="2024-03-01", day_of_month=31, end_date="2026-12-31")
    got = P.due_dates(p, date(2023, 1, 1), date(2028, 12, 31))
    assert got == [date(2024, 3, 31), date(2025, 3, 31), date(2026, 3, 31)]


def test_monthly_31st_clamps_to_month_end():
    p = plan(day_of_month=31, start_date="2026-01-01")
    got = P.due_dates(p, date(2026, 1, 1), date(2026, 4, 30))
    assert got == [date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)]
    leap = plan(day_of_month=31, start_date="2028-01-01")
    assert P.due_dates(leap, date(2028, 2, 1), date(2028, 2, 29)) == [date(2028, 2, 29)]


# ── matching and statuses ──


# ── next due ──


def test_sip_per_month_matches_forecast():
    from tracker.analytics import forecast
    assert P.SIP_PER_MONTH == forecast.SIP_PER_MONTH


def test_plans_imports_no_forecast():
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(P))
    names = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    names |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any("forecast" in n for n in names)
