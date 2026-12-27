"""Demergers, mergers and transfers within the family: shares that change name or hands without being sold.

Each is recorded as two linked sides (transactions.link): the old holding gives up units and/or cost, and the new one
receives units lot by lot, keeping what was paid and the original purchase dates (`acquired_on`), as Indian tax law
does. Both sides carry the same rupees on the same day, so they cancel out in every total and return.
"""
from __future__ import annotations

import uuid

from . import domain as d
from .analytics.portfolio import EPS, run_fifo
from .ledger import Ledger, ValidationError, _date, _num

ACTIONS = (d.KIND_DEMERGER, d.KIND_MERGER, d.KIND_TRANSFER)


def plan(ledger: Ledger, scope: str | None, iid: int, data: dict) -> dict:
    """{entries for bulk_add, rows for the preview}. `ratio` is new units for each old unit; `cost_pct` (demerger)
    is the share of the cost the company says belongs to the new shares."""
    inst = ledger.instrument(iid, scope)
    action = (data.get("action") or "").lower()
    if action not in ACTIONS:
        raise ValidationError("action must be demerger, merger or transfer")
    if inst["asset_class"] not in d.TRADABLE:
        raise ValidationError("Only shares, funds and commodities can be moved")
    day = _date(data.get("date"))
    txns = [t for t in ledger.load(None)["transactions"] if t["instrument_id"] == iid]
    if any(str(t["date"])[:10] > day and t["type"] in (d.SELL, d.SPLIT, d.BONUS) for t in txns):
        raise ValidationError("There are sales, splits or bonuses after this date; enter the move in date order")
    lots, _, _ = run_fifo(iid, [t for t in txns if str(t["date"])[:10] <= day])
    held = sum(l.qty for l in lots)
    if held <= EPS:
        raise ValidationError(f"No units of {inst['name']} were held on {day}")
    ratio = _num(data.get("ratio")) or (1.0 if action == d.KIND_TRANSFER else 0.0)
    if ratio <= 0:
        raise ValidationError("Enter how many new units you got for each old one")
    share, qty = 1.0, held
    if action == d.KIND_DEMERGER:
        pct = _num(data.get("cost_pct"))
        if pct is None or not 0 <= pct < 100:
            raise ValidationError("Enter the share of the cost that moves, from the company's notice (0 to 99.99%)")
        share = pct / 100
    if action == d.KIND_TRANSFER:
        qty = _num(data.get("quantity")) or held
        if qty > held + 1e-6:
            raise ValidationError(f"Only {held:g} units were held on {day}")

    spec = data.get("new") or {}
    owner = (data.get("to_owner") or inst["owner"]).strip().lower() if action == d.KIND_TRANSFER else inst["owner"]
    if action == d.KIND_TRANSFER and owner == inst["owner"]:
        raise ValidationError("Choose the family member who receives the units")
    name = (spec.get("name") or (inst["name"] if action == d.KIND_TRANSFER else "")).strip()
    if not name:
        raise ValidationError("Enter the new share's name")

    link, rows, left, moved = uuid.uuid4().hex, [], qty, 0.0
    for lot in lots:
        if left <= EPS:
            break
        take = min(lot.qty, left)
        cost, fc = lot.cost * take / lot.qty * share, lot.cost_fc * take / lot.qty * share
        left -= take
        moved += cost
        rows.append({"type": d.BUY, "date": day, "quantity": round(take * ratio, 6), "amount": round(cost, 4),
                     "amount_fc": round(fc, 6) if lot.cost_fc else None, "kind": action, "acquired_on": lot.date, "link": link,
                     "notes": f"From {inst['name']}"})
    total = sum(r["amount"] for r in rows)
    out = {"type": d.SELL, "date": day, "quantity": None if action == d.KIND_DEMERGER else round(qty, 6), "amount": round(total, 4),
           "amount_fc": round(sum(r["amount_fc"] or 0 for r in rows), 6) or None, "kind": action, "link": link, "notes": f"To {name}"}
    existing = ledger.db.one("SELECT * FROM instruments WHERE owner = ? AND asset_class = ? AND LOWER(name) = LOWER(?)",
                             (owner, inst["asset_class"], name))
    keep = ("market", "currency", "sector", "market_cap", "category", "sub_category", "tax_class", "platform")
    if action == d.KIND_TRANSFER:
        keep += ("symbol", "price_source", "last_price", "fmv_2018")
    target = ({"instrument": existing} if existing else
              {"new_instrument": {**{k: inst.get(k) for k in keep if inst.get(k) is not None}, "asset_class": inst["asset_class"],
                                  "name": name, **{k: v for k, v in spec.items() if k in ("symbol", "sector") and v}}})
    return {"entries": [{"instrument": inst, "txns": [out]}, {**target, "owner": owner, "txns": rows}],
            "preview": {"action": action, "from": inst["name"], "to": name, "date": day, "units_before": round(held, 6),
                        "units_received": round(sum(r["quantity"] for r in rows), 6), "cost_moved": round(moved, 2),
                        "cost_left": round(sum(l.cost for l in lots) - moved, 2),
                        "lots": [{"acquired_on": r["acquired_on"], "quantity": r["quantity"], "cost": round(r["amount"], 2)} for r in rows]}}


def record(ledger: Ledger, scope: str | None, iid: int, data: dict) -> dict:
    p = plan(ledger, scope, iid, data)
    ledger.bulk_add(p["entries"][0]["instrument"]["owner"], p["entries"], check_holdings=False)
    return p["preview"]
