"""Schedule FA: figures worked out by hand for one calendar year."""
from datetime import date
from io import BytesIO

import pytest
from conftest import ADMIN, OTHER, USER, auth
from openpyxl import load_workbook

from tracker import foreign
from tracker import prices as px
from tracker.analytics.history import Series

H = auth(USER, "user")
SBI = [("2024-06-03", 83.0), ("2025-01-02", 85.0), ("2025-02-10", 87.0), ("2025-06-16", 86.0), ("2025-08-01", 87.5), ("2025-12-31", 90.0)]
# restated for the 2-for-1 of 16 June 2025
CLOSES = [("2024-06-03", 50.0), ("2025-01-02", 60.0), ("2025-02-10", 70.0), ("2025-06-13", 64.0), ("2025-06-16", 65.0), ("2025-08-01", 80.0), ("2025-12-31", 75.0)]


def t(n, typ, day, qty=None, fc=None, inr=0.0, **more):
    return dict(id=n, instrument_id=1, type=typ, date=day, quantity=qty, amount_fc=fc, amount=inr, **more)


TXNS = [t(1, "BUY", "2024-06-03", 10, 1000.0, 83500), t(2, "BUY", "2025-02-10", 5, 700.0, 61000), t(3, "SPLIT", "2025-06-16", 2),
        t(4, "SELL", "2025-08-01", 24, 1920.0, 168000), t(5, "DIVIDEND", "2025-02-14", None, 7.5, 652.5, fees=217.5)]


def rows(txns=TXNS, year="2025"):
    return foreign.share_rows({"id": 1}, txns, CLOSES, Series(SBI), 85.0, f"{year}-01-01", f"{year}-12-31")


def test_each_purchase_is_a_row_with_its_own_figures():
    a, b = rows()
    assert (a["bought"], b["bought"]) == ("2024-06-03", "2025-02-10")
    assert a["initial"] == 1000 * 83 and b["initial"] == 700 * 87                # SBI's rate on the day of each purchase
    assert a["peak"] == pytest.approx(20 * 80 * 87.5)                            # the last day it was held: 10 shares became 20
    assert b["peak"] == pytest.approx(10 * 80 * 87.5)
    assert a["closing"] == 0 and b["closing"] == pytest.approx(6 * 75 * 90)      # 24 sold: all of the first, 4 of the second
    assert a["proceeds"] == pytest.approx(20 * 80 * 87.5) and b["proceeds"] == pytest.approx(4 * 80 * 87.5)
    assert a["income"] + b["income"] == pytest.approx(10 * 87)                   # $7.50 arrived, $2.50 was kept in the US
    assert a["income"] == pytest.approx(10 * 87 * 10 / 15)


def test_other_years():
    assert rows(year="2023") == []
    [a] = rows(year="2024")
    assert (a["initial"], a["proceeds"], a["income"]) == (83000, 0, 0)
    assert a["closing"] == pytest.approx(10 * 100 * 83) == a["peak"]             # ten shares at $100 then, restated since to $50
    [b] = rows(year="2026")
    assert b["bought"] == "2025-02-10" and b["initial"] == pytest.approx(700 * 87 * 0.6) and b["proceeds"] == 0


def test_bought_and_sold_the_same_day_and_a_purchase_without_dollars():
    [a] = foreign.share_rows({"id": 1}, [t(1, "BUY", "2025-02-10", 5, 700.0, 61000), t(2, "SELL", "2025-02-10", 5, 710.0, 61800)], CLOSES, Series(SBI), 85.0, "2025-01-01", "2025-12-31")
    assert (a["initial"], a["peak"], a["closing"], a["proceeds"]) == (700 * 87, 710 * 87, 0, 710 * 87)
    [a] = foreign.share_rows({"id": 1}, [t(1, "BUY", "2025-02-10", 5, None, 61000)], CLOSES, Series(SBI), 85.0, "2025-01-01", "2025-12-31")
    assert a["initial"] == 61000


def test_no_prices_leaves_blanks_not_zeros():
    [a] = foreign.share_rows({"id": 1}, TXNS[:1], [], Series(SBI), 85.0, "2025-01-01", "2025-12-31")
    assert a["peak"] is None and a["closing"] is None and a["initial"] == 83000


def test_the_broker_account_is_its_cash():
    insts = [dict(id=9, owner="o", asset_class="cash", currency="USD"), dict(id=1, owner="o", asset_class="equity", currency="USD")]
    money = [dict(id=8, instrument_id=9, type="FX_IN", date="2024-06-01", amount=166000, amount_fc=2000)]
    r = foreign.account_row("o", insts, money + TXNS, Series(SBI), 83.0, "2025-01-01", "2025-12-31")
    end = 2000 - 1000 - 700 + 7.5 + 1920
    assert r["bought"] == "2024-06-01" and r["closing"] == pytest.approx(end * 90) == r["peak"]
    assert r["income"] == pytest.approx(10 * 87)
    before = foreign.account_row("o", insts, money + TXNS[:2], Series(SBI), 83.0, "2025-01-01", "2025-12-31")
    assert before["peak"] == pytest.approx(1000 * 85) and before["closing"] == pytest.approx(300 * 90)      # highest before the second purchase
    assert foreign.account_row("x", insts, money, Series(SBI), 83.0, "2025-01-01", "2025-12-31") is None


def test_sbi_cards_without_a_rate_or_misread_are_left_out(monkeypatch):
    class Csv:
        text = ("DATE,PDF FILE,TT BUY,TT SELL\n2020-01-04 09:00,x,0.00,0.00\n2020-01-06 09:00,x,71.65,72.5\n2020-01-07 09:00,x,7.17,72\n"
                "2020-01-08 09:00,x,71.70,72.5\n2020-01-08 15:00,x,71.72,72.5\nbad,x,y,z\n")
        raise_for_status = staticmethod(lambda: None)
    monkeypatch.setattr(px._session, "get", lambda url, **_: Csv)
    assert px._sbi_history(date(2020, 1, 1)) == [("2020-01-06", 71.65), ("2020-01-08", 71.72)]


@pytest.fixture
def book(client, monkeypatch):
    hist = {"AAPL": CLOSES, px.SBI_USD: SBI, px.USDINR: SBI}
    monkeypatch.setattr(px, "ensure_history", lambda db, syms, start, max_age_hours=12: {s: hist.get(s, []) for s in syms})
    ids = {}
    for x in TXNS:
        body = {k: v for k, v in x.items() if k not in ("id", "instrument_id")}
        where = {"instrument_id": ids["a"]} if ids else {"instrument": {"asset_class": "equity", "name": "Apple", "symbol": "AAPL", "market": "USA"}}
        r = client.post("/api/transactions", headers=H, json={**body, **where})
        assert r.status_code == 201, r.json
        ids["a"] = r.json["instrument_id"]
    return hist


def test_the_report_and_its_excel_file(client, book):
    r = client.get("/api/reports/foreign_assets?fy=FY2025-26", headers=H).json
    assert [(x["table"], x["code"], x["bought"]) for x in r["rows"]] == [("A3", "2", "2024-06-03"), ("A3", "2", "2025-02-10")]
    assert "Calendar year 2025, the one asked for in the return of FY2025-26." in r["note"] and "SBI" in r["note"]
    x = client.get("/api/reports/foreign_assets/export.xlsx?fy=FY2025-26", headers=H)
    ws = load_workbook(BytesIO(x.data)).active
    head = next(row for row in ws.iter_rows(values_only=True) if row[0] == "Table")
    assert head[-5:] == ("Initial value of the investment", "Peak value or balance during the period", "Closing value or balance",
                         "Gross amount paid or credited (dividends)", "Gross proceeds from sale")
    book[px.SBI_USD] = []
    assert "could not be fetched" in client.get("/api/reports/foreign_assets?fy=FY2025-26", headers=H).json["note"]


def test_it_is_offered_only_to_those_with_us_shares_and_stays_theirs(client, book):
    keys = lambda h: {r["key"] for r in client.get("/api/reports", headers=h).json["reports"]}  # noqa: E731
    assert "foreign_assets" in keys(H) and "foreign_assets" not in keys(auth(OTHER, "user"))
    assert client.get("/api/reports/foreign_assets?fy=FY2025-26", headers=auth(OTHER, "user")).json["rows"] == []
    assert len(client.get("/api/reports/foreign_assets?fy=FY2025-26", headers=auth(ADMIN, "admin")).json["rows"]) == 2
