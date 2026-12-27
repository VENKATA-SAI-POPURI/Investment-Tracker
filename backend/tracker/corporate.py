"""Splits, bonuses and dividends the price source knows about and the ledger doesn't: offered under "Did these happen?".

Until a split or bonus is entered, a share seems to lose value on its ex-date, because the price is in new shares and
the quantity still in old ones. Nothing is ever saved without a yes. The source reports a bonus as a split, so for an
Indian share the owner says which it was; tax differs (bonus shares cost nothing and are held from their own date).
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, timedelta
from fractions import Fraction

from . import domain as d
from . import rates
from .analytics.history import Series
from .analytics.portfolio import EPS, run_fifo, to_date

DIVIDEND_BACK = 100                      # days: older missing dividends are not asked about
PAID_AFTER = {"INR": 30, "USD": 14}      # days from the ex-date until the money is normally there
FACE_VALUE = (5.0, 10.0)                 # a 1:4 or 1:9 bonus is rare; a face value cut from 10 to 2 or 1 is not


def _f(v) -> float:
    return float(v or 0)


def _units(txns: list[dict], before: str) -> float:
    """Units held when trading opened on `before`: what was bought on the ex-date itself doesn't count."""
    return sum(l.qty for l in run_fifo(0, [t for t in txns if str(t["date"])[:10] < before])[0])


def _match(events: list[dict], txns: list[dict], types: tuple, before: int, after: int) -> list[dict]:
    """The events with no entry of these types near their ex-date. One entry stands for one event."""
    free = sorted((t for t in txns if t["type"] in types), key=lambda t: str(t["date"]))
    out = []
    for e in events:
        ex = to_date(e["date"])
        hit = next((t for t in free if -before <= (to_date(t["date"]) - ex).days <= after), None)
        if hit:
            free.remove(hit)
        else:
            out.append(e)
    return out


def _in_new_units(txns: list[dict], splits: list[dict], split: dict, closes: list, usd: bool) -> bool:
    """Were the purchases before `split` already entered in the shares that followed it? A holding copied from the
    broker's page is. Past closes are restated for every split since, so the price paid tells: in old shares it is
    the restated close times all later splits, and each split already counted takes its own factor out."""
    prices, counted, raw = Series(closes), 0.0, 0.0
    for t in txns:
        day, qty = str(t["date"])[:10], _f(t["quantity"])
        if t["type"] != d.BUY or t.get("kind") or qty <= EPS or day >= split["date"]:
            continue
        paid, close = _f(t["amount_fc"] if usd else t["amount"]) / qty, prices.at(day)
        later = [s for s in splits if s["date"] > day]
        if not paid or not close or not later:
            continue
        ratio = math.log(paid / close)
        # k = how many of the later splits these units already include
        k = min(range(len(later) + 1), key=lambda n: abs(ratio - sum(math.log(s["value"]) for s in later[n:])))
        if later.index(split) < k:
            counted += _f(t["amount"])
        else:
            raw += _f(t["amount"])
    return counted > raw


def ratio_text(factor: float, bonus: bool) -> str:
    """1.5 → 1:2 bonus (one new for two held) or 3-for-2 split."""
    f = Fraction(factor).limit_denominator(100)
    return f"{f.numerator - f.denominator}:{f.denominator} bonus" if bonus else f"{f.numerator}-for-{f.denominator} split"


def expected(instruments: list[dict], txns: list[dict], events: dict[str, list[dict]], closes: dict[str, list], fx: list,
             usd_inr: float | None, today: date, skipped: set[str] = frozenset()) -> list[dict]:
    """The missing splits (one at a time for each share, oldest first) and dividends, shaped like `smart.expected`."""
    by = defaultdict(list)
    for t in txns:
        by[t["instrument_id"]].append(t)
    rate_on = Series(fx)
    out = []
    for i in instruments:
        ts, evs = by[i["id"]], events.get(i.get("symbol") or "") or []
        if not ts or not evs or i["asset_class"] not in (d.EQUITY, d.COMMODITY):
            continue
        usd = i.get("currency") == "USD"
        splits = [e for e in evs if e["kind"] == "split" and e["date"] <= today.isoformat()]

        def row(kind: str, ex: str, day: date, entry: dict, **more) -> dict:
            return {"id": f"{kind}:{i['id']}:{ex}", "kind": kind, "owner": i["owner"], "instrument_id": i["id"], "name": i["name"],
                    "asset_class": i["asset_class"], "date": day.isoformat(), "due": day <= today, "amount": entry["amount"],
                    "entry": {"date": day.isoformat(), **entry}, **more}

        # bonus shares are sometimes entered as a purchase for nothing
        done = [{**t, "type": d.BONUS} if t["type"] == d.BUY and not _f(t["amount"]) and not t.get("kind") else t for t in ts]
        missing = [s for s in _match(splits, done, d.CORPORATE_ACTIONS, 10, 60) if f"split:{i['id']}:{s['date']}" not in skipped
                   and _units(ts, s["date"]) > EPS and not _in_new_units(ts, splits, s, closes.get(i["symbol"]) or [], usd)]
        if missing:
            s = missing[0]
            held, factor = _units(ts, s["date"]), s["value"]
            can_bonus = i["asset_class"] == d.EQUITY and not usd and factor > 1
            new = math.floor(held * (factor - 1) + 1e-6)       # a part of a bonus share is paid in cash
            texts = {d.SPLIT: ratio_text(factor, False), **({d.BONUS: ratio_text(factor, True)} if can_bonus and new else {})}
            typ = d.BONUS if d.BONUS in texts and factor not in FACE_VALUE else d.SPLIT
            out.append(row("split", s["date"], to_date(s["date"]), {"type": typ, "amount": 0.0, "quantity": new if typ == d.BONUS else factor},
                           options={d.BONUS: new, d.SPLIT: factor}, choices=[{"type": k, "text": texts[k]} for k in (d.BONUS, d.SPLIT) if k in texts],
                           before=round(held, 4), after=round(held * factor if typ == d.SPLIT else held + new, 4)))

        if i["asset_class"] != d.EQUITY:
            continue
        paid = [e for e in evs if e["kind"] == "dividend" and e["date"] <= today.isoformat()]
        for e in _match(paid, ts, (d.DIVIDEND,), 5, 75):
            ex = to_date(e["date"])
            if (today - ex).days > DIVIDEND_BACK or f"dividend:{i['id']}:{e['date']}" in skipped:
                continue
            # the amount is in today's shares; so must the units be
            units = _units(ts, e["date"])
            for s in missing:
                units *= s["value"] if s["date"] <= e["date"] else 1.0
            for s in splits:
                units *= s["value"] if s["date"] > e["date"] else 1.0
            gross = units * e["value"]
            day = ex + timedelta(days=PAID_AFTER["USD" if usd else "INR"])
            if usd:
                rate = rate_on.at(min(day, today).isoformat()) or usd_inr
                if gross < 0.01 or not rate:
                    continue
                cut = round(gross * rates.US_DIVIDEND_TAX, 2)
                net = round(gross - cut, 2)
                out.append(row("dividend", e["date"], day, {"type": d.DIVIDEND, "amount": round(net * rate, 2), "amount_fc": net,
                                                            "fees": round(cut * rate, 2)}, amount_fc=net, tax_fc=cut))
            elif gross >= 1:
                out.append(row("dividend", e["date"], day, {"type": d.DIVIDEND, "amount": round(gross, 2)}))
    return out
