"""Foreign assets for the tax return (Schedule FA): the US shares and the US broker account of one calendar year.

One row for each purchase, as table A3 of the form asks: what it cost, its highest and last value in the year, the
dividends and the sale money. Each figure is turned into rupees at SBI's telegraphic transfer buying rate of its own
day (the last one published by then). The cash waiting at the broker is one row of table A2.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from . import domain as d
from . import due
from . import prices as px
from .analytics.history import Series
from .analytics.portfolio import EPS, deposit_rates, run_fifo, to_date, usd_of

COUNTRY, CODE = "United States of America", "2"      # the return's own list: 1 is Canada


def _f(v) -> float:
    return float(v or 0)


def _day(t: dict) -> str:
    return str(t["date"])[:10]


def dividend_usd(t: dict, rate: float | None) -> float:
    """The whole dividend: what arrived plus the tax the US kept (`fees`, in rupees like `amount`)."""
    net = usd_of(t, rate)
    return net * (1 + _f(t.get("fees")) / _f(t["amount"])) if _f(t["amount"]) else net


def share_rows(inst: dict, txns: list[dict], closes: list, sbi: Series, dep_rate: float | None, first: str, last: str) -> list[dict]:
    """The rows of one share. `closes` are restated for every split up to today, so quantities are carried in today's
    shares, whichever year is asked for."""
    every = txns
    txns = [t for t in txns if _day(t) <= last]
    marks = sorted({first, *[_day(t) for t in txns if _day(t) > first]})
    held = {m: run_fifo(inst["id"], [t for t in txns if _day(t) <= m])[0] for m in marks}
    start = run_fifo(inst["id"], [t for t in txns if _day(t) < first])[0]
    factor = {}                      # units held after day m → today's units
    for m in marks:
        f, qty = 1.0, sum(l.qty for l in held[m])
        for t in sorted((t for t in every if _day(t) > m and t["type"] in d.CORPORATE_ACTIONS), key=_day):
            before = sum(l.qty for l in run_fifo(inst["id"], [x for x in every if _day(x) < _day(t)])[0]) if t["type"] == d.BONUS else 0
            f *= _f(t["quantity"]) if t["type"] == d.SPLIT else (1 + _f(t["quantity"]) / before if before > EPS else 1.0)
        factor[m] = f if qty else 1.0
    prices, days = Series(closes), [x for x, _ in closes]
    rows: dict[str, dict] = {}

    def row(bought: str) -> dict:
        return rows.setdefault(bought, {"bought": bought, "initial": 0.0, "peak": 0.0, "closing": 0.0, "income": 0.0, "proceeds": 0.0})

    def rupees(usd: float, inr: float, day: str) -> float:
        rate = sbi.at(day)
        return usd * rate if usd and rate else inr

    seen: set[int] = set()
    for lots in (start, *held.values()):
        for l in lots:
            if l.txn_id not in seen:
                seen.add(l.txn_id)
                row(l.date)["initial"] += rupees(l.cost_fc, l.cost, l.date)
    for r in run_fifo(inst["id"], txns)[1]:
        if first <= r.sell_date <= last:
            x = row(r.buy_date)
            if r.intraday:           # bought and sold the same day: never held at a close
                cost = rupees(r.cost_fc, r.cost, r.buy_date)
                x["initial"] += cost
                x["peak"] = max(x["peak"], cost, rupees(r.proceeds_fc, r.proceeds, r.sell_date))
            if r.kind not in d.MOVES:
                x["proceeds"] += rupees(r.proceeds_fc, r.proceeds, r.sell_date)

    # the value of each purchase on every trading day it was held
    spans = [(first, first, start, factor[first])]
    spans += [(m, marks[n + 1] if n + 1 < len(marks) else last, held[m], factor[m]) for n, m in enumerate(marks)]
    for a, b, lots, f in spans:
        by_date = defaultdict(float)
        for l in lots:
            by_date[l.date] += l.qty * f
        inside = [a, *[x for x in days if a < x <= b]]
        for bought, qty in by_date.items():
            top = max((qty * prices.at(x) * sbi.at(x) for x in inside if prices.at(x) and sbi.at(x)), default=0.0)
            row(bought)["peak"] = max(rows[bought]["peak"], top)
    end = held[marks[-1]]
    for l in end:
        price, rate = prices.at(last), sbi.at(last)
        if price and rate:
            row(l.date)["closing"] += l.qty * factor[marks[-1]] * price * rate
    for x in rows.values():
        if not closes:
            x["peak"] = x["closing"] = None      # no price known: better blank than wrong

    for t in txns:
        if t["type"] != d.DIVIDEND or _day(t) < first:
            continue
        lots = next((held[m] for m in reversed(marks) if m <= _day(t) and held[m]), None) or start
        total = sum(l.qty for l in lots)
        usd = dividend_usd(t, dep_rate)
        for l in lots:
            row(l.date)["income"] += rupees(usd, _f(t["amount"]) + _f(t.get("fees")), _day(t)) * l.qty / total
    return [rows[k] for k in sorted(rows)]


def account_row(owner: str, instruments: list[dict], txns: list[dict], sbi: Series, dep_rate: float | None, first: str, last: str) -> dict | None:
    """The dollars at the broker, not invested: money sent, less shares bought, plus sales and dividends that stayed."""
    wallet = {i["id"] for i in instruments if i["owner"] == owner and i["asset_class"] == d.CASH}
    shares = {i["id"] for i in instruments if i["owner"] == owner and i["asset_class"] == d.EQUITY and i.get("currency") == "USD"}
    if not wallet:
        return None
    moves, income = defaultdict(float), 0.0
    for t in txns:
        sign = {d.FX_IN: 1, d.FX_OUT: -1}.get(t["type"], 0) if t["instrument_id"] in wallet else \
            {d.BUY: -1, d.SELL: 1, d.DIVIDEND: 1, d.INTEREST: 1}.get(t["type"], 0) if t["instrument_id"] in shares and t.get("kind") not in d.MOVES else 0
        if sign and _day(t) <= last:
            moves[_day(t)] += sign * usd_of(t, dep_rate)
            if t["type"] == d.DIVIDEND and _day(t) >= first:
                income += dividend_usd(t, dep_rate) * (sbi.at(_day(t)) or 0)
    if not moves:
        return None
    bal, points = 0.0, []
    for day in sorted(moves):
        bal += moves[day]
        points.append((day, bal))
    balance = Series(points)
    days = sorted({first, *[x for x in moves if x >= first], *[x for x in sbi.dates if first <= x <= last]})
    worth = [max(balance.at(x) or 0.0, 0.0) * (sbi.at(x) or 0) for x in days]
    peak, closing = max(worth, default=0.0), max(balance.at(last) or 0.0, 0.0) * (sbi.at(last) or 0)
    if peak < 1 and income < 1:
        return None
    return {"bought": min(moves), "initial": None, "peak": peak, "closing": closing, "income": income, "proceeds": None}


def schedule(svc, scope: str | None, settings: dict, year: int, today: date) -> dict:
    """{rows, until, rate, missing, unsure}: every row for the calendar year, and what the reader must know about them."""
    data = svc.portfolio(scope, settings)[1]
    insts, txns = data["instruments"], data["transactions"]
    first, last = f"{year}-01-01", min(date(year, 12, 31), today).isoformat()
    shares = [i for i in insts if i["asset_class"] == d.EQUITY and i.get("currency") == "USD"]
    owners = sorted({i["owner"] for i in shares} | {i["owner"] for i in insts if i["asset_class"] == d.CASH})
    if not owners or first > today.isoformat():
        return {"rows": [], "until": last, "rate": "sbi", "missing": [], "unsure": []}
    ours = {i["id"] for i in insts if i["owner"] in owners}
    oldest = min((to_date(t["date"]) for t in txns if t["instrument_id"] in ours), default=date(year, 1, 1))
    oldest = min([oldest, *[to_date(t["acquired_on"]) for t in txns if t["instrument_id"] in ours and t.get("acquired_on")]])
    symbols = [i["symbol"] for i in shares if i.get("symbol")]
    hist = px.ensure_history(svc.ledger.db, [px.SBI_USD, px.USDINR, *symbols], min(oldest, date(year, 1, 1)) - timedelta(days=10))
    official, market = hist.get(px.SBI_USD) or [], hist.get(px.USDINR) or []
    # SBI's rates are known from January 2020; before that, and if they can't be fetched, the market rate stands in
    start = official[0][0] if official else "9999"
    sbi = Series([p for p in market if p[0] < start] + official)
    fallback = svc.usd_inr()
    rate = deposit_rates(insts, txns, fallback)
    rows, missing = [], []
    for i in shares:
        mine = [t for t in txns if t["instrument_id"] == i["id"]]
        closes = hist.get(i.get("symbol") or "") or []
        for r in share_rows(i, mine, closes, sbi, rate.get(i["owner"]), first, last) if mine else []:
            if r["peak"] is None:
                missing.append(i["name"])
            rows.append({**r, "id": i["id"], "owner": i["owner"], "table": "A3", "name": i["name"], "nature": "Listed company"})
    for o in owners:
        r = account_row(o, insts, txns, sbi, rate.get(o), first, last)
        if r:
            rows.append({**r, "id": 0, "owner": o, "table": "A2", "name": "US broker account (cash)", "nature": "Custodial account"})
    names = {i["name"] for i in shares}
    unsure = sorted({e["name"] for e in due.entries(svc, scope, settings, today) if e["kind"] == "split" and e["name"] in names})
    used = [r["bought"] for r in rows]
    return {"rows": rows, "until": last, "missing": sorted(set(missing)), "unsure": unsure,
            "rate": "sbi" if official and all(u >= start for u in used) else "mixed" if official else "market"}
