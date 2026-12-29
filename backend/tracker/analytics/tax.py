"""Indian capital-gains estimate per financial year, plus harvesting opportunities.

Rules encoded (resident individual, as amended by Finance (No.2) Act 2024):
  * Holding periods are calendar months ("more than 12 months"), so leap years don't shift them.
  * Listed equity / equity MFs (s.111A/112A): long-term if held > 12 months.
    STCG 20% (15% for transfers before 23-Jul-2024); LTCG 12.5% (10% before) above an annual
    exemption of ₹1.25 lakh (₹1 lakh up to FY2023-24).
  * Foreign equity / overseas FoFs: long-term if held > 24 months, LTCG 12.5% (20% before
    23-Jul-2024); short-term gains at slab rate.
  * Other listed units (gold/silver ETFs): long-term if held > 12 months, LTCG 12.5%; STCG at slab.
    Units bought from 1-Apr-2023 and sold before 1-Apr-2025 were "specified" units (s.50AA): slab rate.
  * Debt MFs bought from 1-Apr-2023: slab rate regardless of holding period. Older units: long-term if
    held > 24 months, LTCG 12.5% (before 23-Jul-2024: > 36 months, 20%; indexation is not modelled).
  * Same-day equity round trips: speculative business income at slab rate. A speculative loss reduces only
    speculative gains, and capital losses never reduce speculative income.
  * Short-term losses set off against any capital gain; long-term losses only against LTCG.
    Losses left over are brought forward for 8 years (assumes the returns were filed on time).
  * Health & education cess 4% on the computed tax. Surcharge applies once the owner's other income is
    known (setting `annualIncome`); marginal relief is not modelled.
This is an estimate for planning, not tax advice.

Also here (SPEC §6.9, AMENDMENTS G11):
  * `what_if_sale` prices a hypothetical sale as the difference between two `compute_tax` runs, so
    this FY's set-off and exemption use stay exactly as they are; it hints when waiting a few weeks
    turns short-term lots long-term.
  * `harvest_plan` lists the long-term equity lots to book (and rebuy) inside the unused exemption.
    In the current FY `ltcg_harvest.suggested_booking` / `future_tax_saved` are the plan's
    `total_gain` / `future_tax_saved`, so every surface quotes the amount the plan actually books.
  * `plan_sales` (P2, AMENDMENTS K12) picks which holdings to sell to free an amount per segment, lowest
    tax first, and costs the sales together so the exemption is used once. `goals.rebalance_plan` and
    `optimizer.suggest` share it.

Phase 4 (design/upgrade/analysis/phase4/contract.md, section D): `compute_tax` also returns the open book by term
(`unrealised`, `positions`), the FY's income by entry and payer with TDS (`income_entries`, `income_rows`,
`income_totals`; `income` is now gross and `estimate.total` is net of `tds_credit`), and `rate_card` gives today's
rules by tax class. A lot whose buy notes start with 'Opening balance' has no real purchase date: `open_lot_view`
marks it UNKNOWN when given the transactions.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import asdict
from datetime import date, timedelta

from .. import domain as d, rates
from .portfolio import EPS, RealizedLot, elss_unlock, run_fifo, to_date, with_principal, _f

CARRY_YEARS = rates.CARRY_YEARS
CESS = rates.CESS

WAIT_WINDOW_DAYS = 90         # what_if_sale: hint to wait when a consumed lot turns long-term within this
MAX_AHEAD_DAYS = 365          # what_if_sale: furthest sell_date accepted
HARVEST_BUFFER = 1000.0       # harvest_plan stops at remaining_exemption − this (A12)
HARVEST_LT_RATE = 0.125       # future_tax_saved basis: 12.5%, before the 4% cess (G11)
CHARGES_NOTE = "Brokerage, STT and stamp duty from imports are not deducted."   # D12
REBUY_NOTE = "Rebuy the next trading day — a same-day rebuy is netted as intraday and books nothing."
PLAN_MIN_SELL = 500.0         # plan_sales: after the first sell, a leg stops when less than this is left to free

# Phase 4 (contract D): the open book by term, income by payer with TDS, and the rate card.
OPENING_NOTES = "Opening balance"      # a buy whose notes start with this has no real purchase date: term unknown
TERM_LABEL = {"LTCG": "Long-term", "STCG": "Short-term", "UNKNOWN": "Unclassified"}
CLASS_LABEL = {
    d.TAX_EQUITY: "Equity — listed shares, equity funds, ETFs, arbitrage & business trusts",
    d.TAX_FOREIGN: "Non-equity funds — India-listed international, multi-asset, fund-of-funds",
    d.TAX_LISTED_OTHER: "Listed bonds, NCDs & sovereign gold bonds",
    d.TAX_PHYSICAL: "Gold & silver, physical and unlisted",
    d.TAX_DEBT: "Debt mutual funds",
}
# income entry kind -> the key in the existing `income` dict
INCOME_KEY = {"dividend": "dividends", "interest": "fd_interest", "p2p_interest": "p2p_interest",
              "maturity_interest": "fd_interest", "gold_bond_interest": "gold_bond_interest"}
EQUITY_EXEMPTION_NOTE = ("Section 112A: the first ₹1,25,000 of long-term gains each financial year is exempt, one pool shared "
                         "across listed shares, equity funds and REIT/InvIT units")


class WhatIfError(ValueError):
    """A what-if sale that cannot be priced; the API maps it (a ValueError) to 400 with this message."""


def rule_for(tax_class: str, sell_date: str, buy_date: str | None = None) -> dict:
    """The holding period (`lt_months`, None = never long-term) and rates for a sale on `sell_date`. `buy_date`
    matters for debt funds and gold/silver ETFs, whose rules changed for units bought from 1-Apr-2023."""
    slab = {"lt_months": None, "st_rate": None, "lt_rate": None, "exempt": False}
    key = tax_class
    if tax_class == d.TAX_DEBT and buy_date and buy_date < rates.SPECIFIED_FROM:
        key = "debt_old"
    if tax_class == d.TAX_LISTED_OTHER and buy_date and buy_date >= rates.SPECIFIED_FROM and sell_date < rates.SPECIFIED_NARROWED:
        return slab
    if key not in rates.CAPITAL_GAINS:
        return slab
    _, months, st, lt = rates.on(rates.CAPITAL_GAINS[key], sell_date)
    return {"lt_months": months, "st_rate": st, "lt_rate": lt, "exempt": tax_class == d.TAX_EQUITY}


def long_term_from(buy_date: str, months: int) -> date:
    """The first day a sale is long-term: the day after the units have been held exactly `months` months
    ("more than 12 months"). A 29 February purchase completes its years on 1 March."""
    b = to_date(buy_date)
    try:
        same_day = b.replace(year=b.year + months // 12)
    except ValueError:
        same_day = date(b.year + months // 12, 3, 1)
    return same_day + timedelta(days=1)


def exemption_for(fy: str) -> float:
    return rates.on(rates.EQUITY_EXEMPTION, d.fy_bounds(fy)[0])[1]


def classify(tax_class: str, buy_date: str, sell_date: str, intraday: bool) -> tuple[str, float | None, bool]:
    """-> (term, rate or None for slab, eligible for equity exemption)"""
    if intraday and tax_class == d.TAX_EQUITY:
        return "Intraday", None, False
    r = rule_for(tax_class, sell_date, buy_date)
    if r["lt_months"] is not None and to_date(sell_date) >= long_term_from(buy_date, r["lt_months"]):
        return "LTCG", r["lt_rate"], r["exempt"]
    return "STCG", r["st_rate"], False


def tax_cost(inst: dict, buy_date: str, qty: float, cost: float, proceeds: float) -> float:
    """The cost tax uses for a long-term equity sale. Shares and equity funds bought by 31 January 2018 count at
    least at that day's price (never above what they sold for)."""
    fmv = _f(inst.get("fmv_2018"))
    return max(cost, min(fmv * qty, proceeds)) if fmv and buy_date <= rates.GRANDFATHER_DAY else cost


def gold_bond(inst: dict) -> bool:
    return (inst.get("category") or "").lower() in (d.CAT_GOLD_BOND, d.CAT_GOLD_BOND_MARKET)


def buyback_as(r: dict) -> str | None:
    """How a buyback on its date is taxed: 'exempt', 'dividend' or 'sale'; None when it isn't one."""
    return rates.on(rates.BUYBACK, r["sell_date"])[1] if r.get("kind") == d.KIND_BUYBACK else None


def realized_lots(portfolio: dict, inst: dict[int, dict], fy: str) -> list[dict]:
    """The FY's realized lots with their term and rate."""
    start, end = d.fy_bounds(fy)
    lots = []
    for r in portfolio["realized_lots"]:
        if not (start <= r["sell_date"] <= end):
            continue
        i = inst.get(r["instrument_id"]) or {}
        tc = i.get("tax_class") or d.default_tax_class(i.get("asset_class", ""), i.get("market"), i.get("category"), i.get("name"))
        term, rate, exempt = classify(tc, r["buy_date"], r["sell_date"], r["intraday"])
        cost, proceeds = r["cost"], r["proceeds"]
        paid = cost
        how = buyback_as(r)
        if how == "exempt":
            continue
        if how == "dividend":
            proceeds = 0.0            # the money is dividend income; what you paid is a capital loss
        if r.get("kind") == d.KIND_REDEMPTION and gold_bond(i) and (
                r["sell_date"] < rates.GOLD_BOND_ORIGINAL_ONLY or (i.get("category") or "").lower() == d.CAT_GOLD_BOND):
            continue                  # a gold bond repaid at maturity is tax-free
        if tc == d.TAX_EQUITY and term == "LTCG":
            cost = tax_cost(i, r["buy_date"], r["qty"], cost, proceeds)
        lots.append({
            "instrument_id": r["instrument_id"], "name": i.get("name"), "asset_class": i.get("asset_class"),
            "tax_class": tc, "buy_date": r["buy_date"], "sell_date": r["sell_date"], "holding_days": r["holding_days"],
            "qty": round(r["qty"], 6), "cost": round(cost, 2), "paid": round(paid, 2), "proceeds": round(proceeds, 2),
            "fmv_2018": _f(i.get("fmv_2018")) or None, "gain": round(proceeds - cost, 2), "term": term, "rate": rate, "exempt_eligible": exempt,
        })
    return lots


def set_off(lots: list[dict], slab_rate: float, pool: list[dict]) -> dict:
    """One year's gains after losses: this year's losses first, then the brought-forward `pool` ([{fy, st, lt}],
    oldest first; what is used is taken out of it in place). Buckets are keyed (group, rate, exempt, slab), group
    being ST, LT or SP (speculative, i.e. intraday)."""
    buckets: dict[tuple, float] = defaultdict(float)
    for l in lots:
        group = "SP" if l["term"] == "Intraday" else "LT" if l["term"] == "LTCG" else "ST"
        rate = l["rate"] if l["rate"] is not None else slab_rate
        buckets[(group, rate, l["exempt_eligible"], l["rate"] is None)] += l["gain"]

    st_loss = -sum(v for k, v in buckets.items() if k[0] == "ST" and v < 0)
    lt_loss = -sum(v for k, v in buckets.items() if k[0] == "LT" and v < 0)
    gains = {k: v for k, v in buckets.items() if v > 0}

    def offset(loss: float, groups: tuple[str, ...]) -> float:
        # highest-rate gains first; within LT, non-exempt before exempt (the exemption shields the rest)
        for k in sorted((k for k in gains if k[0] in groups), key=lambda k: (-k[1], k[2])):
            if loss <= 0:
                break
            used = min(gains[k], loss)
            gains[k] -= used
            loss -= used
        return loss

    lt_left = offset(lt_loss, ("LT",))
    st_left = offset(st_loss, ("ST", "LT"))
    for p in pool:
        p["lt"] = offset(p["lt"], ("LT",))
        p["st"] = offset(p["st"], ("ST", "LT"))
    return {"gains": gains, "buckets": buckets, "st_loss": st_loss, "lt_loss": lt_loss, "st_left": st_left, "lt_left": lt_left}


def losses_before(portfolio: dict, inst: dict[int, dict], fy: str, slab_rate: float) -> list[dict]:
    """Capital losses still unused at the start of `fy`, worked out year by year from the first sale."""
    target = int(fy[2:6])
    years = sorted({int(d.fy_of(r["sell_date"])[2:6]) for r in portfolio["realized_lots"]})
    pool: list[dict] = []
    for y in (y for y in years if y < target):
        pool = [p for p in pool if y - p["fy"] <= CARRY_YEARS]
        net = set_off(realized_lots(portfolio, inst, d.fy_of(f"{y}-04-01")), slab_rate, pool)
        pool.append({"fy": y, "st": net["st_left"], "lt": net["lt_left"]})
    return [p for p in pool if target - p["fy"] <= CARRY_YEARS and p["st"] + p["lt"] > 0.005]


def compute_tax(portfolio: dict, txns: list[dict], instruments: list[dict], fy: str, slab_rate: float,
                today: date | None = None, *, with_opportunities: bool = True, other_income: float | None = None,
                pool: list[dict] | None = None) -> dict:
    """The FY estimate. `other_income` is the owner's income outside this app (salary and so on); it only decides
    the surcharge, which needs the total. `with_opportunities=False` skips the harvesting scan (`opportunities` is then
    None); `what_if_sale` uses it because it only reads the estimate and the exemption. `pool` is `losses_before` for
    this year when the caller already has it."""
    today = today or date.today()
    inst = {i["id"]: i for i in instruments}
    start, end = d.fy_bounds(fy)
    lots = realized_lots(portfolio, inst, fy)
    pool = losses_before(portfolio, inst, fy, slab_rate) if pool is None else [dict(p) for p in pool]
    brought = {"st": sum(p["st"] for p in pool), "lt": sum(p["lt"] for p in pool)}
    net = set_off(lots, slab_rate, pool)
    gains, buckets = net["gains"], net["buckets"]
    st_loss, lt_loss = net["st_loss"], net["lt_loss"]
    left = {k: sum(p[k] for p in pool) + net[f"{k}_left"] for k in ("st", "lt")}
    exemption = exemption_for(fy)
    exempt_gain = sum(v for k, v in gains.items() if k[2])
    exemption_used = min(exemption, exempt_gain)
    remaining_exemption = exemption - exemption_used
    exempt_left = exemption_used
    tax = 0.0
    lines = []
    for k in sorted(gains, key=lambda k: (k[0], -k[1])):
        group, rate, exempt, slab = k
        taxable = gains[k]
        if exempt and exempt_left > 0:
            cut = min(taxable, exempt_left)
            taxable -= cut
            exempt_left -= cut
        if taxable <= 0:
            continue
        tax += taxable * rate
        lines.append({"group": group, "rate": round(rate * 100, 2), "taxable": round(taxable, 2),
                      "tax": round(taxable * rate, 2), "slab": slab})

    summary = defaultdict(float)
    for l in lots:
        cls = {d.TAX_EQUITY: "equity", d.TAX_FOREIGN: "foreign", d.TAX_LISTED_OTHER: "other", d.TAX_DEBT: "debt"}.get(l["tax_class"], "other")
        summary[f"{cls}_{l['term'].lower()}"] += l["gain"]

    # ── income in FY (taxed at slab on the gross; TDS comes off the bill) ──
    income_entries, income_rows, income_totals = income_view(txns, instruments, start, end)
    income = defaultdict(float)
    for e in income_entries:
        income[INCOME_KEY[e["kind"]]] += e["gross"]
    cut_abroad = sum(e["cut_abroad"] for e in income_entries)   # US tax already taken from dividends: the whole dividend is income here, and that tax is set off
    tds_credit = sum(e["tds"] for e in income_entries)
    if income.get("p2p_interest", 0.0) < 0:
        income["p2p_interest"] = 0.0        # P2P fees above the year's interest don't cut the tax on other income
    income_total = sum(income.values())
    income_tax = income_total * slab_rate
    cg_tax = tax
    total_income = (other_income or 0.0) + income_total + sum(l["taxable"] for l in lines) + exemption_used
    sur = rates.surcharge(total_income)
    capped = min(sur, rates.SURCHARGE_GAINS_CAP)
    special = sum(l["tax"] for l in lines if not l["slab"]) + income["dividends"] * slab_rate
    surcharge = special * capped + (cg_tax + income_tax - special) * sur
    foreign_tax = min(cut_abroad, cut_abroad / rates.US_DIVIDEND_TAX * slab_rate * (1 + CESS))   # never more than the tax here
    total_tax = max((cg_tax + income_tax + surcharge) * (1 + CESS) - foreign_tax - tds_credit, 0.0)
    for e in income_entries:
        del e["cut_abroad"]

    # ── the open book today (contract D): skipped with the opportunities, which what_if_sale and plan_sales never read ──
    is_current_fy = start <= today.isoformat() <= end
    unrealised, positions = empty_unrealised(), []
    if with_opportunities:
        lots_today = open_lot_view(portfolio, instruments, today, txns=txns)
        left_today = remaining_exemption if is_current_fy else exemption_left_today(portfolio, inst, slab_rate, today)
        unrealised = unrealised_view(lots_today, slab_rate, left_today)
        positions = position_view(lots_today, inst)

    return {
        "fy": fy, "start": start, "end": end, "slab_rate": round(slab_rate * 100, 2),
        "realized": sorted(lots, key=lambda l: l["sell_date"]),
        "summary": {k: round(v, 2) for k, v in summary.items()},
        "total_realized": round(sum(l["gain"] for l in lots), 2),
        "set_off": {"st_loss": round(st_loss, 2), "lt_loss": round(lt_loss, 2),
                    "brought_forward_st": round(brought["st"], 2), "brought_forward_lt": round(brought["lt"], 2),
                    "carry_forward_st": round(left["st"], 2), "carry_forward_lt": round(left["lt"], 2)},
        "equity_exemption": {"limit": exemption, "used": round(exemption_used, 2), "remaining": round(remaining_exemption, 2)},
        "tax_lines": lines,
        "income": {k: round(v, 2) for k, v in income.items()}, "income_total": round(income_total, 2),
        # Phase 4 (contract D): the open book's gains, one row per (holding, term), and income by payer with TDS.
        "unrealised": unrealised, "positions": positions,
        "income_entries": income_entries, "income_rows": income_rows, "income_totals": income_totals,
        "estimate": {"capital_gains_tax": round(cg_tax, 2), "income_tax": round(income_tax, 2),
                     "surcharge": round(surcharge, 2), "surcharge_rate": round(sur * 100, 2),
                     "cess": round((cg_tax + income_tax + surcharge) * CESS, 2),
                     **({"foreign_tax": round(foreign_tax, 2)} if foreign_tax else {}), "tds_credit": round(tds_credit, 2),
                     "total": round(total_tax, 2)},
        "opportunities": harvesting(portfolio, instruments, remaining_exemption, slab_rate, today,
                                    taxed_gain={g: sum(l["taxable"] for l in lines if l["group"] == g) for g in ("ST", "LT")},
                                    is_current_fy=is_current_fy) if with_opportunities else None,
    }


def exemption_left_today(portfolio: dict, inst: dict[int, dict], slab_rate: float, today: date) -> float:
    """What is left of the current FY's s.112A exemption after this year's booked long-term equity gains, for a
    past FY's `unrealised` block (a sale today lands in today's FY, not the one being viewed)."""
    fy = d.fy_of(today.isoformat())
    pool = losses_before(portfolio, inst, fy, slab_rate)
    net = set_off(realized_lots(portfolio, inst, fy), slab_rate, pool)
    return max(exemption_for(fy) - sum(v for k, v in net["gains"].items() if k[2]), 0.0)


def unrealised_view(lots: list[dict], slab_rate: float, exemption_left: float) -> dict:
    """Contract D `unrealised` from `open_lot_view` rows: gains by term, and the tax if everything were sold today.

    `tax_if_sold` nets gains and losses the way `set_off` does (a loss cancels gains in its own bucket first, a
    short-term loss any gain, a long-term loss long-term gains), applies `exemption_left` once to long-term equity,
    and adds the 4% cess. Slab-rated gains (debt funds, foreign short-term) are left out of it and reported as
    `slab_base`. Lots of unknown term (opening balances) are counted but not taxed."""
    out = empty_unrealised()
    for l in lots:
        out["gain"] += l["gain"]
        key = {"LTCG": "lt", "STCG": "st"}.get(l["term"], "unknown")
        out[f"{key}_gain"] += l["gain"]
        out[f"{key}_lots"] += 1
    known = [{"term": l["term"], "rate": l["lt_rate"] if l["term"] == "LTCG" else l["st_rate"],
              "exempt_eligible": l["tax_class"] == d.TAX_EQUITY and l["term"] == "LTCG", "gain": l["gain"]}
             for l in lots if l["term"] in ("LTCG", "STCG")]
    gains = set_off(known, slab_rate, [])["gains"]
    exempt_gain = sum(v for k, v in gains.items() if k[2])
    used = min(max(exemption_left, 0.0), exempt_gain)
    left = used
    tax = slab_base = 0.0
    for k in sorted(gains, key=lambda k: (k[0], -k[1])):
        _, rate, exempt, slab = k
        taxable = gains[k]
        if exempt and left > 0:
            cut = min(taxable, left)
            taxable -= cut
            left -= cut
        if taxable <= 0:
            continue
        if slab:
            slab_base += taxable
        else:
            tax += taxable * rate
    out.update(tax_if_sold=tax * (1 + CESS), slab_base=slab_base, exemption_used=used)
    return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in out.items()}


def position_view(lots: list[dict], inst: dict[int, dict]) -> list[dict]:
    """Contract D `positions`: one row per (holding, term) from `open_lot_view` rows, sorted by gain. A row's `tax`
    is on its own net gain at its rate plus cess, with no share of the s.112A exemption and no set-off against other
    holdings (so rows do not add up to `unrealised.tax_if_sold`); None when the gain is slab-rated or the term unknown."""
    rows: dict[tuple, dict] = {}
    for l in lots:
        i = inst.get(l["instrument_id"]) or {}
        tc = l["tax_class"]
        r = rows.setdefault((l["instrument_id"], l["term"]), {
            "instrument_id": l["instrument_id"], "name": l["name"], "asset_class": i.get("asset_class"),
            "tax_class": tc, "class_label": CLASS_LABEL.get(tc, tc), "term": TERM_LABEL[l["term"]],
            "deemed_short": False, "bought_from": l["date"], "bought_to": l["date"], "purchases": 0,
            "qty": 0.0, "cost": 0.0, "value": 0.0, "gain": 0.0, "gain_pct": None,
            "rate": (l["lt_rate"] if l["term"] == "LTCG" else l["st_rate"]) if l["term"] != "UNKNOWN" else None,
            "tax": None, "lots": [],
        })
        r["deemed_short"] = r["deemed_short"] or (tc == d.TAX_DEBT and l["date"] >= rates.SPECIFIED_FROM)
        r["bought_from"] = min(r["bought_from"], l["date"])
        r["bought_to"] = max(r["bought_to"], l["date"])
        r["purchases"] += 1
        for k in ("qty", "cost", "value", "gain"):
            r[k] += l[k]
        r["lots"].append({"date": l["date"], "qty": l["qty"], "cost": l["cost"], "value": l["value"], "gain": l["gain"],
                          "held_days": l["held_days"], "term": TERM_LABEL[l["term"]], "lt_on": l["lt_on"],
                          "days_to_lt": l["days_to_lt"], "locked_until": l["locked_until"]})
    out = []
    for r in rows.values():
        r["qty"], r["cost"], r["value"], r["gain"] = round(r["qty"], 6), round(r["cost"], 2), round(r["value"], 2), round(r["gain"], 2)
        r["gain_pct"] = round(r["gain"] / r["cost"] * 100, 2) if r["cost"] > EPS else None
        if r["rate"] is not None:
            r["tax"] = round(r["gain"] * r["rate"] * (1 + CESS), 2) if r["gain"] > 0 else 0.0
        out.append(r)
    return sorted(out, key=lambda r: -r["gain"])


def income_view(txns: list[dict], instruments: list[dict], start: str, end: str) -> tuple[list[dict], list[dict], dict]:
    """Contract D income for the FY between `start` and `end`: (income_entries, income_rows, income_totals).

    `net` is what reached the bank (the entry's amount; for a repayment or maturity, amount − principal), `gross` is
    net + TDS (+ the US tax withheld on a foreign dividend, which `fees` carries). Each entry also carries `cut_abroad`
    (that US tax) for the caller to set off; `compute_tax` strips it before returning."""
    inst = {i["id"]: i for i in instruments}
    entries = []
    for t in with_principal(instruments, txns):
        ds = str(t["date"])[:10]
        if not (start <= ds <= end):
            continue
        i = inst.get(t["instrument_id"]) or {}
        amount, tds, abroad = _f(t["amount"]), _f(t.get("tds")), 0.0
        if t["type"] == d.DIVIDEND:
            kind, net, abroad, source = "dividend", amount, _f(t.get("fees")), "Dividend entry"
        elif t["type"] == d.SELL and buyback_as({"kind": t.get("kind"), "sell_date": ds}) == "dividend":
            kind, net, source = "dividend", amount, "Buyback taxed as a dividend"
        elif t["type"] == d.INTEREST and i.get("asset_class") == d.COMMODITY:
            kind, net, source = "gold_bond_interest", amount, "Gold bond interest entry"
        elif t["type"] == d.REPAYMENT:
            kind, net, source = "p2p_interest", amount - _f(t["principal"]), "Repayment less principal"
        elif t["type"] == d.INTEREST:
            kind, net, source = "interest", amount, "Interest entry"
        elif t["type"] == d.MATURITY:
            kind, net, source = "maturity_interest", amount - _f(t["principal"]), "Maturity less principal"
        else:
            continue
        entries.append({"txn_id": t.get("id"), "instrument_id": t["instrument_id"], "name": i.get("name"),
                        "asset_class": i.get("asset_class"), "date": ds, "kind": kind, "gross": round(net + tds + abroad, 2),
                        "tds": round(tds, 2), "net": round(net, 2), "source": source, "cut_abroad": abroad})
    entries.sort(key=lambda e: (e["date"], e["txn_id"] or 0))

    rows: dict[int, dict] = {}
    sources: dict[int, list[str]] = defaultdict(list)
    for e in entries:
        r = rows.setdefault(e["instrument_id"], {"instrument_id": e["instrument_id"], "name": e["name"], "asset_class": e["asset_class"],
                                                 "entries": 0, "dividends": 0.0, "interest": 0.0, "gross": 0.0, "tds": 0.0, "net": 0.0, "source": ""})
        r["entries"] += 1
        r["dividends" if e["kind"] == "dividend" else "interest"] += e["gross"]
        for k in ("gross", "tds", "net"):
            r[k] += e[k]
        if e["source"] not in sources[e["instrument_id"]]:
            sources[e["instrument_id"]].append(e["source"])
    out_rows = []
    for iid, r in rows.items():
        out_rows.append({**r, **{k: round(r[k], 2) for k in ("dividends", "interest", "gross", "tds", "net")},
                         "source": ", ".join(sources[iid])})
    out_rows.sort(key=lambda r: -r["gross"])
    totals = {**_add([{k: r[k] for k in ("dividends", "interest", "gross", "tds", "net")} for r in out_rows]),
              "entries": len(entries), "payers": len(out_rows)}
    return entries, out_rows, {**empty_income_totals(), **totals}


def _add(dicts: list[dict]) -> dict:
    keys = [k for x in dicts for k in x]
    return {k: round(sum(x.get(k) or 0.0 for x in dicts), 2) for k in dict.fromkeys(keys)}


UNREALISED_NOTE = "What the tax would be if everything were sold today at today's rates: a liquidation estimate, not a bill."


def empty_unrealised() -> dict:
    """Contract D `unrealised` with nothing open."""
    return {"gain": 0.0, "lt_gain": 0.0, "lt_lots": 0, "st_gain": 0.0, "st_lots": 0, "unknown_gain": 0.0, "unknown_lots": 0,
            "tax_if_sold": 0.0, "slab_base": 0.0, "exemption_used": 0.0, "note": UNREALISED_NOTE}


def empty_income_totals() -> dict:
    """Contract D `income_totals` with no income."""
    return {"dividends": 0.0, "interest": 0.0, "gross": 0.0, "tds": 0.0, "net": 0.0, "entries": 0, "payers": 0}


def _add_unrealised(parts: list[dict]) -> dict:
    """Family merge of `unrealised`: sums where numeric, the note from the first."""
    out = _add([{k: v for k, v in p.items() if k != "note"} for p in parts])
    for k in ("lt_lots", "st_lots", "unknown_lots"):
        out[k] = int(out.get(k, 0))
    return {**empty_unrealised(), **out, "note": parts[0].get("note", UNREALISED_NOTE)}


def _add_income_totals(parts: list[dict]) -> dict:
    out = _add(parts)
    for k in ("entries", "payers"):
        out[k] = int(out.get(k, 0))
    return {**empty_income_totals(), **out}


MANDATE_NOTE = ("Tax reads a scheme's mandate, not its risk: an arbitrage fund is taxed as equity because it is fully hedged "
                "equity; balanced-advantage and equity-savings funds likewise.")


RATE_CARD_ROWS = (
    # key, rates.CAPITAL_GAINS key (None = always slab), asset, note, exemption
    ("equity", "equity", "Listed shares, equity funds & ETFs",
     "Also arbitrage funds and REIT/InvIT units; STT is paid on the exchange.", EQUITY_EXEMPTION_NOTE),
    ("foreign_equity", "foreign_equity", "Non-equity funds & foreign shares",
     "India-listed international, multi-asset and fund-of-funds schemes, and shares listed abroad. Short-term gains at your slab.", None),
    ("listed_other", "listed_other", "Listed bonds, NCDs & sovereign gold bonds",
     "Also gold and silver ETFs. A gold bond held to maturity is repaid tax-free. Short-term gains at your slab.", None),
    ("physical", "physical", "Gold & silver, physical and unlisted",
     "Metal, coins and jewellery, and units that are not listed. Short-term gains at your slab.", None),
    ("debt_old", "debt_old", "Debt funds bought before 1 April 2023",
     "Short-term gains at your slab; indexation is not modelled.", None),
    ("debt_new", None, "Debt funds bought on or after 1 April 2023",
     "Always taxed at your slab, however long the units are held.", None),
)


def rate_card(today: date) -> dict:
    """Contract D RateCard: today's capital-gains rules by tax class, rates as fractions (None = your slab)."""
    rows = []
    for key, cg, asset, note, exemption in RATE_CARD_ROWS:
        months, st, lt = (None, None, None) if cg is None else rates.on(rates.CAPITAL_GAINS[cg], today.isoformat())[1:]
        rows.append({"key": key, "asset": asset, "note": note, "lt_after_months": months,
                     "ltcg_rate": lt, "stcg_rate": st, "exemption": exemption})
    return {"as_of": today.isoformat(), "rows": rows, "mandate_note": MANDATE_NOTE}


def family_tax(parts: list[tuple[str, dict]]) -> dict:
    """Several people's tax side by side. Each person has their own slab, tax-free limit and losses, so every figure
    here is a sum of figures worked out for one person. `people` keeps what each one owes and has left."""
    taxes = [t for _, t in parts]
    first = taxes[0]
    lines: dict[tuple, dict] = {}
    for t in taxes:
        for l in t["tax_lines"]:
            k = (l["group"], l["rate"], l["slab"])
            lines[k] = {**l, "taxable": round(lines[k]["taxable"] + l["taxable"], 2), "tax": round(lines[k]["tax"] + l["tax"], 2)} if k in lines else dict(l)
    ops = [t["opportunities"] for t in taxes if t["opportunities"]]
    opportunities = None
    if ops:
        lt, plans = [o["ltcg_harvest"] for o in ops], [o["harvest_plan"] for o in ops]
        opportunities = {
            "loss_harvest": sorted((r for o in ops for r in o["loss_harvest"]), key=lambda e: -(e["st_loss"] + e["lt_loss"])),
            **_add([{k: o[k] for k in ("loss_harvest_total", "loss_harvest_offsettable")} for o in ops]),
            "ltcg_harvest": {**_add([{k: v for k, v in x.items() if k != "lots"} for x in lt]), "lots": sorted((l for x in lt for l in x["lots"]), key=lambda l: -l["gain"])[:20]},
            "upcoming_long_term": sorted((r for o in ops for r in o["upcoming_long_term"]), key=lambda l: l["days_to_lt"])[:20],
            "open_lots": [l for o in ops for l in o["open_lots"]],
            "harvest_plan": {**plans[0], "rows": [r for p in plans for r in p["rows"]], **_add([{k: p[k] for k in ("total_gain", "future_tax_saved")} for p in plans])},
        }
    slabs = {t["slab_rate"] for t in taxes}
    return {
        "fy": first["fy"], "start": first["start"], "end": first["end"], "slab_rate": slabs.pop() if len(slabs) == 1 else None,
        "realized": sorted((l for t in taxes for l in t["realized"]), key=lambda l: l["sell_date"]),
        "summary": _add([t["summary"] for t in taxes]), "total_realized": round(sum(t["total_realized"] for t in taxes), 2),
        "set_off": _add([t["set_off"] for t in taxes]), "equity_exemption": _add([t["equity_exemption"] for t in taxes]),
        "tax_lines": sorted(lines.values(), key=lambda l: (l["group"], -l["rate"])),
        "income": _add([t["income"] for t in taxes]), "income_total": round(sum(t["income_total"] for t in taxes), 2),
        "unrealised": _add_unrealised([t["unrealised"] for t in taxes]),
        "positions": sorted((p for t in taxes for p in t["positions"]), key=lambda p: -p["gain"]),
        "income_entries": sorted((e for t in taxes for e in t["income_entries"]), key=lambda e: e["date"]),
        "income_rows": sorted((r for t in taxes for r in t["income_rows"]), key=lambda r: -r["gross"]),
        "income_totals": _add_income_totals([t["income_totals"] for t in taxes]),
        "estimate": {**_add([{k: v for k, v in t["estimate"].items() if k != "surcharge_rate"} for t in taxes]),
                     "surcharge_rate": max(t["estimate"]["surcharge_rate"] for t in taxes)},
        "opportunities": opportunities,
        "people": [{"owner": o, "total": t["estimate"]["total"], "exempt_left": t["equity_exemption"]["remaining"]} for o, t in parts],
    }


def open_lot_view(portfolio: dict, instruments: list[dict], today: date, txns: list[dict] | None = None) -> list[dict]:
    """Per open lot: market value at the current price, gain, term today and date it turns long-term. `txns` (Phase 4,
    contract B): with the transactions, a lot whose buy entry's notes start with 'Opening balance' gets term 'UNKNOWN'
    (lt_on None, days_to_lt 0, gain at plain cost), because its purchase date is the import's, not the real one.
    Without `txns` every lot is dated as recorded (what harvesting and sale planning use)."""
    inst = {i["id"]: i for i in instruments}
    fx = portfolio.get("usd_inr") or 0.0
    by_inst: dict[int, list[dict]] = defaultdict(list)
    for t in txns or []:
        by_inst[t["instrument_id"]].append(t)
    out = []
    for p in portfolio["positions"]:
        if p["asset_class"] not in d.TRADABLE or not p.get("is_open") or not p.get("has_price"):
            continue
        i = inst[p["id"]]
        mult = fx if p.get("currency") == "USD" else 1.0
        tc = i.get("tax_class") or d.TAX_EQUITY
        opening = _opening_flags(p, by_inst[p["id"]]) if txns is not None else [False] * len(p["open_lots"])
        for lot, unknown in zip(p["open_lots"], opening):
            r = rule_for(tc, today.isoformat(), lot["date"])
            value = lot["qty"] * p["price"] * mult
            held = (today - to_date(lot["date"])).days
            lt_on = long_term_from(lot["date"], r["lt_months"]) if r["lt_months"] is not None and not unknown else None
            long_term = bool(lt_on and today >= lt_on)
            gain = value - (tax_cost(i, lot["date"], lot["qty"], lot["cost"], value) if long_term and tc == d.TAX_EQUITY else lot["cost"])
            out.append({
                "instrument_id": p["id"], "name": p["name"], "tax_class": tc, "date": lot["date"], "qty": lot["qty"],
                "cost": lot["cost"], "value": round(value, 2), "gain": round(gain, 2), "held_days": held,
                "term": "UNKNOWN" if unknown else "LTCG" if long_term else "STCG", "lt_on": lt_on.isoformat() if lt_on else None,
                "days_to_lt": (lt_on - today).days if lt_on and today < lt_on else 0,
                "st_rate": r["st_rate"], "lt_rate": r["lt_rate"],
                "locked_until": (_elss_unlock(lot["date"]).isoformat()
                                 if (i.get("category") or "").upper() == "ELSS" else None),
            })
    return out


def _opening_flags(p: dict, ts: list[dict]) -> list[bool]:
    """For each of a position's `open_lots` (in FIFO order): whether its buy entry is an opening balance. The lots are
    rebuilt with `run_fifo`, whose Lot carries the buy's txn_id; they line up one-to-one with `open_lots` (same
    transactions, same order), with a date-and-quantity match as the fallback."""
    is_opening = {t.get("id"): str(t.get("notes") or "").startswith(OPENING_NOTES) for t in ts}
    lots, _, _ = run_fifo(p["id"], ts)
    flags = [bool(is_opening.get(l.txn_id)) for l in lots]
    if len(lots) == len(p["open_lots"]):
        return flags
    return [any(f and l.date == o["date"] and abs(l.qty - o["qty"]) < 1e-6 for l, f in zip(lots, flags))
            for o in p["open_lots"]]


def harvesting(portfolio: dict, instruments: list[dict], remaining_exemption: float, slab_rate: float,
               today: date, taxed_gain: dict[str, float], is_current_fy: bool) -> dict:
    """`taxed_gain` {ST, LT}: this year's gains still being taxed, after losses and the tax-free limit."""
    lots = open_lot_view(portfolio, instruments, today)
    sellable = [l for l in lots if not l["locked_until"] or l["locked_until"] <= today.isoformat()]

    # Loss harvesting: book losses to offset realized gains this year
    loss_by_inst: dict[int, dict] = {}
    for l in sellable:
        if l["gain"] >= 0:
            continue
        e = loss_by_inst.setdefault(l["instrument_id"], {"instrument_id": l["instrument_id"], "name": l["name"],
                                                          "st_loss": 0.0, "lt_loss": 0.0, "qty": 0.0})
        e["st_loss" if l["term"] == "STCG" else "lt_loss"] += -l["gain"]
        e["qty"] += l["qty"]
    loss_list = sorted(loss_by_inst.values(), key=lambda e: -(e["st_loss"] + e["lt_loss"]))
    for e in loss_list:
        e["st_loss"], e["lt_loss"], e["qty"] = round(e["st_loss"], 2), round(e["lt_loss"], 2), round(e["qty"], 6)
    total_loss = sum(e["st_loss"] + e["lt_loss"] for e in loss_list)
    # a long-term loss can only cancel long-term gains; a short-term loss cancels either
    by_lt = min(sum(e["lt_loss"] for e in loss_list), taxed_gain["LT"])
    offsettable = by_lt + min(sum(e["st_loss"] for e in loss_list), taxed_gain["ST"] + taxed_gain["LT"] - by_lt)

    # LTCG harvesting: realise long-term equity gains inside the tax-free limit and rebuy
    lt_equity = [l for l in sellable if l["tax_class"] == d.TAX_EQUITY and l["term"] == "LTCG" and l["gain"] > 0]
    lt_equity_gain = sum(l["gain"] for l in lt_equity)
    # G11 (wave-3 review): only the current FY gets a plan, and in it the bookable amount IS the plan's total
    # (FIFO, whole shares, ₹1,000 below the exemption), so the Tax page, the insight, the action and the plan
    # behind "See the harvest plan" all show one figure. A past FY's exemption can no longer be used.
    plan = (harvest_plan(portfolio, instruments, remaining_exemption, today, lots=lots)
            if is_current_fy else _empty_harvest_plan())
    harvestable = plan["total_gain"] if is_current_fy else 0.0

    # Lots about to turn long-term: waiting avoids the short-term rate
    upcoming = []
    for l in lots:
        if l["gain"] > 0 and 0 < l["days_to_lt"] <= 90:
            st = l["st_rate"] if l["st_rate"] is not None else slab_rate
            # once long-term, share gains inside this year's tax-free limit pay nothing
            later = max(l["gain"] - remaining_exemption, 0.0) if l["tax_class"] == d.TAX_EQUITY else l["gain"]
            saving = (l["gain"] * st - later * (l["lt_rate"] or 0)) * (1 + CESS)
            if saving > 0:
                upcoming.append({**l, "tax_saving": round(saving, 2)})
    upcoming.sort(key=lambda l: l["days_to_lt"])

    return {
        "loss_harvest": loss_list, "loss_harvest_total": round(total_loss, 2),
        "loss_harvest_offsettable": round(offsettable, 2),
        "ltcg_harvest": {"unrealized_lt_equity_gain": round(lt_equity_gain, 2), "remaining_exemption": round(remaining_exemption, 2),
                         "suggested_booking": round(harvestable, 2), "future_tax_saved": plan["future_tax_saved"],
                         "lots": sorted(lt_equity, key=lambda l: -l["gain"])[:20]},
        "upcoming_long_term": upcoming[:20],
        "open_lots": lots,
        "harvest_plan": plan,
    }


# ── Harvest plan (§6.9, G11) ──

def _elss_unlock(buy_date: str) -> date:
    """ELSS units unlock three years after purchase; a 29 February purchase unlocks on 1 March
    (portfolio.elss_unlock, shared with the holding's `elss` block)."""
    return elss_unlock(buy_date)


def _empty_harvest_plan() -> dict:
    return {"rows": [], "total_gain": 0.0, "future_tax_saved": 0.0, "note": f"{REBUY_NOTE} {CHARGES_NOTE}"}


def _floor_qty(qty: float, whole_units: bool) -> float:
    """Round a partial quantity down: whole shares for stocks, 0.001 units for funds and ETFs."""
    q = math.floor(qty + 1e-9) if whole_units else math.floor(qty * 1000 + 1e-6) / 1000
    return max(float(q), 0.0)


def harvest_plan(port: dict, instruments: list[dict], remaining_exemption: float, today: date,
                 *, lots: list[dict] | None = None) -> dict:
    """Which long-term equity lots to sell (and rebuy) to use this year's LTCG exemption.

    Lots qualify when they are long-term, `tax_class == equity`, in gain and not ELSS-locked. They are
    taken best gain/value first: whole lots, then one partial lot, until the cumulative gain reaches
    `remaining_exemption − ₹1,000` (A12 keeps the plan below the action's closing floor).

    A sale is matched FIFO, so within one holding only the oldest lots can be sold. Each holding offers
    its open lots oldest first and stops at the first one that does not qualify; the greedy pick runs over
    the holdings' next lots. A partial stock lot is rounded down to whole shares, a fund to 0.001 units.

    -> {rows: [{instrument_id, name, qty, proceeds, gain, lots: [{date, qty, cost, proceeds, gain,
       partial}]}], total_gain, future_tax_saved (12.5%, before cess — G11), note}
    """
    plan = _empty_harvest_plan()
    target = _f(remaining_exemption) - HARVEST_BUFFER
    if target <= 0:
        return plan
    inst = {i["id"]: i for i in instruments}
    today_s = today.isoformat()
    lots = lots if lots is not None else open_lot_view(port, instruments, today)

    def qualifies(l: dict) -> bool:
        return (l["tax_class"] == d.TAX_EQUITY and l["term"] == "LTCG" and l["gain"] > 0 and l["value"] > 0
                and not (l["locked_until"] and l["locked_until"] > today_s))

    queues: dict[int, list[dict]] = {}
    for l in lots:  # open_lot_view keeps each holding's lots in FIFO order
        q = queues.setdefault(l["instrument_id"], [])
        if q and q[-1] is None:
            continue
        q.append(l if qualifies(l) else None)  # None closes the FIFO prefix
    queues = {k: [l for l in v if l is not None] for k, v in queues.items()}
    queues = {k: v for k, v in queues.items() if v}

    rows: dict[int, dict] = {}
    cum = 0.0
    while queues and cum < target - 0.005:
        iid = max(queues, key=lambda k: (queues[k][0]["gain"] / queues[k][0]["value"], -k))
        l = queues[iid].pop(0)
        if not queues[iid]:
            del queues[iid]
        partial = cum + l["gain"] > target
        if partial:
            whole_units = (inst.get(iid) or {}).get("asset_class") == d.EQUITY
            qty = _floor_qty(l["qty"] * (target - cum) / l["gain"], whole_units)
            if qty <= EPS:
                break
            frac = qty / l["qty"]
        else:
            qty, frac = l["qty"], 1.0
        gain, value, cost = l["gain"] * frac, l["value"] * frac, l["cost"] * frac
        row = rows.setdefault(iid, {"instrument_id": iid, "name": l["name"], "qty": 0.0, "proceeds": 0.0,
                                    "gain": 0.0, "lots": []})
        row["qty"] += qty
        row["proceeds"] += value
        row["gain"] += gain
        row["lots"].append({"date": l["date"], "qty": round(qty, 6), "cost": round(cost, 2),
                            "proceeds": round(value, 2), "gain": round(gain, 2), "partial": partial})
        cum += gain
        if partial:
            break  # one partial lot, then stop

    out = []
    for r in rows.values():
        out.append({**r, "qty": round(r["qty"], 6), "proceeds": round(r["proceeds"], 2), "gain": round(r["gain"], 2)})
    total = round(sum(r["gain"] for r in out), 2)
    plan.update(rows=out, total_gain=total, future_tax_saved=round(total * HARVEST_LT_RATE, 2))
    return plan


# ── What if I sell (§6.9, G11) ──

def _tax_class_of(i: dict) -> str:
    return i.get("tax_class") or d.default_tax_class(i.get("asset_class", ""), i.get("market"), i.get("category"),
                                                     i.get("name"))


def _parse_day(v, label: str) -> date:
    if isinstance(v, date):
        return v
    try:
        return to_date(v)
    except (TypeError, ValueError):
        raise WhatIfError(f"{label} must be a date (YYYY-MM-DD).") from None


def _units(q: float) -> str:
    return f"{round(q, 6):g}"


def what_if_sale(port: dict, txns: list[dict], instruments: list[dict], instrument_id: int, qty: float,
                 price: float | None = None, sell_date=None, slab_rate: float = 0.30, *,
                 today: date | None = None, shared: dict | None = None) -> dict:
    """The tax on selling `qty` units of one holding on `sell_date` (default today) at `price`.

    `price` defaults to the holding's last price (D16) and is in the holding's currency; a USD sale is
    converted at `port['usd_inr']`. The sale's lots come from `run_fifo` on the holding's transactions plus
    one synthetic SELL, so same-day buys match as intraday exactly as the ledger does. The tax is
    compute_tax(with those lots) − compute_tax(without) for fy_of(sell_date), cess included.

    `wait` is set when a consumed short-term lot turns long-term within 90 days and selling on the latest
    such date (same price) would cost less: {date, days, tax_then, saving}.

    `shared` is a dict kept between calls on the same book and slab, so the tax without the sale is worked out once.

    Raises WhatIfError (a ValueError) for: no such holding in scope, a class that is not tradable, qty ≤ 0
    or above the open quantity, ELSS units still locked on sell_date, no price, and a sell_date before
    today or more than 365 days ahead.
    """
    today = today or (to_date(port["as_of"]) if port.get("as_of") else date.today())
    pos = next((p for p in port.get("positions") or [] if p.get("id") == instrument_id), None)
    i = next((x for x in instruments if x.get("id") == instrument_id), None)
    if pos is None or i is None:
        raise WhatIfError("No such holding in this portfolio.")
    if pos.get("asset_class") not in d.TRADABLE:
        raise WhatIfError(f"{pos.get('name')} is not a tradable holding; only stocks, funds and ETFs can be sold here.")

    sell = _parse_day(sell_date, "sell_date") if sell_date is not None else today
    if sell < today:
        raise WhatIfError("The sale date cannot be in the past.")
    if (sell - today).days > MAX_AHEAD_DAYS:
        raise WhatIfError(f"The sale date can be at most {MAX_AHEAD_DAYS} days ahead.")

    try:
        qty = float(qty)
    except (TypeError, ValueError):
        raise WhatIfError("Quantity must be a number.") from None
    if not math.isfinite(qty) or qty <= 0:
        raise WhatIfError("Quantity must be more than 0.")

    sell_s = sell.isoformat()
    ts = [t for t in txns if t.get("instrument_id") == instrument_id and str(t["date"])[:10] <= sell_s]
    open_lots, base_realized, _ = run_fifo(instrument_id, ts)
    held = sum(l.qty for l in open_lots)
    if qty > held + 1e-6:
        raise WhatIfError(f"You hold only {_units(held)} units.")
    qty = min(qty, held)

    elss = (i.get("category") or "").upper() == "ELSS"
    if elss:
        free = sum(l.qty for l in open_lots if _elss_unlock(l.date) <= sell)
        locked = [_elss_unlock(l.date) for l in open_lots if _elss_unlock(l.date) > sell]
        if qty > free + 1e-6:
            nxt = min(locked).isoformat() if locked else None
            raise WhatIfError(f"Only {_units(free)} units are out of the ELSS lock-in on {sell_s}; "
                              f"the next units unlock on {nxt}.")

    usd = (pos.get("currency") or i.get("currency")) == "USD"
    fx = _f(port.get("usd_inr"))
    if price is None:
        if not pos.get("has_price") or not pos.get("price"):
            raise WhatIfError(f"{pos.get('name')} has no price yet; enter a sale price.")
        price = _f(pos["price"])
    else:
        try:
            price = float(price)
        except (TypeError, ValueError):
            raise WhatIfError("Price must be a number.") from None
        if not math.isfinite(price) or price <= 0:
            raise WhatIfError("Price must be more than 0.")
    if usd and fx <= 0:
        raise WhatIfError("No USD/INR rate is available to convert this sale.")

    res = _price_sale(port, txns, instruments, i, ts, len(base_realized), qty, price, usd, fx, sell, slab_rate, today, shared)
    if elss and any(_elss_unlock(l["date"]) > sell for l in res["lots"]):  # a same-day ELSS buy matched first
        raise WhatIfError(f"Units bought on {sell_s} are still in the ELSS lock-in; the sale would sell them first.")

    # Wait hint: the latest date within 90 days on which a consumed short-term lot turns long-term
    soon = [to_date(l["lt_on"]) for l in res["lots"] if l["term"] == "STCG" and l["lt_on"]
            and 0 < (to_date(l["lt_on"]) - sell).days <= WAIT_WINDOW_DAYS]
    wait = None
    if soon:
        then = max(soon)
        ts_then = [t for t in txns if t.get("instrument_id") == instrument_id and str(t["date"])[:10] <= then.isoformat()]
        _, base_then, _ = run_fifo(instrument_id, ts_then)
        later = _price_sale(port, txns, instruments, i, ts_then, len(base_then), qty, price, usd, fx, then,
                            slab_rate, today, shared)
        saving = res["tax_now"] - later["tax_now"]
        if saving > 0.005:
            wait = {"date": then.isoformat(), "days": (then - sell).days, "tax_then": later["tax_now"],
                    "saving": round(saving, 2)}

    gain = res["gain"]
    slab_txt = f"{round(slab_rate * 100, 2):g}"
    out = {
        "instrument_id": instrument_id, "name": pos.get("name"), "qty": round(qty, 6), "price": price,
        "currency": "USD" if usd else "INR", "sell_date": sell_s, "fy": res["fy"],
        "proceeds": res["proceeds"], "cost": res["cost"], "gain": gain, "lots": res["lots"],
        "st_gain": res["st_gain"], "lt_gain": res["lt_gain"],
        "exemption_used": res["exemption_used"], "exemption_left": res["exemption_left"],
        "tax_now": res["tax_now"], "net_cash": round(res["proceeds"] - res["tax_now"], 2),
        "effective_pct": round(res["tax_now"] / gain * 100, 2) if gain > 0 else None,
        "wait": wait,
        "note": (f"Estimate at your {slab_txt}% slab incl. 4% cess; surcharge, carry-forward and exit loads "
                 f"not modelled. {CHARGES_NOTE}"),
    }
    if usd:
        out["amount_fc"] = round(qty * price, 2)
        out["usd_inr"] = fx
    return out


def _price_sale(port: dict, txns: list[dict], instruments: list[dict], i: dict, ts: list[dict], n_base: int,
                qty: float, price: float, usd: bool, fx: float, sell: date, slab_rate: float, today: date,
                shared: dict | None = None) -> dict:
    """One synthetic SELL through run_fifo, then the compute_tax difference for fy_of(sell)."""
    iid, sell_s = i["id"], sell.isoformat()
    amount_fc = qty * price if usd else None
    proceeds = qty * price * (fx if usd else 1.0)
    synthetic = {"id": 10 ** 15, "instrument_id": iid, "date": sell_s, "type": d.SELL, "quantity": qty,
                 "amount": proceeds, "amount_fc": amount_fc}
    _, realized, _ = run_fifo(iid, ts + [synthetic])
    new: list[RealizedLot] = realized[n_base:]  # the synthetic sell sorts last, so its lots come last

    tc = _tax_class_of(i)
    lots, st_gain, lt_gain = [], 0.0, 0.0
    for r in new:
        term, rate, _ = classify(tc, r.buy_date, r.sell_date, r.intraday)
        rule = rule_for(tc, sell_s, r.buy_date)
        lt_on = long_term_from(r.buy_date, rule["lt_months"]).isoformat() \
            if rule["lt_months"] is not None and not r.intraday else None
        if term == "LTCG":
            lt_gain += r.gain
        else:
            st_gain += r.gain
        lots.append({"date": r.buy_date, "qty": round(r.qty, 6), "cost": round(r.cost, 2),
                     "proceeds": round(r.proceeds, 2), "gain": round(r.gain, 2), "term": term,
                     "rate_pct": round(rate * 100, 2) if rate is not None else None, "lt_on": lt_on})

    fy = d.fy_of(sell_s)
    hypo = [dict(asdict(r), gain=r.gain, holding_days=r.holding_days) for r in new]
    shared = {} if shared is None else shared
    if fy not in shared:
        pool = losses_before(port, {x["id"]: x for x in instruments}, fy, slab_rate)      # earlier years: the sale can't change them
        shared[fy] = pool, compute_tax(port, txns, instruments, fy, slab_rate, today=today, with_opportunities=False, pool=pool)
    pool, before = shared[fy]
    after = compute_tax({**port, "realized_lots": list(port.get("realized_lots") or []) + hypo}, txns, instruments,
                        fy, slab_rate, today=today, with_opportunities=False, pool=pool)
    cost = sum(r.cost for r in new)
    return {
        "fy": fy, "proceeds": round(proceeds, 2), "cost": round(cost, 2), "gain": round(proceeds - cost, 2),
        "lots": lots, "st_gain": round(st_gain, 2), "lt_gain": round(lt_gain, 2),
        "exemption_used": round(after["equity_exemption"]["used"] - before["equity_exemption"]["used"], 2),
        "exemption_left": after["equity_exemption"]["remaining"],
        "tax_now": round(after["estimate"]["total"] - before["estimate"]["total"], 2),
    }


# ── Sale planning for rebalancing (§6.9 P2, AMENDMENTS K12) ──


def _sellable_queues(port: dict, instruments: list[dict], today: date) -> dict[int, list[dict]]:
    """{instrument_id: open lots oldest first}, cut at the first ELSS-locked lot: a sale is matched FIFO,
    so units behind a locked lot cannot be sold. Holdings with nothing sellable are left out."""
    today_s = today.isoformat()
    queues: dict[int, list] = {}
    for l in open_lot_view(port, instruments, today):  # each holding's lots in FIFO order
        q = queues.setdefault(l["instrument_id"], [])
        if q and q[-1] is None:
            continue
        q.append(None if l["locked_until"] and l["locked_until"] > today_s else l)  # None closes the prefix
    out = {}
    for iid, q in queues.items():
        lots = [l for l in q if l is not None and l["value"] > 0]
        if lots:
            out[iid] = lots
    return out


def _fifo_take(lots: list[dict], take: float) -> dict:
    """What selling `take` rupees from the oldest lots would realise, at today's terms (no tax run)."""
    proceeds = cost = qty = 0.0
    all_lt = True
    for l in lots:
        if proceeds >= take - 1e-9:
            break
        frac = min(1.0, (take - proceeds) / l["value"])
        proceeds += l["value"] * frac
        cost += l["cost"] * frac
        qty += l["qty"] * frac
        all_lt = all_lt and l["term"] == "LTCG"
    return {"proceeds": proceeds, "gain": proceeds - cost, "qty": qty, "all_lt": all_lt}


def _sale_class(sale: dict, tax_class: str, exempt_left: float, iid: int) -> tuple[str, tuple]:
    """(class, sort key) per K12: losses (most negative first), then long-term equity gains the exemption
    still covers (lowest gain/proceeds first), then the rest (long-term before short-term, then lowest
    gain/proceeds). Ties go to the lower instrument id."""
    gain, proceeds = sale["gain"], sale["proceeds"]
    ratio = gain / proceeds if proceeds > 0 else 0.0
    if gain < 0:
        return "loss", (0, gain, 0.0, iid)
    if sale["all_lt"] and tax_class == d.TAX_EQUITY and gain <= exempt_left + 1e-9:
        return "lt_exempt", (1, ratio, 0.0, iid)
    return "other", (2, 0 if sale["all_lt"] else 1, ratio, iid)


def _hypo_lots(iid: int, sale_lots: list[dict], sell: date) -> list[dict]:
    """what_if_sale's lots as `realized_lots` rows compute_tax can read."""
    return [{"instrument_id": iid, "buy_date": l["date"], "sell_date": sell.isoformat(),
             "intraday": l["term"] == "Intraday", "holding_days": (sell - to_date(l["date"])).days,
             "qty": l["qty"], "cost": l["cost"], "proceeds": l["proceeds"], "gain": l["gain"]} for l in sale_lots]


def plan_sales(port: dict, txns: list[dict], instruments: list[dict], legs: list[dict], *, slab_rate: float,
               today: date | None = None, max_per_leg: int = 5) -> dict:
    """Which holdings to sell, lowest tax first, to free each leg's amount (§6.9 P2, AMENDMENTS K12).

    `legs` = [{segment, amount}], costed in the order given (callers pass the largest first).

    - Candidates per leg: open positions in that segment with value > 0, a tradable class, a price, and
      units that are sellable today (the FIFO prefix before the first ELSS-locked lot). A holding is sold
      in one leg at most.
    - Each pick classifies every remaining candidate by the FIFO sale of min(amount still to free, its
      sellable value) from its oldest lots (`open_lot_view`): `loss`, then `lt_exempt` (all long-term,
      equity tax class, gain ≥ 0 and inside the exemption still left across the legs so far), then
      `other` (long-term before short-term, then the lowest gain/proceeds). The best is taken, until the
      leg is covered, `max_per_leg` sells are made, or (after the first sell) less than ₹500 is left.
    - Units are rounded down: whole shares for stocks, 0.001 units for funds and ETFs. Selling a holding's
      whole sellable value uses its exact units. A candidate whose rounded units are 0 or that raises
      WhatIfError is skipped.
    - Each sell's `tax` is `what_if_sale` alone (vs today's booked gains). Each leg's `tax` is marginal in
      leg order: compute_tax with every sale up to that leg minus compute_tax up to the previous one.
      `tax_total` is all the sales together minus none, so the exemption is used once.

    -> {legs: [{segment, amount, covered, sells: [{instrument_id, name, qty, proceeds, gain, st_gain,
       lt_gain, tax, order}], tax}], tax_total, exemption_used, note}; `order` is the sell's class.
    """
    today = today or (to_date(port["as_of"]) if port.get("as_of") else date.today())
    inst = {i["id"]: i for i in instruments}
    pos_by_id = {p.get("id"): p for p in port.get("positions") or []}
    fy = d.fy_of(today.isoformat())
    note = (f"Sales costed together, so the ₹{exemption_for(fy) / 100000:g} L exemption is used once. Estimate at "
            f"your {round(slab_rate * 100, 2):g}% slab incl. 4% cess; surcharge and exit loads not modelled. "
            f"{CHARGES_NOTE}")

    queues = _sellable_queues(port, instruments, today)
    base = compute_tax(port, txns, instruments, fy, slab_rate, today=today, with_opportunities=False)
    base_total, base_used = base["estimate"]["total"], base["equity_exemption"]["used"]
    exempt_left = base["equity_exemption"]["remaining"]
    realized = list(port.get("realized_lots") or [])
    hypo: list[dict] = []
    prev = base
    taken: set[int] = set()
    out_legs = []

    for leg in legs or []:
        seg = leg.get("segment")
        amount = max(_f(leg.get("amount")), 0.0)
        remaining = amount
        sells: list[dict] = []
        skipped: set[int] = set()
        while remaining > 0.5 and len(sells) < max_per_leg and (not sells or remaining >= PLAN_MIN_SELL):
            best = None
            for iid, lots in queues.items():
                p = pos_by_id.get(iid) or {}
                if iid in taken or iid in skipped or _f(p.get("value")) <= 0:
                    continue
                if (p.get("segment") or d.segment_of(p)) != seg:
                    continue
                sellable = sum(l["value"] for l in lots)
                sale = _fifo_take(lots, min(remaining, sellable))
                cls, key = _sale_class(sale, _tax_class_of(inst.get(iid) or p), exempt_left, iid)
                if best is None or key < best[0]:
                    best = (key, cls, iid, sale, sellable)
            if best is None:
                break
            _, cls, iid, sale, sellable = best
            lots = queues[iid]
            if remaining >= sellable - 0.005:
                qty = sum(l["qty"] for l in lots)
            else:
                qty = _floor_qty(sale["qty"], (pos_by_id[iid].get("asset_class") == d.EQUITY))
            if qty <= EPS:
                skipped.add(iid)
                continue
            try:
                r = what_if_sale(port, txns, instruments, iid, qty, slab_rate=slab_rate, today=today)
            except WhatIfError:
                skipped.add(iid)
                continue
            taken.add(iid)
            remaining -= r["proceeds"]
            exempt_left = max(exempt_left - r["exemption_used"], 0.0)
            hypo += _hypo_lots(iid, r["lots"], today)
            sells.append({"instrument_id": iid, "name": r["name"], "qty": r["qty"], "proceeds": r["proceeds"],
                          "gain": r["gain"], "st_gain": r["st_gain"], "lt_gain": r["lt_gain"], "tax": r["tax_now"],
                          "order": cls})
        leg_tax = 0.0
        if sells:
            after = compute_tax({**port, "realized_lots": realized + hypo}, txns, instruments, fy, slab_rate,
                                today=today, with_opportunities=False)
            leg_tax = after["estimate"]["total"] - prev["estimate"]["total"]
            prev = after
        out_legs.append({"segment": seg, "amount": round(amount, 2),
                         "covered": round(sum(s["proceeds"] for s in sells), 2), "sells": sells,
                         "tax": round(leg_tax, 2)})

    return {"legs": out_legs, "tax_total": round(prev["estimate"]["total"] - base_total, 2),
            "exemption_used": round(prev["equity_exemption"]["used"] - base_used, 2), "note": note}
