"""What the family owns and owes outside its investments: bank balances, property, insurance and loans.

They count in net worth but never in returns, targets or the market comparison. A loan with a rate and an EMI pays
itself down month by month from the last figure saved, so it needs no upkeep.
"""
from __future__ import annotations

from datetime import date

from .analytics.portfolio import add_months, to_date
from .ledger import Ledger, NotFound, ValidationError, _date, _num
from .migrations import now_iso

KINDS = {"bank": "Bank balance", "property": "Property", "insurance": "Insurance", "other": "Other", "loan": "Loan"}


def value_on(a: dict, day: date) -> float:
    """What the asset is worth, or what the loan still owes, on `day`."""
    v, start = float(a["value"] or 0), to_date(a["as_of"])
    if a["kind"] != "loan" or not a.get("emi"):
        return v
    r, k = float(a.get("rate") or 0) / 1200, 1
    while v > 0 and k <= 600 and add_months(start, k) <= day:
        v = max(v * (1 + r) - float(a["emi"]), 0.0)
        k += 1
    return v


def loan_ends(a: dict) -> str | None:
    """The month a loan is paid off, or None when it has no EMI or the EMI doesn't cover the interest."""
    if a["kind"] != "loan" or not a.get("emi") or float(a["value"] or 0) * float(a.get("rate") or 0) / 1200 >= float(a["emi"]):
        return None
    v, r, k = float(a["value"] or 0), float(a.get("rate") or 0) / 1200, 0
    while v > 0.5 and k < 600:
        v = v * (1 + r) - float(a["emi"])
        k += 1
    return add_months(to_date(a["as_of"]), k).isoformat()


def listing(ledger: Ledger, scope: str | None, today: date) -> dict:
    w, p = ledger._where(scope)
    rows = ledger.db.query(f"SELECT * FROM assets WHERE {w} ORDER BY kind, name", p)
    out = [{**{k: a[k] for k in ("id", "owner", "kind", "name", "as_of", "rate", "emi", "cover", "due_date", "notes")},
            "kind_label": KINDS[a["kind"]], "value": round(value_on(a, today), 2), "saved_value": a["value"], "ends": loan_ends(a),
            "stale_days": (today - to_date(a["as_of"])).days} for a in rows]
    owned = sum(a["value"] for a in out if a["kind"] != "loan")
    owed = sum(a["value"] for a in out if a["kind"] == "loan")
    return {"rows": out, "owned": round(owned, 2), "owed": round(owed, 2)}


def save(ledger: Ledger, owner: str, scope: str | None, data: dict, aid: int | None = None) -> dict:
    cur = _row(ledger, aid, scope) if aid else {}
    kind = data.get("kind", cur.get("kind"))
    if kind not in KINDS:
        raise ValidationError("kind must be one of " + ", ".join(KINDS))
    name = str(data.get("name", cur.get("name")) or "").strip()
    if not name:
        raise ValidationError("name is required")
    row = {"kind": kind, "name": name}
    for k in ("value", "rate", "emi", "cover"):
        row[k] = _num(data[k]) if k in data else cur.get(k)
        if row[k] is not None and row[k] < 0:
            raise ValidationError(f"{k} cannot be negative")
    if row["value"] is None:
        raise ValidationError("Enter what it is worth" if kind != "loan" else "Enter how much is still owed")
    today = date.today().isoformat()
    row["as_of"] = _date(data["as_of"]) if data.get("as_of") else today if "value" in data or not aid else cur["as_of"]
    due = data.get("due_date", cur.get("due_date"))
    row["due_date"] = _date(due, "due date") if due else None
    row["notes"] = data.get("notes", cur.get("notes"))
    ts = now_iso()
    if aid:
        ledger.db.execute(f"UPDATE assets SET {', '.join(f'{k} = ?' for k in row)}, updated_at = ? WHERE id = ?", [*row.values(), ts, aid])
    else:
        cols = ["owner", *row, "created_at", "updated_at"]
        aid = ledger.db.execute(f"INSERT INTO assets ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                                [owner, *row.values(), ts, ts]).lastrowid
    ledger.db.execute("INSERT OR REPLACE INTO asset_values (asset_id, date, value) VALUES (?, ?, ?)", (aid, row["as_of"], row["value"]))
    ledger._bump()
    return _row(ledger, aid, scope)


def delete(ledger: Ledger, aid: int, scope: str | None):
    _row(ledger, aid, scope)
    ledger.db.batch([("DELETE FROM asset_values WHERE asset_id = ?", (aid,)), ("DELETE FROM assets WHERE id = ?", (aid,))])
    ledger._bump()


def _row(ledger: Ledger, aid: int, scope: str | None) -> dict:
    w, p = ledger._where(scope)
    row = ledger.db.one(f"SELECT * FROM assets WHERE id = ? AND {w}", [aid, *p])
    if not row:
        raise NotFound("Not found")
    return row
