"""How one entry flows through the app and the data checks (both shown in History).

Every step is computed by the same functions the app uses for its numbers (run_fifo, external_flows, tax.rule_for,
the ledger's own cash rules), so the trace shows what the code really does; a step that looks wrong points at the
code named in its `code` field.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from .. import domain as d
from .portfolio import EPS, _ORDER, _f, external_flows, run_fifo, wallet_owners
from .tax import classify, rule_for

TYPE_LABEL = {d.BUY: "Buy", d.SELL: "Sell", d.DIVIDEND: "Dividend", d.INTEREST: "Interest paid out", d.REPAYMENT: "Repayment",
              d.MATURITY: "Maturity", d.FX_IN: "Transfer to US account", d.FX_OUT: "Transfer from US account",
              d.CREDIT: "Interest credited", d.BONUS: "Bonus shares", d.SPLIT: "Split"}


def _inr(v: float) -> str:
    s = f"{abs(v):,.0f}" if abs(v) >= 100 or round(v, 2) == int(v) else f"{abs(v):,.2f}"
    # Indian grouping: 1,23,45,678
    if abs(v) >= 1e5:
        whole, _, frac = f"{abs(v):.0f}".partition(".")
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("−" if v < 0 else "") + "₹" + s


def _q(v: float) -> str:
    return f"{v:,.4f}".rstrip("0").rstrip(".") if v % 1 else f"{v:,.0f}"


def _key(t: dict) -> tuple:
    return (str(t["date"])[:10], _ORDER.get(t["type"], 2), t.get("id") or 0)


def _step(key, title, text, *, tone="brand", icon="layers", formula=None, code=None, items=None) -> dict:
    return {"key": key, "title": title, "text": text, "tone": tone, "icon": icon, "formula": formula, "code": code,
            "items": items or []}


def trace_txn(t: dict, inst: dict, inst_txns: list[dict], port: dict, linked_cash: list[dict], rule: dict | None,
              auto_enabled: bool, today: date) -> dict:
    """The steps one transaction goes through. `inst_txns` are all of the instrument's transactions."""
    ac, typ = inst["asset_class"], t["type"]
    amt = _f(t["amount"])
    qty = _f(t.get("quantity"))
    unit = "shares" if ac == d.EQUITY else "grams" if (inst.get("category") or "").lower() == "physical" else "units"
    pos = next((p for p in port["positions"] if p["id"] == inst["id"]), None)
    ordered = sorted(inst_txns, key=_key)
    before = [x for x in ordered if _key(x) < _key(t)]
    upto = [x for x in ordered if _key(x) <= _key(t)]
    steps: list[dict] = []
    unitised = ac in d.UNITISED
    label = {(d.EPF, d.BUY): "Contribution", (d.EPF, d.SELL): "Withdrawal", (d.P2P, d.BUY): "Loan", (d.FIXED_DEPOSIT, d.BUY): "Deposit"}.get(
        (ac, typ), TYPE_LABEL.get(typ, typ))

    # 1 · saved and checked
    if unitised and typ == d.SELL:
        lots_b, _, _ = run_fifo(inst["id"], before)
        held = sum(l.qty for l in lots_b)
        ok = held + EPS >= qty
        steps.append(_step("saved", "Saved",
                           f"You held {_q(held)} {unit}, so selling {_q(qty)} is allowed" if ok else
                           f"You held only {_q(held)} {unit}: {_q(qty - held)} have no buy behind them",
                           tone="brand" if ok else "warn", icon="shieldCheck", code="ledger.py · Ledger._validate_txn"))
    elif unitised and typ == d.BUY and qty:
        steps.append(_step("saved", "Saved", f"{_q(qty)} {unit} at {_inr(amt / qty)} each",
                           icon="shieldCheck", code="ledger.py · Ledger.add_transaction"))
    else:
        steps.append(_step("saved", "Saved", f"{label} of {_inr(amt)} on {t['date']}"
                           + (f" · from {t.get('source')}" if t.get("source") and t.get("source") != "manual" else ""),
                           icon="shieldCheck", code="ledger.py · Ledger.add_transaction"))

    # 2 · cash entries (what the app records as money put in or taken out)
    code = f"ledger.py · Ledger._auto_cash ({rule['id']})" if rule else "ledger.py · Ledger._auto_cash"
    if linked_cash:
        where = {"capital": "your investments", "p2p_escrow": "the P2P wallet"}
        items = [f"{_inr(_f(c['amount']))} {'into' if c['direction'] == 'in' else 'out of'} {where[c['account']]}" for c in linked_cash]
        steps.append(_step("cash", "Cash in and out", "Recorded with it:", icon="wallet2",
                           code=code, items=items))
    else:
        expected = (rule or {}).get("import_entries") if (t.get("source") or "").startswith("import") else (rule or {}).get("entries")
        if expected and not auto_enabled:
            steps.append(_step("cash", "Cash in and out", "None: automatic cash entries are switched off in Settings",
                               tone="warn", icon="wallet2", code=code))
        elif expected:
            steps.append(_step("cash", "Cash in and out", "None is linked to this entry, though there usually is one. "
                               "It may have been deleted.", tone="warn", icon="wallet2", code=code))
        else:
            steps.append(_step("cash", "Cash in and out", "None: " + ((rule or {}).get("note") or "this kind of entry creates none"),
                               tone="warn" if (rule or {}).get("note") else "info", icon="wallet2", code=code))

    # 3 · lots, gain and the holding after (unitised holdings)
    if unitised:
        lots_all, realized_all, _ = run_fifo(inst["id"], ordered)
        if typ == d.BUY and qty:
            lot = next((l for l in lots_all if l.txn_id == t.get("id")), None)
            left = lot.qty if lot else 0.0
            steps.append(_step("lots", "These units now", f"{_q(left)} of {_q(qty)} still with you" + (f", {_q(qty - left)} sold since" if qty - left > EPS else ""),
                               formula=f"{_inr(amt)} ÷ {_q(qty)} = {_inr(amt / qty)} each", icon="layers",
                               code="analytics/portfolio.py · run_fifo"))
        elif typ == d.SELL:
            mine = [r for r in realized_all if r.sell_txn_id == t.get("id")]
            cost = sum(r.cost for r in mine)
            items = [f"{_q(r.qty)} bought on {r.buy_date} at {_inr(r.cost / r.qty) if r.qty else '—'} = {_inr(r.cost)}"
                     + (" (no buy found)" if r.cost == 0 and r.buy_date == r.sell_date else "") for r in mine]
            steps.append(_step("lots", "What the sold units had cost", f"The oldest units are sold first, from {len(mine)} purchase{'s' if len(mine) != 1 else ''}",
                               formula=f"cost = {_inr(cost)}", icon="layers", code="analytics/portfolio.py · run_fifo", items=items))
            gain = amt - cost
            tc = inst.get("tax_class") or d.default_tax_class(ac, inst.get("market"), inst.get("category"), inst["name"])
            rules = [rule_for(tc, r.sell_date, r.buy_date) for r in mine]
            terms = {{"LTCG": "long-term", "Intraday": "intraday"}.get(classify(tc, r.buy_date, r.sell_date, r.intraday)[0], "short-term")
                     for r in mine}
            held = max((r.holding_days for r in mine), default=0)
            term = "mixed short- and long-term" if len(terms) > 1 else (terms.pop() if terms else "—")
            if rules and all(r["lt_months"] is None for r in rules):
                term = "taxed at your slab rate (no long-term rate for this kind)"
            steps.append(_step("gain", "Gain on the sale" if gain >= 0 else "Loss on the sale", f"{term[:1].upper() + term[1:]} · held up to {held} days",
                               formula=f"{_inr(amt)} − {_inr(cost)} = {_inr(gain)}", tone="good" if gain >= 0 else "bad",
                               icon="sparkles", code="analytics/portfolio.py · RealizedLot / analytics/tax.py · rule_for"))
        elif typ == d.BONUS:
            steps.append(_step("lots", "Bonus shares", f"{_q(qty)} {unit} added at no cost, dated {t['date']}",
                               icon="layers", code="analytics/portfolio.py · run_fifo"))
        elif typ == d.SPLIT:
            steps.append(_step("lots", "Split", f"You now have {_q(qty)} for every one you had; what you paid and when stay the same",
                               icon="layers", code="analytics/portfolio.py · run_fifo"))
        if t.get("kind") in d.MOVES:
            steps.append(_step("move", {"demerger": "Demerger", "merger": "Merger", "transfer": "Moved within the family"}[t["kind"]],
                               f"{t.get('notes') or ''}. Cost and purchase dates move with the units; nothing is bought, sold or taxed",
                               icon="layers", code="moves.py · plan"))
        if typ in (d.BUY, d.SELL, d.BONUS, d.SPLIT):
            lb, _, _ = run_fifo(inst["id"], before)
            la, _, _ = run_fifo(inst["id"], upto)
            qb, cb = sum(l.qty for l in lb), sum(l.cost for l in lb)
            qa, ca = sum(l.qty for l in la), sum(l.cost for l in la)
            steps.append(_step("after", "Holding after", f"{_q(qb)} → {_q(qa)} {unit}" + (f", {_inr(ca / qa)} each on average" if qa > EPS else ""),
                               formula=f"Total cost: {_inr(cb)} → {_inr(ca)}", icon="pieChart", code="analytics/portfolio.py · _tradable_position"))
    elif ac == d.P2P and typ == d.REPAYMENT:
        principal = t.get("principal")
        if principal is None:
            steps.append(_step("split", "Principal and interest", "No split saved: the app assumes an equal share of the loan "
                               "as principal", tone="warn", icon="pieChart", code="analytics/portfolio.py · _p2p_position"))
        elif _f(principal) > amt + 0.005:
            lost = _f(principal) - amt
            steps.append(_step("split", "Principal and fee", f"{_inr(_f(principal))} principal back · {_inr(lost)} lost, because the "
                               "platform fee was more than the interest", formula=f"{_inr(amt)} − {_inr(_f(principal))} = −{_inr(lost)}",
                               icon="pieChart", code="analytics/portfolio.py · _p2p_position"))
        else:
            steps.append(_step("split", "Principal and interest", f"{_inr(_f(principal))} principal back · {_inr(amt - _f(principal))} interest",
                               formula=f"{_inr(amt)} − {_inr(_f(principal))} = {_inr(amt - _f(principal))} interest",
                               icon="pieChart", code="analytics/portfolio.py · _p2p_position"))
    elif ac == d.FIXED_DEPOSIT and typ == d.MATURITY:
        dep = sum(_f(x["amount"]) for x in ordered if x["type"] == d.BUY)
        steps.append(_step("after", "FD closed", "The deposit and its interest came back to you",
                           formula=f"{_inr(amt)} − {_inr(dep)} deposited = {_inr(amt - dep)}", tone="good",
                           icon="pieChart", code="analytics/portfolio.py · _fd_position"))
    elif ac == d.EPF:
        bal = sum(_f(x["amount"]) * (1 if x["type"] in (d.BUY, d.CREDIT) else -1 if x["type"] == d.SELL else 0) for x in upto)
        steps.append(_step("after", "Balance after", _inr(bal), icon="piggy", code="analytics/portfolio.py · epf_balance"))

    # 4 · return (XIRR): is it a cash flow, and with which sign?
    if pos is not None:
        owners = wallet_owners(port["positions"])
        fl = external_flows(pos, [t], owners, today)
        if fl:
            v = fl[0][1]
            steps.append(_step("xirr", "Yearly return", f"{'Money back to you' if v > 0 else 'Money you put in'}: {_inr(abs(v))} on {fl[0][0].isoformat()}", tone="info", icon="repeat",
                               code="analytics/portfolio.py · external_flows"))
        else:
            why = ("it happens inside your US broker account; the rupees you sent to that account are what count"
                   if pos["segment"] == d.SEG_EQ_US and pos["owner"] in owners and typ in (d.BUY, d.SELL, d.DIVIDEND, d.INTEREST)
                   else "the loan came from your P2P wallet, so what counts is the money you added to the wallet "
                        "(or this amount on this date, if no top-up was recorded before it)"
                   if ac == d.P2P and typ == d.BUY
                   else "no money crossed into or out of the portfolio")
            steps.append(_step("xirr", "Yearly return", f"Doesn't count as money in or out: {why}", tone="info", icon="repeat",
                               code="analytics/portfolio.py · external_flows"))

    # 5 · tax
    fy = d.fy_of(str(t["date"])[:10])
    tc = inst.get("tax_class") or d.default_tax_class(ac, inst.get("market"), inst.get("category"), inst["name"])
    if typ == d.SELL and ac in d.TRADABLE:
        r = rule_for(tc, str(t["date"])[:10])
        text = f"Counts in your {fy[2:]} tax as a capital gain" + (". Long-term gains up to ₹1.25 L a year are tax-free" if r["exempt"] else "")
    elif typ == d.BUY and ac in d.TRADABLE:
        r = rule_for(tc, max(today.isoformat(), str(t["date"])[:10]), str(t["date"])[:10])
        text = f"No tax on buying. Held for more than {r['lt_months']} months, a gain counts as long-term" if r["lt_months"] else "No tax on buying; gains are taxed at your slab rate"
    elif typ in (d.DIVIDEND, d.INTEREST) or (typ == d.REPAYMENT and ac == d.P2P):
        text = f"{'The interest' if typ != d.DIVIDEND else 'The dividend'} is income for {fy[2:]}, taxed at your slab rate"
    elif tc == d.TAX_EXEMPT:
        text = "Not taxed as a capital gain"
    else:
        text = "Nothing to tax from this entry by itself"
    steps.append(_step("tax", "Tax", text, tone="info", icon="receiptText", code="analytics/tax.py · compute_tax"))

    # 6 · where it shows
    if pos is not None:
        total = _f(port["totals"]["value"]) or 1.0
        steps.append(_step("now", "In your numbers today",
                           f"{inst['name']} is worth {_inr(_f(pos['value']))} ({_f(pos['value']) / total * 100:.1f}% of everything) "
                           f"in {d.GROUP_LABELS[pos['group']]}", tone="info", icon="pieChart",
                           code="analytics/overview.py · group_view"))
    return {"txn": {**{k: t.get(k) for k in ("id", "date", "type", "quantity", "amount", "amount_fc", "principal", "source", "notes")},
                    "type_label": TYPE_LABEL.get(typ, typ)},
            "instrument": {"id": inst["id"], "name": inst["name"], "asset_class": ac, "group": d.group_of(inst)},
            "steps": steps}


def data_checks(port: dict, txns: list[dict], instruments: list[dict], settings: dict, today: date) -> list[dict]:
    """Things in the data that make numbers wrong or uncertain, each with what to do about it."""
    out = []
    pos = port["positions"]
    inst_map = {i["id"]: i for i in instruments}

    def add(cid, severity, title, detail, items, fix, link=None):
        if items:
            out.append({"id": cid, "severity": severity, "title": title, "detail": detail, "count": len(items),
                        "items": items[:30], "fix": fix, "link": link})

    add("unmatched-sells", "bad", "Sales with no buy behind them",
        "More units were sold than were bought, so part of the sale has zero cost and the gain is overstated.",
        [{"instrument_id": p["id"], "name": p["name"], "detail": f"{_q(p['unmatched_sell_qty'])} units unmatched"}
         for p in pos if p.get("unmatched_sell_qty")], "Add the missing buy, or fix the sale's quantity.")
    add("missing-prices", "warn", "Holdings without a price",
        "These count at what you paid, so their gain or loss doesn't show yet.",
        [{"instrument_id": p["id"], "name": p["name"], "detail": f"counted at {_inr(_f(p['value']))}"} for p in pos
         if p.get("is_open") and p["asset_class"] in d.TRADABLE and not p.get("has_price")],
        "Open the holding, then Details, and add its ticker or today's price.")
    add("fd-past-maturity", "warn", "FDs past their maturity date",
        "Still counted as open. Mark them matured so the money shows as back with you.",
        [{"instrument_id": p["id"], "name": p["name"], "detail": f"matured {-(p['days_to_maturity'])} days ago"} for p in pos
         if p["asset_class"] == d.FIXED_DEPOSIT and p.get("is_open") and (p.get("days_to_maturity") or 0) < 0],
        "Mark each FD as matured with the amount received.")
    by_inst = defaultdict(list)
    for t in txns:
        by_inst[t["instrument_id"]].append(t)
    unsplit = [t for t in txns if t["type"] == d.REPAYMENT and t.get("principal") is None]
    add("p2p-no-split", "info", "P2P repayments without a principal split",
        "The app assumes an equal share of each loan as principal, so interest and the amount left are estimates.",
        [{"instrument_id": t["instrument_id"], "name": inst_map.get(t["instrument_id"], {}).get("name", "?"),
          "detail": f"{t['date']} · {_inr(_f(t['amount']))}", "txn_id": t["id"]} for t in unsplit],
        "Edit each repayment and enter its interest; imports from LenDenClub fill this in.")
    add("p2p-overdue", "warn", "P2P loans more than 30 days late",
        "They still count at the full amount left. If the platform calls one defaulted, mark it so and it counts as nothing.",
        [{"instrument_id": p["id"], "name": p["name"], "detail": f"due {p.get('next_due') or p.get('maturity_date')}, not paid; {_inr(_f(p.get('outstanding')))} left"}
         for p in pos if p["asset_class"] == d.P2P and (p.get("overdue_days") or 0) > 30],
        "Open the loan, then Details, and set its status.")
    w = [p for p in pos if p.get("status") == "wallet" and (p.get("wallet") or {}).get("topups", 0) > 1]
    add("p2p-topups-missing", "info", "P2P loans with no wallet top-up recorded before them",
        "Their amount counts as added to the wallet on the loan date. Record your top-ups under Add for exact "
        "money-in figures and an exact wallet balance.",
        [{"instrument_id": p["id"], "name": p["name"], "detail": f"{_inr(p['wallet']['topups'])} counted as added on loan dates"}
         for p in w], "Under Add, choose P2P wallet and enter the money you moved into it.")
    add("wallet-negative", "bad", "USD wallet below zero",
        "US stock buys used more dollars than were sent to the account.",
        [{"instrument_id": p["id"], "name": p["name"], "detail": f"${p.get('balance_usd', 0):,.2f}"} for p in pos
         if p["asset_class"] == d.CASH and (p.get("balance_usd") or 0) < -0.01],
        "Add the missing USD transfer, or check the dollar amounts on US buys.")
    seen = defaultdict(list)
    for t in txns:
        seen[(t["instrument_id"], str(t["date"])[:10], t["type"], round(_f(t["amount"]), 2), round(_f(t.get("quantity")), 6))].append(t)
    # an employer can pay several months in on one day: passbook entries for different months are not repeats
    months = lambda ts: all(t.get("source") == "import:epf" for t in ts) and len({t.get("notes") for t in ts}) == len(ts)
    dups = [ts for ts in seen.values() if len(ts) > 1 and not months(ts)]
    add("duplicates", "info", "Entries that look duplicated",
        "Same holding, date, type, amount and quantity more than once. Fine if real; otherwise delete the extra.",
        [{"instrument_id": ts[0]["instrument_id"], "name": inst_map.get(ts[0]["instrument_id"], {}).get("name", "?"),
          "detail": f"{ts[0]['date']} · {ts[0]['type']} · {_inr(_f(ts[0]['amount']))} × {len(ts)}", "txn_id": ts[-1]["id"]} for ts in dups],
        "Open the holding and delete the extra one.")
    if str(settings.get("autoCapitalFlows", "true")).lower() == "false":
        out.append({"id": "auto-cash-off", "severity": "info", "title": "Automatic cash entries are off",
                    "detail": "New entries don't record money in or out, so 'money invested' figures may lag.",
                    "count": 1, "items": [], "fix": "Turn them back on in Settings.", "link": "/settings"})
    order = {"bad": 0, "warn": 1, "info": 2}
    out.sort(key=lambda c: (order[c["severity"]], -c["count"]))
    return out
