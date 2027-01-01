"""Hand-checked cases for the money maths, and laws every portfolio must obey. Each case here was once wrong."""
import random
from datetime import date, timedelta

import pytest

from tracker import domain as d
from tracker.analytics.history import build_history
from tracker.analytics.portfolio import compute_portfolio, epf_accrued, with_principal
from tracker.analytics.tax import classify, compute_tax, long_term_from

TODAY = date(2026, 12, 1)
_ids = iter(range(1, 10_000_000))


def inst(ac, **k):
    base = dict(id=next(_ids), owner="a", name=ac, asset_class=ac, market=None, currency="INR", last_price=None, prev_close=None,
                symbol=None, rate=None, maturity_date=None, tenure_months=None, status=None, tax_class=None, category=None)
    return {**base, **k}


def txn(i, typ, day, amount=0.0, qty=None, fc=None, principal=None):
    return dict(id=next(_ids), instrument_id=i["id"], type=typ, date=str(day), amount=amount, quantity=qty, amount_fc=fc,
                principal=principal, fees=None)


def port(insts, txns, today=TODAY, fx=85.0):
    return compute_portfolio(insts, txns, fx, today=today)


def tax(insts, txns, fy="FY2026-27", slab=0.30):
    return compute_tax(port(insts, txns), txns, insts, fy, slab, TODAY, with_opportunities=False)


def stock(**k):
    return inst(d.EQUITY, tax_class=d.TAX_EQUITY, **k)


def trade(i, bought, cost, sold, got, qty=10):
    return [txn(i, d.BUY, bought, cost, qty), txn(i, d.SELL, sold, got, qty)]


# ── holding periods ──
@pytest.mark.parametrize("cls,bought,sold,term", [
    (d.TAX_EQUITY, "2023-03-10", "2024-03-10", "STCG"),      # exactly 12 months, over a leap day (366 days)
    (d.TAX_EQUITY, "2023-03-10", "2024-03-11", "LTCG"),
    (d.TAX_EQUITY, "2025-03-10", "2026-03-10", "STCG"),
    (d.TAX_EQUITY, "2025-03-10", "2026-03-11", "LTCG"),
    (d.TAX_FOREIGN, "2023-06-01", "2025-06-01", "STCG"),
    (d.TAX_FOREIGN, "2023-06-01", "2025-06-02", "LTCG"),
    (d.TAX_DEBT, "2023-03-31", "2026-06-10", "LTCG"),        # bought before 1 Apr 2023: 12.5% after 24 months
    (d.TAX_DEBT, "2023-04-01", "2026-06-10", "STCG"),
    (d.TAX_LISTED_OTHER, "2023-05-01", "2025-03-31", "STCG"),  # gold ETF while it was a "specified" fund
    (d.TAX_LISTED_OTHER, "2023-05-01", "2025-04-01", "LTCG"),
])
def test_long_term_starts_after_whole_months(cls, bought, sold, term):
    assert classify(cls, bought, sold, False)[0] == term


def test_leap_day_purchase():
    assert long_term_from("2024-02-29", 12) == date(2025, 3, 2)


# ── set-off ──
def test_intraday_loss_does_not_cancel_capital_gains():
    a, b = stock(), stock()
    r = tax([a, b], trade(a, "2026-05-04", 100000, "2026-05-04", 80000) + trade(b, "2026-04-06", 50000, "2026-06-08", 70000))
    assert r["estimate"]["total"] == pytest.approx(20000 * 0.20 * 1.04)


def test_capital_loss_does_not_cancel_intraday_profit():
    a, b = stock(), stock()
    r = tax([a, b], trade(a, "2026-05-04", 100000, "2026-05-04", 110000) + trade(b, "2026-04-06", 70000, "2026-06-08", 50000))
    assert r["estimate"]["total"] == pytest.approx(10000 * 0.30 * 1.04)
    assert r["set_off"]["carry_forward_st"] == 20000


def test_losses_are_brought_forward():
    a = stock()
    tx = trade(a, "2025-05-01", 100000, "2025-08-01", 60000) + trade(a, "2026-04-10", 100000, "2026-07-10", 130000)
    r = tax([a], tx)
    assert r["set_off"]["brought_forward_st"] == 40000 and r["set_off"]["carry_forward_st"] == 10000
    assert r["estimate"]["total"] == 0


def test_a_long_term_loss_brought_forward_only_reduces_long_term_gains():
    a = stock()
    tx = trade(a, "2023-05-01", 100000, "2025-08-01", 60000) + trade(a, "2026-04-10", 100000, "2026-07-10", 130000)
    r = tax([a], tx)
    assert r["estimate"]["total"] == pytest.approx(30000 * 0.20 * 1.04) and r["set_off"]["carry_forward_lt"] == 40000


def test_a_loss_lapses_after_eight_years():
    a = stock()
    old = trade(a, "2017-05-01", 100000, "2017-08-01", 60000)        # FY2017-18: usable up to FY2025-26
    assert tax([a], old + trade(a, "2025-05-02", 100000, "2025-07-10", 130000), "FY2025-26")["estimate"]["total"] == 0
    assert tax([a], old + trade(a, "2026-05-02", 100000, "2026-07-10", 130000))["estimate"]["total"] > 0


def test_equity_short_term_line_is_not_called_slab_when_the_slab_is_also_20_percent():
    a = stock()
    r = tax([a], trade(a, "2026-04-06", 50000, "2026-06-08", 70000), slab=0.20)
    assert [l["slab"] for l in r["tax_lines"]] == [False]


# ── deposits, loans, EPF ──
def test_p2p_interest_is_the_same_everywhere_without_a_split():
    p = inst(d.P2P, tenure_months=10, rate=12)
    tx = [txn(p, d.BUY, "2026-04-05", 10000)] + [txn(p, d.REPAYMENT, f"2026-{m:02d}-05", 1055.82) for m in range(5, 9)]
    shown = port([p], tx)["positions"][0]["interest"]
    assert shown == pytest.approx(4 * 55.82)
    assert tax([p], tx)["income"]["p2p_interest"] == pytest.approx(shown)
    assert sum(t["amount"] - t["principal"] for t in with_principal([p], tx) if t["type"] == d.REPAYMENT) == pytest.approx(shown)


def test_fd_that_pays_interest_out_goes_back_to_its_principal():
    f = inst(d.FIXED_DEPOSIT, rate=7, maturity_date="2027-01-01")
    days = [date(2022, 1, 1) + timedelta(days=round(91.3125 * k)) for k in range(1, 20)]
    tx = [txn(f, d.BUY, "2022-01-01", 100000)] + [txn(f, d.INTEREST, x, 1750) for x in days]
    p = port([f], tx, today=days[-1])["positions"][0]
    assert p["value"] == 100000 and p["maturity_value"] == 100000
    assert port([f], tx, today=days[-1] + timedelta(days=30))["positions"][0]["value"] == pytest.approx(100572, abs=5)


def test_fd_each_deposit_earns_from_its_own_date():
    f = inst(d.FIXED_DEPOSIT, rate=8)
    tx = [txn(f, d.BUY, "2025-01-01", 100000), txn(f, d.BUY, "2026-01-01", 100000)]
    assert port([f], tx, today=date(2026, 1, 1))["positions"][0]["value"] == pytest.approx(100000 * 1.02 ** 4 + 100000, abs=0.01)


def test_cumulative_fd_is_unchanged():
    f = inst(d.FIXED_DEPOSIT, rate=7, maturity_date="2027-01-01")
    p = port([f], [txn(f, d.BUY, "2026-01-01", 100000)], today=date(2027, 1, 1))["positions"][0]
    assert p["value"] == p["maturity_value"] == pytest.approx(100000 * 1.0175 ** 4, abs=0.01)


def due(ts, day):
    """EPFO's interest rule. The importer uses it to tell late interest from a missing contribution; EPF itself is never valued with it."""
    return epf_accrued(sorted(ts, key=lambda t: t["date"]), 8.25, day)


def worth(ts, day):
    return sum(t["amount"] * (-1 if t["type"] == d.SELL else 1) for t in ts) + due(ts, day)


def test_epf_uncredited_years_compound_on_31_march():
    e = inst(d.EPF, rate=8.25)
    v = worth([txn(e, d.BUY, "2024-04-01", 100000)], date(2026, 3, 31))
    assert v == pytest.approx(100000 * (1 + 0.0825 * 11 / 12) * 1.0825, abs=0.01)      # earns from 1 May


@pytest.mark.parametrize("day", ["2026-03-01", "2026-03-28", "2026-03-31", "2026-04-02"])
def test_epf_interest_posted_around_the_year_end_is_counted_once(day):
    e = inst(d.EPF, rate=8.25)
    tx = [txn(e, d.BUY, "2025-04-01", 100000), txn(e, d.CREDIT, day, 7549.32)]
    assert due(tx, date(2026, 12, 31)) == pytest.approx(107549.32 * 0.0825 * 9 / 12, abs=0.01)


def test_epf_interest_posted_late_does_not_lose_the_months_since_march():
    e = inst(d.EPF, rate=8.25)
    tx = [txn(e, d.BUY, "2025-04-01", 100000), txn(e, d.CREDIT, "2026-09-15", 7549.32)]     # 334 days at 8.25%
    v = worth(tx, date(2026, 9, 15))
    assert v == pytest.approx(107549.32 * (1 + 0.0825 * 5.5 / 12), abs=0.01)     # April to August and half of September
    before = worth(tx[:1], date(2026, 9, 14))
    assert v - before == pytest.approx(0, abs=30)      # posting the interest is not itself a gain


# ── returns ──
def test_a_large_buy_into_a_small_portfolio_is_not_a_crash():
    e = inst(d.EQUITY, symbol="X", last_price=99)
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(20)]
    tx = [txn(e, d.BUY, days[0], 100, 1), txn(e, d.BUY, days[9], 100000, 1000)]
    m = build_history([e], tx, {"X": [(x.isoformat(), 100 if x < days[9] else 99) for x in days]}, [], {}, today=days[-1])["metrics"]
    assert m["twr"] == pytest.approx(-1.0, abs=0.01) and m["max_drawdown"] == pytest.approx(-1.0, abs=0.01)


# ── laws, over random portfolios ──
def _book(rnd):
    insts, txns = [], []
    s = stock(symbol="S", last_price=round(rnd.uniform(10, 900), 2))
    held, day = 0, date(2023, 1, 2)
    for _ in range(rnd.randint(2, 12)):
        day += timedelta(days=rnd.randrange(1, 90))
        k, c = rnd.randint(1, 60), rnd.random()
        if held < 1 or c < 0.5:
            held += k; txns.append(txn(s, d.BUY, day, round(k * rnd.uniform(10, 900), 2), k))
        elif c < 0.8:
            k = min(k, held); held -= k; txns.append(txn(s, d.SELL, day, round(k * rnd.uniform(10, 900), 2), k))
        elif c < 0.9:
            held *= 2; txns.append(txn(s, d.SPLIT, day, 0, 2))
        else:
            txns.append(txn(s, d.DIVIDEND, day, round(held * 2.5, 2)))
    w, u = inst(d.CASH, currency="USD"), inst(d.EQUITY, market="USA", currency="USD", last_price=rnd.uniform(50, 300))
    usd = rnd.uniform(500, 3000)
    txns += [txn(w, d.FX_IN, "2024-02-03", usd * rnd.uniform(75, 86), fc=usd), txn(u, d.BUY, "2025-06-02", usd * 0.6 * rnd.uniform(75, 90), 10, fc=usd * 0.6),
             txn(u, d.SELL, "2025-10-02", usd * 0.3 * rnd.uniform(75, 90), 4, fc=usd * 0.3), txn(u, d.DIVIDEND, "2025-09-01", 510, fc=6)]
    p = inst(d.P2P, tenure_months=12, rate=12, maturity_date="2027-05-05")
    txns += [txn(p, d.BUY, "2026-05-05", 12000)] + [txn(p, d.REPAYMENT, f"2026-{m:02d}-05", 1066, principal=rnd.choice([None, 950 + m])) for m in range(6, 12)]
    e = inst(d.EPF, rate=8.25)
    txns += [txn(e, d.BUY, f"2025-{m:02d}-15", 9600) for m in range(4, 13)] + [txn(e, d.CREDIT, "2026-08-31", 3000), txn(e, d.SELL, "2026-10-01", rnd.uniform(0, 89000))]
    f = inst(d.FIXED_DEPOSIT, rate=7.1, maturity_date="2027-06-01")
    txns += [txn(f, d.BUY, "2025-06-01", 50000)] + [txn(f, d.INTEREST, x, 880) for x in rnd.choice([[], ["2025-09-01", "2025-12-01", "2026-03-01"]])]
    return [s, w, u, p, e, f], txns


OUT = (d.SELL, d.DIVIDEND, d.INTEREST, d.REPAYMENT, d.MATURITY)


@pytest.mark.parametrize("seed", range(40))
def test_gain_is_value_plus_money_out_minus_money_in(seed):
    insts, txns = _book(random.Random(seed))
    us = next(i["id"] for i in insts if i["market"] == "USA")
    t = port(insts, txns)["totals"]
    outside = [x for x in txns if x["instrument_id"] != us]       # US trades stay inside the US account
    put_in = sum(x["amount"] for x in outside if x["type"] in (d.BUY, d.FX_IN))
    taken = sum(x["amount"] for x in outside if x["type"] in OUT)
    assert t["total_gain"] == pytest.approx(t["value"] + taken - put_in, abs=0.1)
    m = build_history(insts, txns, {"S": [("2023-01-01", 100.0)]}, [], {}, today=TODAY, usd_inr=85.0)["metrics"]
    assert m["end_value"] == pytest.approx(t["value"], abs=0.1)     # the history ends exactly where the portfolio is
    assert m["gain"] == pytest.approx(t["total_gain"], abs=0.1)
    assert m["max_drawdown"] >= -100

# ── buybacks, gold bonds, 2018 prices, surcharge ──
def test_buyback_follows_the_rule_of_its_date():
    for sold, dividends, gain in (("2024-09-30", 0, 0), ("2025-06-02", 60000, -40000), ("2026-06-02", 0, 20000)):
        a = stock()
        tx = trade(a, "2023-05-01", 40000, sold, 60000)
        tx[1]["kind"] = d.KIND_BUYBACK
        r = tax([a], tx, d.fy_of(sold))
        assert (r["income"].get("dividends", 0), r["total_realized"]) == (dividends, gain), sold


@pytest.mark.parametrize("category,kind,sold,taxed", [
    (d.CAT_GOLD_BOND, d.KIND_REDEMPTION, "2026-06-02", 0), (d.CAT_GOLD_BOND_MARKET, d.KIND_REDEMPTION, "2026-06-02", 60000),
    (d.CAT_GOLD_BOND_MARKET, d.KIND_REDEMPTION, "2026-03-31", 0), (d.CAT_GOLD_BOND, None, "2026-06-02", 60000)])
def test_gold_bond_repayment_is_tax_free_only_when_the_rules_say_so(category, kind, sold, taxed):
    g = inst(d.COMMODITY, tax_class=d.TAX_LISTED_OTHER, category=category)
    tx = trade(g, "2018-06-01", 30000, sold, 90000)
    tx[1]["kind"] = kind
    assert tax([g], tx, d.fy_of(sold))["total_realized"] == taxed


def test_gold_bond_interest_is_income():
    g = inst(d.COMMODITY, tax_class=d.TAX_LISTED_OTHER, category=d.CAT_GOLD_BOND, last_price=9000)
    tx = [txn(g, d.BUY, "2022-06-01", 50000, 10), txn(g, d.INTEREST, "2026-06-01", 625)]
    assert tax([g], tx)["income"]["gold_bond_interest"] == 625
    assert port([g], tx)["positions"][0]["income"] == 625


def test_physical_gold_needs_24_months():
    assert d.default_tax_class(d.COMMODITY, category="Physical") == d.TAX_PHYSICAL
    assert classify(d.TAX_PHYSICAL, "2024-08-01", "2026-08-01", False)[0] == "STCG"
    assert classify(d.TAX_PHYSICAL, "2024-08-01", "2026-08-02", False)[:2] == ("LTCG", 0.125)


def test_shares_bought_before_february_2018_use_that_days_price():
    a = stock(fmv_2018=150)
    tx = trade(a, "2016-01-04", 1000, "2026-06-01", 5000)       # 10 shares: paid 100 each, 150 on 31 Jan 2018, sold at 500
    assert tax([a], tx)["total_realized"] == 5000 - 1500
    b = stock(fmv_2018=900)
    assert tax([b], trade(b, "2016-01-04", 1000, "2026-06-01", 5000))["total_realized"] == 0     # never a made-up loss


def test_surcharge_needs_the_total_income_and_is_capped_on_gains():
    a = stock()
    tx = trade(a, "2023-05-01", 100000, "2026-06-01", 325000)       # long-term gain 2,25,000: 1,00,000 taxable at 12.5%
    p = port([a], tx)
    run = lambda income: compute_tax(p, tx, [a], "FY2026-27", 0.30, TODAY, with_opportunities=False, other_income=income)["estimate"]
    assert run(None)["surcharge"] == 0
    assert run(6_000_000)["surcharge"] == pytest.approx(1250) and run(30_000_000)["surcharge"] == pytest.approx(1875)
    assert run(6_000_000)["total"] == pytest.approx((12500 + 1250) * 1.04)


def test_ppf_earns_for_the_month_when_paid_in_by_the_5th():
    early, late = inst(d.EPF, category="PPF"), inst(d.EPF, category="PPF")
    on_5th = port([early], [txn(early, d.BUY, "2025-04-05", 100000)], today=date(2026, 3, 31))["positions"][0]
    on_6th = port([late], [txn(late, d.BUY, "2025-04-06", 100000)], today=date(2026, 3, 31))["positions"][0]
    assert on_5th["accrued_interest"] == pytest.approx(7100, abs=0.01) and on_6th["accrued_interest"] == pytest.approx(7100 * 11 / 12, abs=0.01)


def test_provident_fund_uses_each_years_rate():
    e = inst(d.EPF)
    v = worth([txn(e, d.BUY, "2021-03-10", 100000)], date(2023, 3, 31))
    assert v == pytest.approx(100000 * 1.081 * 1.0815, abs=0.01)      # 8.10% for 2021-22, 8.15% for 2022-23


def test_ppf_interest_changes_with_the_quarterly_rate():
    from tracker import rates
    assert [round(rates.fund_year(y, True), 4) for y in (2015, 2016, 2017, 2018, 2019, 2020, 2025)] == [8.7, 8.05, 7.775, 7.8, 7.925, 7.1, 7.1]
    # 1 lakh from 1 April 2017 to 31 March 2018: 3 months at 7.9, 6 at 7.8, 3 at 7.6
    ts = [{"type": "BUY", "date": "2017-04-01", "amount": 100000.0}]
    got = epf_accrued(ts, None, date(2018, 3, 31), True)
    assert got == pytest.approx(100000 * (3 * 7.9 + 6 * 7.8 + 3 * 7.6) / 1200, abs=0.01)
    # a rate typed on the account counts only where none is declared yet
    assert rates.fund_rate(date(2026, 11, 1), True, 6.9) == 7.1 and rates.fund_rate(date(2027, 1, 5), True, 6.9) == 6.9
    assert rates.fund_rate(date(2019, 6, 1)) == 8.5 and rates.fund_rate(date(2018, 6, 1)) == 8.65


def test_epf_interest_matches_a_passbook_worked_out_by_hand():
    """₹10,000 on the 15th of each month of 2025-26: the April money earns for 11 months, March's for none, so the year's
    interest is 10,000 x (11 + 10 + ... + 0) x 8.25% / 12."""
    e = inst(d.EPF, rate=8.25)
    tx = [txn(e, d.BUY, f"{2025 + (m > 12)}-{(m - 1) % 12 + 1:02d}-15", 10000) for m in range(4, 16)]
    by_hand = 10000 * 66 * 8.25 / 1200
    assert due(tx, date(2026, 3, 31)) == pytest.approx(by_hand, abs=0.01)
    # the same money, whether the interest has been posted yet or not
    posted = [*tx, txn(e, d.CREDIT, "2026-08-20", by_hand)]
    a, b = (worth(x, date(2026, 10, 10)) for x in (tx, posted))
    assert a == pytest.approx(b, abs=0.01)


def test_epf_counts_only_the_interest_its_passbook_lists():
    """Contributions less withdrawals plus the interest entries, whatever the rate; PPF, which has no passbook import, still accrues."""
    e, p = inst(d.EPF, rate=8.25), inst(d.EPF, category="PPF")
    tx = [txn(e, d.BUY, "2024-05-15", 100000), txn(e, d.CREDIT, "2025-03-31", 6875), txn(e, d.SELL, "2025-08-20", 30000), txn(e, d.BUY, "2025-09-15", 5000)]
    other = [txn(p, d.BUY, "2025-04-02", 100000)]
    for day in (date(2025, 9, 20), date(2026, 3, 31), date(2026, 12, 31)):
        (x,) = port([e], tx, today=day)["positions"]
        assert (x["value"], x["interest_credited"], x["accrued_interest"], x["total_return"]) == (81875, 6875, 0, 6875)
        assert build_history([e], tx, {}, [], {}, today=day)["series"][-1]["value"] == 81875
    assert port([p], other, today=date(2026, 3, 31))["positions"][0]["accrued_interest"] == pytest.approx(7100, abs=0.01)


def test_ppf_withdrawal_and_yearly_compounding():
    p = inst(d.EPF, category="PPF")
    tx = [txn(p, d.BUY, "2024-04-02", 100000), txn(p, d.SELL, "2025-08-20", 40000)]
    v = port([p], tx, today=date(2026, 3, 31))["positions"][0]["value"]
    after_one = 100000 * 1.071
    assert v == pytest.approx(after_one - 40000 + (after_one * 4 + (after_one - 40000) * 8) * 7.1 / 1200, abs=0.01)
