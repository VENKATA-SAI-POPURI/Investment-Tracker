"""Phase 4: analytics.after_tax.view (contract D AfterTax) at engine level, offline on hand-built books."""
from datetime import date

import pytest

from tracker import domain as d
from tracker.analytics import after_tax
from tracker.analytics.portfolio import compute_portfolio
from tracker.analytics.tax import compute_tax, what_if_sale
from tracker.analytics.xirr import xirr

TODAY = date(2025, 12, 1)          # FY2025-26: STCG 20%, LTCG 12.5% over ₹1.25 L, cess 4%
SLAB = 0.30
CESS = 1.04


def T(id_, iid, date_, type_, qty=None, amount=0.0, **kw):
    base = {"id": id_, "instrument_id": iid, "date": date_, "type": type_, "quantity": qty, "amount": amount,
            "amount_fc": None, "principal": None, "fees": None, "tds": None, "owner": "a"}
    base.update(kw)
    return base


def I(id_, ac, name, **kw):
    base = {"id": id_, "owner": "a", "asset_class": ac, "name": name, "currency": "INR", "status": "active"}
    base.update(kw)
    base["tax_class"] = d.default_tax_class(ac, base.get("market"), base.get("category"), name)
    return base


def book(inst, txns, today=TODAY):
    return compute_portfolio(inst, txns, None, today=today)


def sales(port, txns, inst, slab=SLAB):
    out = {}
    for p in port["positions"]:
        if p["asset_class"] in d.TRADABLE and p["is_open"] and p["has_price"]:
            qty = p["elss"]["unlocked_qty"] if p.get("elss") else p["quantity"]
            try:
                out[p["id"]] = what_if_sale(port, txns, inst, p["id"], qty, slab_rate=slab, today=TODAY)
            except ValueError:
                out[p["id"]] = None
    return out


def view(inst, txns, slab=SLAB, surcharge=0.0, sales_by_id=None):
    port = book(inst, txns)
    s = sales(port, txns, inst, slab) if sales_by_id is None else sales_by_id
    return after_tax.view(port, txns, inst, slab, surcharge, TODAY, s)


def pct(flows):
    return round(xirr(flows) * 100, 2)


def row(v, iid):
    return next(r for r in v["rows"] if r["instrument_id"] == iid)


# ── equity: long-term inside and above the exemption, short-term ──

def test_long_term_gains_inside_the_exemption_pay_nothing():
    inst = [I(1, d.EQUITY, "Infy", last_price=1500.0)]
    txns = [T(1, 1, "2024-01-10", d.BUY, 100, 100000), T(2, 1, "2025-06-01", d.SELL, 50, 75000)]
    v = view(inst, txns)
    r = row(v, 1)
    assert r["xirr"] == pct([(date(2024, 1, 10), -100000), (date(2025, 6, 1), 75000), (TODAY, 75000)])
    assert r["after_tax"] == r["xirr"] and r["drag_pts"] == 0 and r["tax_if_sold"] == 0
    assert r["note"] == after_tax.NOTE_SALE and r["group"] == "equity_india" and r["value"] == 75000
    assert v["portfolio_xirr"] == r["xirr"] and v["after_tax_xirr"] == r["xirr"] and v["drag_pts"] == 0
    assert v["tax_if_sold_today"] == 0 and v["slab_rate"] == 0.3 and v["cess"] == 0.04 and v["note"] == after_tax.NOTE


def test_long_term_gain_above_the_exemption_pays_12_5_on_the_excess_with_cess():
    inst = [I(1, d.EQUITY, "Infy", last_price=3000.0)]
    txns = [T(1, 1, "2024-01-10", d.BUY, 200, 200000), T(2, 1, "2025-06-01", d.SELL, 100, 300000)]
    v = view(inst, txns)
    r = row(v, 1)
    sold_tax = (200000 - 125000) * 0.125 * CESS           # 9,750 on the sell date
    today_tax = 200000 * 0.125 * CESS                     # 26,000: the exemption is used up this FY
    assert r["tax_if_sold"] == pytest.approx(today_tax)
    assert r["xirr"] == pct([(date(2024, 1, 10), -200000), (date(2025, 6, 1), 300000), (TODAY, 300000)])
    assert r["after_tax"] == pct([(date(2024, 1, 10), -200000), (date(2025, 6, 1), 300000 - sold_tax), (TODAY, 300000 - today_tax)])
    assert r["drag_pts"] == pytest.approx(round(r["xirr"] - r["after_tax"], 2)) and r["drag_pts"] > 0
    assert v["tax_if_sold_today"] == pytest.approx(today_tax)


def test_short_term_sale_pays_20_percent():
    inst = [I(1, d.EQUITY, "Infy", last_price=1500.0)]
    txns = [T(1, 1, "2025-05-01", d.BUY, 100, 100000), T(2, 1, "2025-08-01", d.SELL, 50, 75000)]
    v = view(inst, txns)
    r = row(v, 1)
    st = 25000 * 0.20 * CESS                              # 5,200 booked, 5,200 if sold today
    assert r["tax_if_sold"] == pytest.approx(st)
    assert r["after_tax"] == pct([(date(2025, 5, 1), -100000), (date(2025, 8, 1), 75000 - st), (TODAY, 75000 - st)])
    assert r["after_tax"] < r["xirr"]


def test_a_holdings_loss_offsets_only_its_own_gains_and_its_tax_if_sold_never_goes_below_zero():
    inst = [I(1, d.EQUITY, "Winner", last_price=1500.0), I(2, d.EQUITY, "Loser", last_price=500.0)]
    txns = [T(1, 1, "2025-05-01", d.BUY, 100, 100000), T(2, 2, "2025-05-01", d.BUY, 100, 100000)]
    v = view(inst, txns)
    assert row(v, 1)["tax_if_sold"] == pytest.approx(50000 * 0.20 * CESS)
    assert row(v, 2)["tax_if_sold"] == 0
    assert row(v, 2)["after_tax"] == row(v, 2)["xirr"]
    assert v["tax_if_sold_today"] == pytest.approx(10400)


# ── the exemption shared across holdings ──

def test_two_holdings_share_the_remaining_exemption_pro_rata():
    inst = [I(1, d.EQUITY, "Big", last_price=3000.0), I(2, d.EQUITY, "Small", last_price=1500.0)]
    txns = [T(1, 1, "2024-01-10", d.BUY, 100, 100000), T(2, 2, "2024-01-10", d.BUY, 100, 100000)]
    port = book(inst, txns)
    s = sales(port, txns, inst)
    assert s[1]["tax_now"] == pytest.approx(75000 * 0.125 * CESS) and s[2]["tax_now"] == 0   # each claims the whole ₹1.25 L
    v = after_tax.view(port, txns, inst, SLAB, 0.0, TODAY, s)
    one_shot = (200000 + 50000 - 125000) * 0.125 * CESS                                      # 16,250 together
    assert row(v, 1)["tax_if_sold"] + row(v, 2)["tax_if_sold"] == pytest.approx(one_shot)
    assert v["tax_if_sold_today"] == pytest.approx(one_shot)
    # shares by long-term gain: 1 L to Big, 25 k to Small
    assert row(v, 1)["tax_if_sold"] == pytest.approx((200000 - 100000) * 0.125 * CESS)
    assert row(v, 2)["tax_if_sold"] == pytest.approx((50000 - 25000) * 0.125 * CESS)
    # the same as one compute_tax run with both sales booked
    hypo = [{"instrument_id": i, "buy_date": "2024-01-10", "sell_date": TODAY.isoformat(), "qty": 100, "cost": 100000,
             "proceeds": p, "cost_fc": 0.0, "proceeds_fc": 0.0, "intraday": False, "sell_txn_id": 0, "kind": "",
             "gain": p - 100000, "holding_days": 691} for i, p in ((1, 300000), (2, 150000))]
    t = compute_tax({**port, "realized_lots": hypo}, txns, inst, "FY2025-26", SLAB, today=TODAY, with_opportunities=False)
    assert t["estimate"]["total"] == pytest.approx(one_shot)


def test_a_booked_long_term_gain_this_year_leaves_less_exemption_for_a_sale_today():
    inst = [I(1, d.EQUITY, "Infy", last_price=2000.0)]
    txns = [T(1, 1, "2024-01-10", d.BUY, 200, 200000), T(2, 1, "2025-06-01", d.SELL, 100, 200000)]   # 1 L booked, exempt
    v = view(inst, txns)
    r = row(v, 1)
    assert r["tax_if_sold"] == pytest.approx((100000 - 25000) * 0.125 * CESS)
    assert r["after_tax"] == pct([(date(2024, 1, 10), -200000), (date(2025, 6, 1), 200000), (TODAY, 200000 - r["tax_if_sold"])])


def test_realised_gains_in_one_fy_share_that_years_exemption_across_holdings():
    inst = [I(1, d.EQUITY, "A", last_price=1000.0), I(2, d.EQUITY, "B", last_price=1000.0)]
    txns = [T(1, 1, "2023-01-10", d.BUY, 200, 200000), T(2, 1, "2024-09-01", d.SELL, 100, 200000),    # FY24-25: 1 L LT
            T(3, 2, "2023-01-10", d.BUY, 200, 200000), T(4, 2, "2024-09-01", d.SELL, 100, 200000)]    # FY24-25: 1 L LT
    v = view(inst, txns)
    # 2 L of long-term gains against a 1.25 L exemption: 75 k taxed at 12.5%, 37.5 k to each holding
    tax_each = 37500 * 0.125 * CESS
    expect = pct([(date(2023, 1, 10), -200000), (date(2024, 9, 1), 200000 - tax_each), (TODAY, 100000)])
    assert row(v, 1)["after_tax"] == expect and row(v, 2)["after_tax"] == expect
    # the same sales before 23 July 2024 are at the older 10% rate (rule_for at the sale date)
    older = [dict(t, date="2024-06-01") if t["type"] == d.SELL else t for t in txns]
    v2 = view(inst, older)
    expect2 = pct([(date(2023, 1, 10), -200000), (date(2024, 6, 1), 200000 - 37500 * 0.10 * CESS), (TODAY, 100000)])
    assert row(v2, 1)["after_tax"] == expect2


# ── fixed deposits, P2P, EPF, NPS ──

def test_fd_after_tax_falls_by_slab_times_interest():
    inst = [I(1, d.FIXED_DEPOSIT, "HDFC FD", rate=7.0, maturity_date="2027-12-01")]
    txns = [T(1, 1, "2024-12-01", d.BUY, None, 100000), T(2, 1, "2025-06-01", d.INTEREST, None, 3500)]
    port = book(inst, txns)
    p = port["positions"][0]
    v = after_tax.view(port, txns, inst, SLAB, 0.0, TODAY, {})
    r = row(v, 1)
    accrued = p["accrued_interest"]
    assert r["xirr"] == pct([(date(2024, 12, 1), -100000), (date(2025, 6, 1), 3500), (TODAY, p["value"])])
    assert r["after_tax"] == pct([(date(2024, 12, 1), -100000), (date(2025, 6, 1), 3500 * (1 - SLAB * CESS)),
                                  (TODAY, p["value"] - accrued * SLAB * CESS)])
    assert r["after_tax"] < r["xirr"] and r["tax_if_sold"] is None and r["note"] == after_tax.NOTE_INTEREST


def test_fd_tds_is_credited_back():
    inst = [I(1, d.FIXED_DEPOSIT, "FD", rate=7.0, maturity_date="2027-12-01")]
    net, tds = [T(1, 1, "2024-12-01", d.BUY, None, 100000), T(2, 1, "2025-06-01", d.INTEREST, None, 3500)], 350
    with_tds = [net[0], {**net[1], "amount": 3500 - tds, "tds": tds}]
    port, port2 = book(inst, net), book(inst, with_tds)
    a = row(after_tax.view(port, net, inst, SLAB, 0.0, TODAY, {}), 1)
    b = row(after_tax.view(port2, with_tds, inst, SLAB, 0.0, TODAY, {}), 1)
    assert b["xirr"] < a["xirr"]                     # less reached the bank
    assert b["after_tax"] == a["after_tax"]           # the same once the TDS comes back against the tax on the gross


def test_p2p_interest_is_taxed_at_slab_and_principal_is_not():
    inst = [I(1, d.P2P, "Loan", rate=12.0, tenure_months=12, maturity_date="2026-06-01")]
    txns = [T(1, 1, "2025-06-01", d.BUY, None, 12000), T(2, 1, "2025-07-01", d.REPAYMENT, None, 1100, principal=1000),
            T(3, 1, "2025-08-01", d.REPAYMENT, None, 1100, principal=1000)]
    port = book(inst, txns)
    r = row(after_tax.view(port, txns, inst, SLAB, 0.0, TODAY, {}), 1)
    net = 1100 - 100 * SLAB * CESS
    assert r["after_tax"] == pct([(date(2025, 6, 1), -12000), (date(2025, 7, 1), net), (date(2025, 8, 1), net), (TODAY, 10000)])
    assert r["note"] == after_tax.NOTE_INTEREST and r["group"] == "p2p"


def test_epf_and_nps_are_eee_with_zero_drag():
    inst = [I(1, d.EPF, "EPF"), I(2, d.NPS, "NPS Tier 1", last_price=40.0)]
    txns = [T(1, 1, "2024-04-05", d.BUY, None, 50000), T(2, 1, "2025-03-31", d.CREDIT, None, 4000),
            T(3, 2, "2024-04-05", d.BUY, 1000, 30000)]
    v = view(inst, txns)
    for iid in (1, 2):
        r = row(v, iid)
        assert r["after_tax"] == r["xirr"] and r["drag_pts"] == 0 and r["tax_if_sold"] is None
        assert r["note"] == after_tax.NOTE_EEE and r["xirr"] > 0
    assert v["drag_pts"] == 0 and v["after_tax_xirr"] == v["portfolio_xirr"] and v["tax_if_sold_today"] == 0


# ── dividends, surcharge, fallbacks, the whole book ──

def test_dividends_are_taxed_at_slab_when_received_and_tds_comes_back():
    inst = [I(1, d.EQUITY, "ITC", last_price=1000.0)]
    txns = [T(1, 1, "2024-01-10", d.BUY, 100, 100000), T(2, 1, "2025-06-01", d.DIVIDEND, None, 900, tds=100)]
    r = row(view(inst, txns), 1)
    assert r["after_tax"] == pct([(date(2024, 1, 10), -100000), (date(2025, 6, 1), 1000 - 1000 * SLAB * CESS), (TODAY, 100000)])


def test_surcharge_rides_on_every_tax():
    inst = [I(1, d.EQUITY, "Infy", last_price=1500.0)]
    txns = [T(1, 1, "2025-05-01", d.BUY, 100, 100000), T(2, 1, "2025-08-01", d.SELL, 50, 75000)]
    plain, sur = view(inst, txns), view(inst, txns, surcharge=0.10)
    assert sur["surcharge_rate"] == 0.1
    assert row(sur, 1)["tax_if_sold"] == pytest.approx(row(plain, 1)["tax_if_sold"] * 1.1)
    st = 25000 * 0.20 * CESS * 1.1
    assert row(sur, 1)["after_tax"] == pct([(date(2025, 5, 1), -100000), (date(2025, 8, 1), 75000 - st), (TODAY, 75000 - st)])


def test_a_holding_without_a_sale_is_costed_from_its_open_lots():
    inst = [I(1, d.EQUITY, "Big", last_price=3000.0), I(2, d.EQUITY, "Small", last_price=1500.0)]
    txns = [T(1, 1, "2024-01-10", d.BUY, 100, 100000), T(2, 2, "2024-01-10", d.BUY, 100, 100000)]
    with_sales = view(inst, txns)
    without = view(inst, txns, sales_by_id={})
    for iid in (1, 2):
        assert row(without, iid)["tax_if_sold"] == pytest.approx(row(with_sales, iid)["tax_if_sold"])
    assert without["tax_if_sold_today"] == pytest.approx(with_sales["tax_if_sold_today"])


def test_unpriced_tradable_and_cash_rows_are_left_out_and_an_empty_book_is_neutral():
    inst = [I(1, d.EQUITY, "No price"), I(2, d.CASH, "USD wallet", currency="USD")]
    txns = [T(1, 1, "2024-01-10", d.BUY, 100, 100000), T(2, 2, "2024-01-10", d.FX_IN, None, 84000, amount_fc=1000)]
    v = view(inst, txns)
    assert v["rows"] == [] and v["portfolio_xirr"] is None and v["after_tax_xirr"] is None and v["drag_pts"] is None
    assert v["tax_if_sold_today"] == 0.0
    assert after_tax.view(book([], []), [], [], SLAB, 0.0, TODAY, {})["rows"] == []


def test_portfolio_pools_every_row_and_after_tax_never_beats_pre_tax():
    inst = [I(1, d.EQUITY, "Infy", last_price=3000.0), I(2, d.FIXED_DEPOSIT, "FD", rate=7.0, maturity_date="2027-12-01"),
            I(3, d.EPF, "EPF")]
    txns = [T(1, 1, "2024-01-10", d.BUY, 200, 200000), T(2, 1, "2025-06-01", d.SELL, 100, 300000),
            T(3, 2, "2024-12-01", d.BUY, None, 100000), T(4, 3, "2024-04-05", d.BUY, None, 50000)]
    v = view(inst, txns)
    assert [r["instrument_id"] for r in v["rows"]] == [1, 2, 3]                     # by value, largest first
    assert v["after_tax_xirr"] <= v["portfolio_xirr"] and v["drag_pts"] == pytest.approx(round(v["portfolio_xirr"] - v["after_tax_xirr"], 2))
    assert v["tax_if_sold_today"] == pytest.approx(sum(r["tax_if_sold"] or 0 for r in v["rows"]))
    port = book(inst, txns)
    pre = [(date(2024, 1, 10), -200000), (date(2025, 6, 1), 300000), (date(2024, 12, 1), -100000), (date(2024, 4, 5), -50000),
           (TODAY, sum(p["value"] for p in port["positions"]))]
    assert v["portfolio_xirr"] == pct(pre)
    for r in v["rows"]:
        assert r["after_tax"] <= r["xirr"]
        assert set(r) == {"instrument_id", "name", "asset_class", "group", "value", "xirr", "after_tax", "drag_pts", "tax_if_sold", "note"}
