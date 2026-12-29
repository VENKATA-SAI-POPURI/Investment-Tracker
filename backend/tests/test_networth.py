"""Net worth over time (analytics/networth.py, Phase 3 contract F)."""
from datetime import date

import pytest

from tracker.analytics import networth as nw

TODAY = date(2026, 11, 10)


def asset(aid, kind, value, as_of, rate=None, emi=None):
    return {"id": aid, "owner": "o", "kind": kind, "name": f"A{aid}", "value": value, "as_of": as_of, "rate": rate, "emi": emi}


def by_date(h):
    return {p["date"]: p for p in h["points"]}


def test_nothing_recorded_means_no_points():
    assert nw.history([], [], [], TODAY) == {"points": [], "since": None, "note": nw.NOTE}
    assert nw.NOTE == "Assets and loans count from the day they were first recorded; nothing is back-filled."


def test_points_are_month_ends_from_the_first_record_plus_today():
    series = [{"date": "2026-08-14", "value": 1000.0}, {"date": "2026-10-02", "value": 1500.0}]
    h = nw.history(series, [], [], TODAY)
    assert [p["date"] for p in h["points"]] == ["2026-08-31", "2026-09-30", "2026-10-31", "2026-11-10"]
    assert h["since"] == "2026-08-31"
    assert [p["investments"] for p in h["points"]] == [1000.0, 1000.0, 1500.0, 1500.0]
    assert all(p["owned"] == 0.0 and p["owed"] == 0.0 and p["total"] == p["investments"] for p in h["points"])
    # today on a month end is not doubled
    h = nw.history(series, [], [], date(2026, 10, 31))
    assert [p["date"] for p in h["points"]] == ["2026-08-31", "2026-09-30", "2026-10-31"]


def test_an_asset_valued_twice_forward_fills_and_shows_nothing_before():
    series = [{"date": "2026-05-20", "value": 100.0}]
    a = asset(7, "property", 5200.0, "2026-09-05")
    values = [{"asset_id": 7, "date": "2026-07-10", "value": 5000.0}, {"asset_id": 7, "date": "2026-09-05", "value": 5200.0}]
    h = nw.history(series, [a], values, TODAY)
    pts = by_date(h)
    assert list(pts) == ["2026-05-31", "2026-06-30", "2026-07-31", "2026-08-31", "2026-09-30", "2026-10-31", "2026-11-10"]
    assert [pts[k]["owned"] for k in pts] == [0.0, 0.0, 5000.0, 5000.0, 5200.0, 5200.0, 5200.0]
    assert pts["2026-06-30"]["total"] == 100.0 and pts["2026-07-31"]["total"] == 5100.0 and pts["2026-11-10"]["total"] == 5300.0


def test_the_first_asset_value_can_come_before_the_first_performance_point():
    series = [{"date": "2026-09-15", "value": 800.0}]
    a = asset(1, "bank", 300.0, "2026-06-03")
    h = nw.history(series, [a], [{"asset_id": 1, "date": "2026-06-03", "value": 300.0}], TODAY)
    pts = by_date(h)
    assert h["since"] == "2026-06-30"
    assert pts["2026-06-30"] == {"date": "2026-06-30", "investments": 0.0, "owned": 300.0, "owed": 0.0, "total": 300.0}
    assert pts["2026-09-30"]["investments"] == 800.0 and pts["2026-09-30"]["total"] == 1100.0


def test_a_loan_reduces_the_total_and_counts_only_from_its_record():
    series = [{"date": "2026-06-01", "value": 10000.0}]
    loan = asset(3, "loan", 4000.0, "2026-08-20")
    h = nw.history(series, [loan], [{"asset_id": 3, "date": "2026-08-20", "value": 4000.0}], TODAY)
    pts = by_date(h)
    assert pts["2026-07-31"]["owed"] == 0.0 and pts["2026-07-31"]["total"] == 10000.0
    assert pts["2026-08-31"]["owed"] == 4000.0 and pts["2026-08-31"]["total"] == 6000.0
    assert pts["2026-11-10"]["total"] == 6000.0


def test_an_emi_loan_runs_down_month_by_month_from_its_latest_figure():
    series = [{"date": "2026-01-01", "value": 0.0}]
    loan = asset(3, "loan", 100000.0, "2026-03-01", rate=12.0, emi=10000.0)
    h = nw.history(series, [loan], [{"asset_id": 3, "date": "2026-03-01", "value": 100000.0}], date(2026, 6, 15))
    pts = by_date(h)
    assert pts["2026-02-28"]["owed"] == 0.0
    assert pts["2026-03-31"]["owed"] == 100000.0                       # no EMI has fallen due yet
    assert pts["2026-04-30"]["owed"] == pytest.approx(100000 * 1.01 - 10000, abs=0.01)
    assert pts["2026-05-31"]["owed"] == pytest.approx((100000 * 1.01 - 10000) * 1.01 - 10000, abs=0.01)
    assert pts["2026-06-15"]["total"] == pytest.approx(-pts["2026-06-15"]["owed"], abs=0.01)


def test_an_asset_without_saved_values_still_counts_from_its_as_of():
    series = [{"date": "2026-04-01", "value": 50.0}]
    a = asset(9, "insurance", 700.0, "2026-05-12")
    pts = by_date(nw.history(series, [a], [], TODAY))
    assert pts["2026-04-30"]["owned"] == 0.0 and pts["2026-05-31"]["owned"] == 700.0


def test_values_of_assets_outside_the_scope_are_ignored_and_money_is_2dp():
    series = [{"date": "2026-10-01", "value": 1234.567}]
    a = asset(1, "bank", 10.004, "2026-10-01")
    values = [{"asset_id": 1, "date": "2026-10-01", "value": 10.004}, {"asset_id": 99, "date": "2026-10-01", "value": 9999.0}]
    pts = by_date(nw.history(series, [a], values, TODAY))
    assert pts["2026-10-31"] == {"date": "2026-10-31", "investments": 1234.57, "owned": 10.0, "owed": 0.0, "total": 1244.57}
