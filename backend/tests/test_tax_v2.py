"""Phase 4 (contract D): the open book by term, the liquidation estimate, income by payer with TDS, the rate card,
and the 'Opening balance' lot of unknown term. Engine level, same fixture style as test_tax_whatif."""
from datetime import date

import pytest

from tracker import domain as d, rates
from tracker.analytics.portfolio import compute_portfolio
from tracker.analytics.tax import (CLASS_LABEL, EQUITY_EXEMPTION_NOTE, MANDATE_NOTE, UNREALISED_NOTE, compute_tax,
                                   family_tax, open_lot_view, rate_card, what_if_sale)

TODAY = date(2025, 12, 1)          # FY2025-26: STCG 20%, LTCG 12.5% over ₹1.25L
FY = "FY2025-26"
SLAB = 0.30


def T(id_, iid, date_, type_, qty=None, amount=0.0, **kw):
    base = {"id": id_, "instrument_id": iid, "date": date_, "type": type_, "quantity": qty, "amount": amount,
            "amount_fc": None, "principal": None, "fees": None, "notes": None, "tds": None, "owner": "a"}
    base.update(kw)
    return base


def I(id_, ac, name, **kw):
    base = {"id": id_, "owner": "a", "asset_class": ac, "name": name, "currency": "INR", "status": "active"}
    base.update(kw)
    base.setdefault("tax_class", d.default_tax_class(ac, base.get("market"), base.get("category"), name))
    return base


def book(inst, txns, today=TODAY):
    return compute_portfolio(inst, txns, None, today=today), txns, inst


def tax_of(port, txns, inst, fy=FY, **kw):
    kw.setdefault("today", TODAY)
    return compute_tax(port, txns, inst, fy, SLAB, **kw)


# The brief's book: Infy long-term (+50k) and short-term (+30k) lots, a post-2023 debt fund (+5k, slab) and an
# equity opening-balance lot (+10k, term unknown).
INST = [I(1, d.EQUITY, "Infy", last_price=1500.0),
        I(2, d.MUTUAL_FUND, "Liquid fund", category="Debt: Liquid", last_price=105.0),
        I(3, d.EQUITY, "Old holding", last_price=200.0)]
TXNS = [T(1, 1, "2024-01-10", d.BUY, 100, 100000),          # long-term since 2025-01-11
        T(2, 1, "2025-06-01", d.BUY, 100, 120000),          # short-term until 2026-06-02
        T(3, 2, "2024-06-01", d.BUY, 1000, 100000),         # bought after 1 April 2023: slab whatever the holding period
        T(4, 3, "2024-04-01", d.BUY, 100, 10000, notes="Opening balance from CAS summary")]


def test_unrealised_counts_by_term_and_prices_a_liquidation():
    port, txns, inst = book(INST, TXNS)
    u = tax_of(port, txns, inst)["unrealised"]
    assert u["lt_lots"] == 1 and u["lt_gain"] == pytest.approx(50000)
    assert u["st_lots"] == 2 and u["st_gain"] == pytest.approx(30000 + 5000)     # Infy's short lot and the debt fund
    assert u["unknown_lots"] == 1 and u["unknown_gain"] == pytest.approx(10000)
    assert u["gain"] == pytest.approx(95000)
    # the long-term gain sits inside this FY's untouched ₹1.25L exemption; the short-term lot pays 20% + cess;
    # the debt fund is slab-rated and left out of the figure
    assert u["exemption_used"] == pytest.approx(50000)
    assert u["tax_if_sold"] == pytest.approx(30000 * 0.20 * 1.04)
    assert u["slab_base"] == pytest.approx(5000)
    assert u["note"] == UNREALISED_NOTE and "not a bill" in u["note"]


def test_exemption_is_applied_once_and_only_what_is_left_of_it():
    # a ₹1L long-term gain already booked this FY leaves ₹25k of the exemption for the open book
    inst = INST + [I(4, d.EQUITY, "Booked", last_price=1.0)]
    txns = TXNS + [T(5, 4, "2023-05-01", d.BUY, 10, 100000), T(6, 4, "2025-05-01", d.SELL, 10, 200000)]
    port, txns, inst = book(inst, txns)
    t = tax_of(port, txns, inst)
    assert t["equity_exemption"]["remaining"] == pytest.approx(25000)
    u = t["unrealised"]
    assert u["exemption_used"] == pytest.approx(25000)
    assert u["tax_if_sold"] == pytest.approx((25000 * 0.125 + 30000 * 0.20) * 1.04)


def test_a_loss_offsets_gains_the_way_set_off_does():
    # a slab-rated short-term loss (an international fund) first nets the slab bucket (the debt fund's ₹5k), then
    # what is left cancels the 20% equity gain
    inst = INST + [I(4, d.MUTUAL_FUND, "Global fund", last_price=30.0)]
    txns = TXNS + [T(5, 4, "2025-08-01", d.BUY, 100, 10000)]      # short-term loss of ₹7,000 at slab
    port, txns, inst = book(inst, txns)
    assert inst[3]["tax_class"] == d.TAX_FOREIGN
    u = tax_of(port, txns, inst)["unrealised"]
    assert u["st_gain"] == pytest.approx(30000 + 5000 - 7000) and u["st_lots"] == 3
    assert u["slab_base"] == pytest.approx(0)
    assert u["tax_if_sold"] == pytest.approx(28000 * 0.20 * 1.04)
    # a long-term loss only cancels long-term gains: the ₹50k exempt gain shrinks, the short-term bill does not
    inst2 = INST + [I(5, d.EQUITY, "Old loser", last_price=40.0)]
    txns2 = TXNS + [T(6, 5, "2023-08-01", d.BUY, 100, 10000)]     # long-term loss of ₹6,000
    port2, txns2, inst2 = book(inst2, txns2)
    u2 = tax_of(port2, txns2, inst2)["unrealised"]
    assert u2["lt_gain"] == pytest.approx(44000) and u2["lt_lots"] == 2
    assert u2["exemption_used"] == pytest.approx(44000)
    assert u2["tax_if_sold"] == pytest.approx(30000 * 0.20 * 1.04) and u2["slab_base"] == pytest.approx(5000)


def test_positions_split_one_fund_by_term_and_count_purchases():
    port, txns, inst = book(INST, TXNS)
    rows = tax_of(port, txns, inst)["positions"]
    assert [(r["name"], r["term"]) for r in rows] == [("Infy", "Long-term"), ("Infy", "Short-term"),
                                                       ("Old holding", "Unclassified"), ("Liquid fund", "Short-term")]
    lt, st, old, debt = rows
    assert lt["purchases"] == 1 and lt["qty"] == 100 and lt["cost"] == 100000 and lt["value"] == 150000
    assert lt["gain"] == 50000 and lt["gain_pct"] == 50.0 and lt["rate"] == 0.125
    assert lt["tax"] == pytest.approx(50000 * 0.125 * 1.04)          # no 112A share on a row
    assert lt["bought_from"] == lt["bought_to"] == "2024-01-10" and lt["deemed_short"] is False
    assert lt["class_label"] == CLASS_LABEL[d.TAX_EQUITY] and lt["asset_class"] == d.EQUITY and lt["tax_class"] == "equity"
    assert lt["lots"] == [{"date": "2024-01-10", "qty": 100, "cost": 100000, "value": 150000, "gain": 50000,
                           "held_days": (TODAY - date(2024, 1, 10)).days, "term": "Long-term", "lt_on": "2025-01-11",
                           "days_to_lt": 0, "locked_until": None}]
    assert st["rate"] == 0.20 and st["tax"] == pytest.approx(30000 * 0.20 * 1.04)
    assert st["lots"][0]["lt_on"] == "2026-06-02" and st["lots"][0]["days_to_lt"] == (date(2026, 6, 2) - TODAY).days
    assert debt["deemed_short"] is True and debt["rate"] is None and debt["tax"] is None
    assert debt["class_label"] == CLASS_LABEL[d.TAX_DEBT] and debt["lots"][0]["lt_on"] is None
    assert old["term"] == "Unclassified" and old["rate"] is None and old["tax"] is None and old["gain"] == 10000
    assert old["lots"][0]["term"] == "Unclassified" and old["lots"][0]["lt_on"] is None and old["lots"][0]["days_to_lt"] == 0


def test_two_lots_of_one_term_make_one_row_with_two_purchases():
    txns = TXNS + [T(5, 1, "2025-07-01", d.BUY, 50, 65000)]
    port, txns, inst = book(INST, txns)
    st = next(r for r in tax_of(port, txns, inst)["positions"] if r["name"] == "Infy" and r["term"] == "Short-term")
    assert st["purchases"] == 2 and st["qty"] == 150 and st["cost"] == 185000 and st["value"] == 225000
    assert st["bought_from"] == "2025-06-01" and st["bought_to"] == "2025-07-01"
    assert [l["date"] for l in st["lots"]] == ["2025-06-01", "2025-07-01"]


def test_a_losing_row_has_zero_tax():
    inst = [I(1, d.EQUITY, "Loser", last_price=50.0)]
    port, txns, inst = book(inst, [T(1, 1, "2025-08-01", d.BUY, 100, 10000)])
    r = tax_of(port, txns, inst)["positions"][0]
    assert r["gain"] == -5000 and r["gain_pct"] == -50.0 and r["tax"] == 0.0


def test_opening_balance_lots_are_unknown_only_when_the_transactions_are_given():
    port, txns, inst = book(INST, TXNS)
    with_txns = {l["name"]: l for l in open_lot_view(port, inst, TODAY, txns=txns)}
    assert with_txns["Old holding"]["term"] == "UNKNOWN" and with_txns["Old holding"]["lt_on"] is None
    assert with_txns["Old holding"]["days_to_lt"] == 0 and with_txns["Old holding"]["gain"] == 10000
    without = {l["name"]: l for l in open_lot_view(port, inst, TODAY)}
    assert without["Old holding"]["term"] == "LTCG"             # harvesting and sale planning keep the recorded date
    t = tax_of(port, txns, inst)
    assert {l["term"] for l in t["opportunities"]["open_lots"]} == {"LTCG", "STCG"}


def test_dividend_with_tds_is_grossed_up_and_credited():
    inst = [I(1, d.EQUITY, "Infy", last_price=1500.0)]
    txns = [T(1, 1, "2024-01-10", d.BUY, 100, 100000),
            T(2, 1, "2025-08-15", d.DIVIDEND, None, 3150, tds=350)]
    port, txns, inst = book(inst, txns)
    t = tax_of(port, txns, inst)
    assert t["income_entries"] == [{"txn_id": 2, "instrument_id": 1, "name": "Infy", "asset_class": "equity", "date": "2025-08-15",
                                    "kind": "dividend", "gross": 3500.0, "tds": 350.0, "net": 3150.0, "source": "Dividend entry"}]
    assert t["income_rows"] == [{"instrument_id": 1, "name": "Infy", "asset_class": "equity", "entries": 1, "dividends": 3500.0,
                                 "interest": 0.0, "gross": 3500.0, "tds": 350.0, "net": 3150.0, "source": "Dividend entry"}]
    assert t["income_totals"] == {"dividends": 3500.0, "interest": 0.0, "gross": 3500.0, "tds": 350.0, "net": 3150.0,
                                  "entries": 1, "payers": 1}
    assert t["income"] == {"dividends": 3500.0} and t["income_total"] == 3500.0
    e = t["estimate"]
    assert e["tds_credit"] == 350.0 and e["income_tax"] == pytest.approx(3500 * SLAB)
    assert e["total"] == pytest.approx(3500 * SLAB * 1.04 - 350)


def test_tds_credit_never_takes_the_bill_below_zero():
    inst = [I(1, d.EQUITY, "Infy", last_price=1500.0)]
    txns = [T(1, 1, "2024-01-10", d.BUY, 100, 100000), T(2, 1, "2025-08-15", d.DIVIDEND, None, 100, tds=5000)]
    port, txns, inst = book(inst, txns)
    e = tax_of(port, txns, inst)["estimate"]
    assert e["tds_credit"] == 5000.0 and e["total"] == 0.0


def test_interest_kinds_and_payer_rows():
    inst = [I(1, d.FIXED_DEPOSIT, "HDFC FD", rate=7.0, tenure_months=12),
            I(2, d.P2P, "Lender", tenure_months=12),
            I(3, d.COMMODITY, "SGB 2029", category=d.CAT_GOLD_BOND, last_price=7000.0)]
    txns = [T(1, 1, "2025-01-01", d.BUY, None, 100000),
            T(2, 1, "2025-07-01", d.INTEREST, None, 3400, tds=100),
            T(3, 1, "2025-12-01", d.MATURITY, None, 103500, principal=100000, tds=0),
            T(4, 2, "2025-01-01", d.BUY, None, 12000),
            T(5, 2, "2025-05-01", d.REPAYMENT, None, 1100, principal=1000),
            T(6, 3, "2024-05-01", d.BUY, 10, 60000),
            T(7, 3, "2025-11-01", d.INTEREST, None, 750)]
    port, txns, inst = book(inst, txns)
    t = tax_of(port, txns, inst)
    kinds = {(e["name"], e["kind"]): e for e in t["income_entries"]}
    assert kinds[("HDFC FD", "interest")]["gross"] == 3500.0 and kinds[("HDFC FD", "interest")]["net"] == 3400.0
    assert kinds[("HDFC FD", "maturity_interest")]["gross"] == 3500.0 and kinds[("HDFC FD", "maturity_interest")]["source"] == "Maturity less principal"
    assert kinds[("Lender", "p2p_interest")]["gross"] == 100.0 and kinds[("Lender", "p2p_interest")]["tds"] == 0.0
    assert kinds[("SGB 2029", "gold_bond_interest")]["gross"] == 750.0
    assert [e["date"] for e in t["income_entries"]] == sorted(e["date"] for e in t["income_entries"])
    rows = {r["name"]: r for r in t["income_rows"]}
    assert rows["HDFC FD"] == {"instrument_id": 1, "name": "HDFC FD", "asset_class": d.FIXED_DEPOSIT, "entries": 2, "dividends": 0.0,
                               "interest": 7000.0, "gross": 7000.0, "tds": 100.0, "net": 6900.0,
                               "source": "Interest entry, Maturity less principal"}
    assert [r["name"] for r in t["income_rows"]] == ["HDFC FD", "SGB 2029", "Lender"]      # by gross, largest first
    assert t["income_totals"] == {"dividends": 0.0, "interest": 7850.0, "gross": 7850.0, "tds": 100.0, "net": 7750.0,
                                  "entries": 4, "payers": 3}
    assert t["income"] == {"fd_interest": 7000.0, "p2p_interest": 100.0, "gold_bond_interest": 750.0, "dividends": 0.0}
    assert t["estimate"]["tds_credit"] == 100.0


def test_a_year_without_income_or_prices_keeps_the_neutral_shapes():
    inst = [I(1, d.EQUITY, "Unpriced")]
    port, txns, inst = book(inst, [T(1, 1, "2024-01-10", d.BUY, 100, 100000)])
    t = tax_of(port, txns, inst)
    assert t["positions"] == [] and t["income_entries"] == [] and t["income_rows"] == []
    assert t["unrealised"]["lt_lots"] == 0 and t["unrealised"]["tax_if_sold"] == 0.0
    assert t["income_totals"]["payers"] == 0 and t["estimate"]["tds_credit"] == 0.0


def test_a_past_fy_prices_the_open_book_against_todays_exemption():
    # viewing FY2024-25: a ₹1.25L long-term gain booked in the current FY has used today's exemption up
    inst = INST + [I(4, d.EQUITY, "Booked", last_price=1.0)]
    txns = TXNS + [T(5, 4, "2023-05-01", d.BUY, 10, 100000), T(6, 4, "2025-05-01", d.SELL, 10, 300000)]
    port, txns, inst = book(inst, txns)
    past = tax_of(port, txns, inst, fy="FY2024-25")
    assert past["equity_exemption"]["remaining"] == pytest.approx(125000)     # that year's own, untouched
    assert past["unrealised"]["exemption_used"] == 0.0
    assert past["unrealised"]["tax_if_sold"] == pytest.approx((50000 * 0.125 + 30000 * 0.20) * 1.04)


def test_what_if_sale_is_unchanged_by_the_new_keys():
    inst = [I(1, d.EQUITY, "Infy", last_price=1500.0)]
    txns = [T(1, 1, "2025-06-01", d.BUY, 100, 100000), T(2, 1, "2025-08-15", d.DIVIDEND, None, 3150, tds=350)]
    port, txns, inst = book(inst, txns)
    r = what_if_sale(port, txns, inst, 1, 100, slab_rate=SLAB, today=TODAY)
    assert r["tax_now"] == pytest.approx(50000 * 0.20 * 1.04)                # the TDS credit cancels in the difference


def test_family_merge_sums_the_new_keys():
    a = book(INST, TXNS)
    b_inst = [I(9, d.EQUITY, "Wipro", owner="b", last_price=600.0)]
    b_txns = [T(91, 9, "2025-09-01", d.BUY, 10, 5000, owner="b"), T(92, 9, "2025-10-01", d.DIVIDEND, None, 900, tds=100, owner="b")]
    b = book(b_inst, b_txns)
    fam = family_tax([("a", tax_of(*a)), ("b", tax_of(*b))])
    assert fam["unrealised"]["st_lots"] == 3 and fam["unrealised"]["lt_lots"] == 1 and fam["unrealised"]["unknown_lots"] == 1
    assert fam["unrealised"]["st_gain"] == pytest.approx(36000) and fam["unrealised"]["note"] == UNREALISED_NOTE
    assert fam["unrealised"]["tax_if_sold"] == pytest.approx((30000 + 1000) * 0.20 * 1.04)
    assert [p["gain"] for p in fam["positions"]] == sorted((p["gain"] for p in fam["positions"]), reverse=True)
    assert fam["income_totals"] == {"dividends": 1000.0, "interest": 0.0, "gross": 1000.0, "tds": 100.0, "net": 900.0,
                                    "entries": 1, "payers": 1}
    assert fam["estimate"]["tds_credit"] == 100.0 and len(fam["income_rows"]) == 1 and len(fam["income_entries"]) == 1


def test_rate_card_has_six_rows_at_todays_rates():
    card = rate_card(TODAY)
    assert card["as_of"] == "2025-12-01" and card["mandate_note"] == MANDATE_NOTE
    rows = {r["key"]: r for r in card["rows"]}
    assert list(rows) == ["equity", "foreign_equity", "listed_other", "physical", "debt_old", "debt_new"]
    eq = rows["equity"]
    assert eq["lt_after_months"] == 12 and eq["stcg_rate"] == 0.20 and eq["ltcg_rate"] == 0.125
    assert eq["exemption"] == EQUITY_EXEMPTION_NOTE and "₹1,25,000" in eq["exemption"]
    assert rows["foreign_equity"]["lt_after_months"] == 24 and rows["foreign_equity"]["stcg_rate"] is None
    assert rows["listed_other"]["lt_after_months"] == 12 and rows["physical"]["lt_after_months"] == 24
    assert rows["debt_old"]["ltcg_rate"] == 0.125 and rows["debt_old"]["lt_after_months"] == 24
    assert rows["debt_new"] == {"key": "debt_new", "asset": rows["debt_new"]["asset"], "note": rows["debt_new"]["note"],
                                "lt_after_months": None, "ltcg_rate": None, "stcg_rate": None, "exemption": None}
    assert all(r["exemption"] is None for k, r in rows.items() if k != "equity")
    assert all(r["asset"] and r["note"] for r in card["rows"])
    # before 23 July 2024 the card shows the older rates
    old = {r["key"]: r for r in rate_card(date(2024, 7, 1))["rows"]}
    assert old["equity"]["stcg_rate"] == 0.15 and old["equity"]["ltcg_rate"] == 0.10 and old["listed_other"]["lt_after_months"] == 36
    assert rates.CAPITAL_GAINS["equity"][-1][0] == "2024-07-23"
