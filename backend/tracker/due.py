"""What needs the owner: one list, read by the app's Review page and by the morning reminder, so they never disagree.

- `entries`: what should have happened and isn't recorded yet (tracker/smart.py, tracker/corporate.py).
- `todo`: those entries, advance tax, premiums and balances gone stale, around the jobs `analytics.answers` finds.
"""
from __future__ import annotations

from datetime import date, timedelta

from . import assets, corporate, rates, smart
from . import domain as d
from . import prices as px
from .analytics.overview import _day, _money
from .analytics.portfolio import to_date

TAX_NOTICE = 14          # days before an advance tax date
PREMIUM_NOTICE = 30      # days before a premium
LAST_CALL = 3            # days before it, reminded again
BALANCE_STALE = 60       # days


def market_events(svc, scope: str | None) -> tuple[dict, dict, list]:
    """(events, closes, USD/INR) for the shares held, from what is stored; only the daily refresh asks the network."""
    data = svc.ledger.load(scope)
    symbols = sorted({i["symbol"] for i in data["instruments"] if i.get("symbol") and i["asset_class"] in (d.EQUITY, d.COMMODITY)})
    events = px.stored_events(svc.ledger.db, symbols)
    if not events:
        return {}, {}, []
    start = min(to_date(t["date"]) for t in data["transactions"]) - timedelta(days=7)
    closes = px._stored(svc.ledger.db, sorted({s for s, e in events.items() if any(x["kind"] == "split" for x in e)} | {px.USDINR}), start)
    return events, closes, closes.get(px.USDINR) or []


def with_units(db, inst: dict, e: dict) -> dict:
    """A fund purchase needs units: the amount less stamp duty at the first NAV on or after its day."""
    if inst["asset_class"] not in (d.MUTUAL_FUND, d.NPS) or e["type"] not in (d.BUY, d.SELL) or e.get("quantity"):
        return e
    navs = []
    if inst.get("symbol"):
        day = date.fromisoformat(e["date"])
        hist = px.history_fast(db, [inst["symbol"]], day - timedelta(days=5)).get(inst["symbol"], [])
        navs = [(x, v) for x, v in hist if e["date"] <= x <= (day + timedelta(days=6)).isoformat() and v]
    if not navs:
        return {**e, "wait": "Waiting for the NAV of this day" if inst.get("symbol") else "Enter the units"}
    day, nav = navs[0]
    duty = 1 - smart.STAMP_DUTY if e["type"] == d.BUY and inst["asset_class"] == d.MUTUAL_FUND else 1
    return {**e, "date": day, "quantity": round(e["amount"] * duty / nav, 3), "nav": nav}


def entries(svc, scope: str | None, settings: dict, today: date) -> list[dict]:
    """Everything expected, oldest first. A due row's `entry` is ready to save, or has `wait` saying what it lacks."""
    port, data = svc.portfolio(scope, settings)
    skipped = set(settings.get("expectedSkipped") or [])
    rows = smart.expected(data["instruments"], data["transactions"], svc.ledger.sips(scope), port["positions"], today, skipped)
    events, closes, fx = svc._memo("market_events", scope, fn=lambda: market_events(svc, scope))
    rows += corporate.expected(data["instruments"], data["transactions"], events, closes, fx, svc.usd_inr(), today, skipped)
    insts = {i["id"]: i for i in data["instruments"]}
    for e in rows:
        if e["due"]:
            e["entry"] = with_units(svc.ledger.db, insts[e["instrument_id"]], e["entry"])
    return sorted(rows, key=lambda e: (e["date"], e["name"], e["id"]))


def advance_tax(tax: dict | None, settings: dict, today: date) -> dict | None:
    """The next instalment, from two weeks before it. The app sees only investments, so this is the most it could be:
    tax already cut at source comes off, and the tax on a salary is the employer's to pay."""
    month, dom, share = next((x for x in rates.ADVANCE_TAX if 0 <= (date(today.year, x[0], x[1]) - today).days <= TAX_NOTICE), (0, 0, 0))
    age = (settings.get("retirementPlan") or {}).get("current_age") if isinstance(settings.get("retirementPlan"), dict) else None
    if not month or not tax or float(age or 0) >= rates.ADVANCE_TAX_AGE:
        return None
    each = [p["total"] for p in tax["people"]] if tax.get("people") else [tax["estimate"]["total"]]
    due = sum(t * share for t in each if t >= rates.ADVANCE_TAX_MIN)
    if due <= 0:
        return None
    day = date(today.year, month, dom)
    return {"id": f"advance-tax:{day.isoformat()}", "title": f"Advance tax is due {_day(day.isoformat(), today)}",
            "detail": f"Up to {_money(due)} on your investments, less tax already cut", "link": "/tax", "value": due}


def owned(ledger, scope: str | None, today: date) -> tuple[list[dict], list[dict]]:
    """(premiums due within a month, bank balances not looked at for two)."""
    dues, stale = [], []
    for a in assets.listing(ledger, scope, today)["rows"]:
        policy = a["kind"] == "insurance"
        if policy and a["status"] != "active":
            continue                                   # a lapsed or matured policy has no premium to pay
        if a["due_date"] and (to_date(a["due_date"]) - today).days <= PREMIUM_NOTICE:
            left, key = (to_date(a["due_date"]) - today).days, f"premium:{a['id']}:{a['due_date']}"
            when = "was due" if left < 0 else "is due"
            if policy:
                detail = "Paid? Mark it paid" if left < 0 else "Mark paid once it is"
            else:
                detail = "Paid? Set the next date" if left < 0 else a["kind_label"]
            dues.append({"id": key, "keys": [key] + ([f"{key}:last"] if left <= LAST_CALL else []),
                         "title": f"{a['name']} {when} {'today' if left == 0 else _day(a['due_date'], today)}",
                         "detail": detail, "link": "/insurance" if policy else "/own"})
        elif a["kind"] == "bank" and a["stale_days"] > BALANCE_STALE:
            stale.append({"id": f"balance:{a['id']}", "title": f"{a['name']}: is the balance still right?",
                          "detail": f"Last updated {a['stale_days']} days ago", "link": "/own"})
    return dues, stale


def todo(svc, scope: str | None, settings: dict, tax: dict | None, found: list[dict], today: date) -> list[dict]:
    """The whole list, most pressing first. `keys` are what a reminder remembers having sent (else the id)."""
    rows = [e for e in entries(svc, scope, settings, today) if e["due"] and not e["entry"].get("wait")]
    splits = {e["instrument_id"]: e for e in rows if e["kind"] == "split"}
    out = [x for x in [advance_tax(tax, settings, today)] if x]
    dues, stale = owned(svc.ledger, scope, today)
    out += dues
    if rows:
        names = list(dict.fromkeys(e["name"] for e in rows))
        first = next(iter(splits.values()), None)
        out.append({"id": "due", "keys": [f"due:{e['id']}" for e in rows], "link": "/add",
                    "title": f"{len(rows)} entr{'y' if len(rows) == 1 else 'ies'} to confirm",
                    "detail": f"{first['name']} looks lower than it is until you do" if first
                    else ", ".join(names[:2]) + (" and more" if len(names) > 2 else "")})
    # a share whose split isn't entered only seems to have fallen, so nobody is asked to review the loss
    out += [t for t in found if not any(t["id"] in (f"review:{i}", f"concentration:{i}") for i in splits)]
    return out + stale
