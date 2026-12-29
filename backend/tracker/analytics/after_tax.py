"""After-tax returns (Phase 4, contract D `AfterTax`): what each holding and the whole book would have earned a year
after the tax on its sales, its income and a sale of what is open today.

Rules (contract D):
  * A row per open holding: tradable ones with a price, plus EPF/PPF, NPS, fixed deposits and P2P loans. Pre-tax flows
    are the position's own (BUY = −amount; SELL, DIVIDEND, INTEREST, REPAYMENT, MATURITY = +amount) plus its value
    today; the after-tax flows are the same with every tax taken out on the day it arises:
      (a) each realised lot's tax on its sell date, at the rate `tax.rule_for` gives at that sale (slab when slab-rated).
          Gains and losses are netted within the holding only (`tax.set_off` on its own lots, its own losses carried
          forward), and the FY's 112A exemption is shared pro-rata across that FY's long-term equity gains over all
          holdings;
      (b) dividends and interest at slab when received, on the gross (amount + TDS); TDS comes back as a credit, US
          withholding (`fees`) up to the Indian tax on it;
      (c) the holding's value today less its tax if sold today: `sales_by_id[id]["tax_now"]` rescaled so the current
          FY's remaining exemption is shared pro-rata by long-term equity gain across holdings instead of claimed
          whole by each (a holding without a Sale is costed from its open lots the same way);
    the surcharge rate and the 4% cess ride on every tax.
  * EPF/PPF and NPS: after_tax = xirr, drag 0, tax None, note 'Tax-exempt (EEE)'.
  * FD and P2P: interest (payouts, the interest part of repayments and maturities, interest accrued in the value) is
    taxed at slab on receipt, note 'Interest taxed at your slab every year'.
  * Portfolio figures pool every row's flows. Rates are in percent a year, like every other XIRR in the app;
    drag_pts = xirr − after_tax in points.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from .. import domain as d, rates
from . import tax as tax_mod
from .portfolio import EPS, _f, to_date, with_principal
from .xirr import xirr

CESS = rates.CESS
NOTE = ("Today's rates throughout. A holding's loss offsets only its own gains. Sales before 23 July 2024 at the older "
        "10%/15% rates are approximate. The pre-tax XIRR stays the figure every projection uses.")
NOTE_EEE = "Tax-exempt (EEE)"
NOTE_INTEREST = "Interest taxed at your slab every year"
NOTE_SALE = "Capital gains taxed when sold; a sale today is costed at today's rates"
INFLOWS = (d.SELL, d.DIVIDEND, d.INTEREST, d.REPAYMENT, d.MATURITY)
EXEMPT_CLASSES = (d.EPF, d.NPS)
INCOME_CLASSES = (d.FIXED_DEPOSIT, d.P2P)


def _pct(v: float | None) -> float | None:
    return None if v is None else round(v * 100, 2)


def _drag(pre: float | None, after: float | None) -> float | None:
    """xirr − after_tax in points, from the two rounded percentages so a row's three figures add up on screen."""
    return None if pre is None or after is None else round(_pct(pre) - _pct(after), 2)


def _bucket(l: dict, slab: float) -> tuple:
    """The `tax.set_off` bucket a lot lands in: (group, rate, exempt, slab)."""
    group = "SP" if l["term"] == "Intraday" else "LT" if l["term"] == "LTCG" else "ST"
    return group, l["rate"] if l["rate"] is not None else slab, l["exempt_eligible"], l["rate"] is None


def _bucket_taxes(gains: dict, share: float) -> dict[tuple, float]:
    """Tax per bucket (before surcharge and cess) once `share` of the 112A exemption is taken off the exempt-eligible
    long-term gains, in the order compute_tax uses."""
    out: dict[tuple, float] = {}
    left = share
    for k in sorted(gains, key=lambda k: (k[0], -k[1])):
        taxable = gains[k]
        if k[2] and left > 0:
            cut = min(taxable, left)
            taxable -= cut
            left -= cut
        if taxable > EPS:
            out[k] = taxable * k[1]
    return out


def _spread(lots: list[dict], taxes: dict[tuple, float], slab: float, pick_date) -> list[tuple[date, float]]:
    """Each bucket's tax spread over its gaining lots pro-rata by gain, dated by `pick_date(lot)`."""
    out = []
    for k, tax in taxes.items():
        pos = [l for l in lots if _bucket(l, slab) == k and l["gain"] > 0]
        total = sum(l["gain"] for l in pos)
        if total <= EPS:
            continue
        out += [(pick_date(l), tax * l["gain"] / total) for l in pos]
    return out


def realised_taxes(port: dict, inst: dict[int, dict], slab: float) -> dict[int, list[tuple[date, float]]]:
    """{instrument_id: [(sell date, tax before surcharge and cess)]} over every booked lot. Losses net only within
    the holding (its own carry-forward too); each FY's 112A exemption is shared pro-rata by exempt-eligible net gain
    across the holdings that sold that year."""
    years = sorted({int(d.fy_of(r["sell_date"])[2:6]) for r in port.get("realized_lots") or []})
    pools: dict[int, list[dict]] = defaultdict(list)
    out: dict[int, list[tuple[date, float]]] = defaultdict(list)
    for y in years:
        fy = d.fy_of(f"{y}-04-01")
        by_inst: dict[int, list[dict]] = defaultdict(list)
        for l in tax_mod.realized_lots(port, inst, fy):
            by_inst[l["instrument_id"]].append(l)
        nets: dict[int, dict] = {}
        for iid, lots in by_inst.items():
            pool = [p for p in pools[iid] if y - p["fy"] <= tax_mod.CARRY_YEARS]
            net = tax_mod.set_off(lots, slab, pool)
            pool.append({"fy": y, "st": net["st_left"], "lt": net["lt_left"]})
            pools[iid] = pool
            nets[iid] = net
        exempt_total = sum(v for net in nets.values() for k, v in net["gains"].items() if k[2])
        cap = min(tax_mod.exemption_for(fy), exempt_total)
        for iid, net in nets.items():
            mine = sum(v for k, v in net["gains"].items() if k[2])
            share = cap * mine / exempt_total if exempt_total > EPS else 0.0
            taxes = _bucket_taxes(net["gains"], share)
            out[iid] += _spread(by_inst[iid], taxes, slab, lambda l: to_date(l["sell_date"]))
    return out


def _sale_from_lots(lots: list[dict], tax_class: str, slab: float) -> dict:
    """A liquidation of one holding's open lots (open_lot_view rows) as the figures a Sale carries: tax before
    cess with the exemption left out, and the exempt-eligible net long-term gain."""
    rows = [{"term": l["term"], "rate": l["lt_rate"] if l["term"] == "LTCG" else l["st_rate"],
             "exempt_eligible": tax_class == d.TAX_EQUITY and l["term"] == "LTCG", "gain": l["gain"]} for l in lots]
    net = tax_mod.set_off(rows, slab, [])
    exempt_gain = sum(v for k, v in net["gains"].items() if k[2])
    taxed = sum(v * k[1] for k, v in net["gains"].items() if not k[2])
    return {"exempt_gain": exempt_gain, "tax_unexempt": taxed}


def sale_taxes(port: dict, instruments: list[dict], txns: list[dict], slab: float, surcharge_rate: float, today: date,
               sales_by_id: dict[int, dict | None], ids: list[int]) -> dict[int, float]:
    """{instrument_id: tax if sold today, surcharge and cess included} for the open tradable holdings `ids`. A holding
    with a Sale starts from its `tax_now` (which claimed the FY's whole remaining exemption); one without is costed
    from its open lots. The remaining exemption is then shared pro-rata by exempt-eligible long-term gain."""
    inst = {i["id"]: i for i in instruments}
    lt_rate = tax_mod.rule_for(d.TAX_EQUITY, today.isoformat())["lt_rate"] or 0.0
    lots_by_id: dict[int, list[dict]] = defaultdict(list)
    for l in tax_mod.open_lot_view(port, instruments, today):
        lots_by_id[l["instrument_id"]].append(l)
    remaining = None
    parts: dict[int, dict] = {}
    for iid in ids:
        s = sales_by_id.get(iid)
        tc = tax_mod._tax_class_of(inst.get(iid) or {})
        if s is not None:
            if remaining is None:
                remaining = _f(s.get("exemption_used")) + _f(s.get("exemption_left"))
            eligible = max(_f(s.get("lt_gain")) + min(_f(s.get("st_gain")), 0.0), 0.0) if tc == d.TAX_EQUITY else 0.0
            # tax_now carries cess already; the surcharge rides on top. Claimed exemption comes back below.
            base = max(_f(s.get("tax_now")), 0.0) * (1 + surcharge_rate) + _f(s.get("exemption_used")) * lt_rate * (1 + surcharge_rate) * (1 + CESS)
            parts[iid] = {"base": base, "eligible": eligible}
        elif lots_by_id.get(iid):
            x = _sale_from_lots(lots_by_id[iid], tc, slab)
            base = (x["tax_unexempt"] + x["exempt_gain"] * lt_rate) * (1 + surcharge_rate) * (1 + CESS)
            parts[iid] = {"base": base, "eligible": x["exempt_gain"]}
    if not parts:
        return {}
    if remaining is None:
        fy = d.fy_of(today.isoformat())
        remaining = tax_mod.compute_tax(port, txns, instruments, fy, slab, today=today,
                                        with_opportunities=False)["equity_exemption"]["remaining"]
    total_eligible = sum(p["eligible"] for p in parts.values())
    cap = min(max(remaining, 0.0), total_eligible)
    out = {}
    for iid, p in parts.items():
        share = cap * p["eligible"] / total_eligible if total_eligible > EPS else 0.0
        out[iid] = max(p["base"] - share * lt_rate * (1 + surcharge_rate) * (1 + CESS), 0.0)
    return out


def _flows(pos: dict, ts: list[dict], today: date, slab_tax: float, sold: list[tuple[date, float]],
           tax_today: float | None) -> tuple[list, list]:
    """(pre-tax flows, after-tax flows) of one holding. `slab_tax` = slab × (1 + surcharge)(1 + cess); `sold` = the
    holding's realised-lot taxes (surcharge and cess included) by sell date; `tax_today` its tax if sold today."""
    ac = pos["asset_class"]
    exempt, income = ac in EXEMPT_CLASSES, ac in INCOME_CLASSES
    pre, after = [], []
    for t in ts:
        typ, amt, day = t["type"], _f(t["amount"]), to_date(t["date"])
        tds = _f(t.get("tds"))
        if typ == d.BUY:
            pre.append((day, -amt))
            after.append((day, -amt))
            continue
        if typ not in INFLOWS:
            continue
        pre.append((day, amt))
        if exempt:
            after.append((day, amt))
        elif typ in (d.REPAYMENT, d.MATURITY):
            interest = max(amt - _f(t.get("principal")), 0.0) + tds
            after.append((day, amt + tds - interest * slab_tax))
        elif typ == d.INTEREST:
            after.append((day, amt + tds - (amt + tds) * slab_tax))
        elif typ == d.DIVIDEND:
            fees = _f(t.get("fees"))         # US withholding: the whole dividend is income here, that tax is set off
            tax = (amt + tds + fees) * slab_tax
            after.append((day, amt + tds + min(fees, tax) - tax))
        elif income:                         # a SELL on an FD or loan: principal back, nothing to tax
            after.append((day, amt))
        elif typ == d.SELL and tax_mod.buyback_as({"kind": t.get("kind"), "sell_date": t["date"]}) == "dividend":
            after.append((day, amt - amt * slab_tax))
        else:
            after.append((day, amt))         # a sale: its lots' tax comes from `sold` below
    after += [(day, -tax) for day, tax in sold if tax > EPS]
    value = _f(pos.get("value"))
    if value > EPS:
        pre.append((today, value))
        if exempt:
            after.append((today, value))
        elif income:
            after.append((today, value - max(_f(pos.get("accrued_interest")), 0.0) * slab_tax))
        else:
            after.append((today, value - (tax_today or 0.0)))
    return pre, after


def _pool(flows: list[tuple[date, float]], today: date) -> list[tuple[date, float]]:
    """Several holdings' flows as one book: everything on `today` summed into one closing flow."""
    close = sum(a for dt, a in flows if dt >= today)
    return [f for f in flows if f[0] < today] + ([(today, close)] if abs(close) > EPS else [])


def view(port: dict, txns: list[dict], instruments: list[dict], settings_slab: float, surcharge_rate: float,
         today: date, sales_by_id: dict[int, dict | None]) -> dict:
    """Contract D AfterTax. `settings_slab` and `surcharge_rate` are fractions; `sales_by_id` maps an open tradable
    holding's instrument id to Services.what_if's Sale (tax_now, exemption_used, exemption_left, lt_gain, st_gain)
    or None when nothing can be said. Rates come back in percent a year."""
    slab = max(_f(settings_slab), 0.0)
    sur = max(_f(surcharge_rate), 0.0)
    load = (1 + sur) * (1 + CESS)
    inst = {i["id"]: i for i in instruments}
    by_inst: dict[int, list[dict]] = defaultdict(list)
    for t in with_principal(instruments, txns):
        by_inst[t["instrument_id"]].append(t)

    positions = [p for p in port.get("positions") or [] if _f(p.get("id")) > 0 and p.get("is_open")
                 and (p["asset_class"] in EXEMPT_CLASSES + INCOME_CLASSES
                      or (p["asset_class"] in d.TRADABLE and p.get("has_price")))]
    tradable_ids = [p["id"] for p in positions if p["asset_class"] in d.TRADABLE]
    sold = realised_taxes(port, inst, slab) if tradable_ids else {}
    tax_today = sale_taxes(port, instruments, txns, slab, sur, today, sales_by_id or {}, tradable_ids) if tradable_ids else {}

    rows, pre_all, after_all = [], [], []
    for p in positions:
        ac, iid = p["asset_class"], p["id"]
        tradable = ac in d.TRADABLE
        ts = sorted(by_inst.get(iid, []), key=lambda x: (str(x["date"])[:10], x.get("id") or 0))
        sale_tax = tax_today.get(iid, 0.0) if tradable else None
        pre, after = _flows(p, ts, today, slab * load, [(dt, t * load) for dt, t in sold.get(iid, [])], sale_tax)
        pre_all += pre
        after_all += after
        x, ax = xirr(pre), xirr(after)
        if ac in EXEMPT_CLASSES:
            ax, note = x, NOTE_EEE
        elif ac in INCOME_CLASSES:
            note = NOTE_INTEREST
        else:
            note = NOTE_SALE
        rows.append({
            "instrument_id": iid, "name": p.get("name"), "asset_class": ac, "group": p.get("group") or d.group_of(p),
            "value": round(_f(p.get("value")), 2), "xirr": _pct(x), "after_tax": _pct(ax),
            "drag_pts": _drag(x, ax),
            "tax_if_sold": round(sale_tax, 2) if sale_tax is not None else None, "note": note,
        })
    rows.sort(key=lambda r: (-r["value"], r["instrument_id"]))

    px, pax = xirr(_pool(pre_all, today)), xirr(_pool(after_all, today))
    return {
        "slab_rate": round(slab, 4), "surcharge_rate": round(sur, 4), "cess": CESS,
        "portfolio_xirr": _pct(px), "after_tax_xirr": _pct(pax), "drag_pts": _drag(px, pax),
        "tax_if_sold_today": round(sum(r["tax_if_sold"] or 0.0 for r in rows), 2),
        "rows": rows, "note": NOTE,
    }
