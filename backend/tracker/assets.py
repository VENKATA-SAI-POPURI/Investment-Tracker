"""What the family owns and owes outside its investments: bank balances, property, insurance and loans.

They count in net worth but never in returns, targets or the market comparison. A loan with a rate and an EMI pays
itself down month by month from the last figure saved, so it needs no upkeep. An insurance asset is a policy record
(Phase 5, contract B): what it covers, what it costs and when the next premium falls due; its `value` is the surrender
value, which term, health and vehicle cover do not have.
"""
from __future__ import annotations

from datetime import date

from .analytics.portfolio import add_months, to_date
from .ledger import Ledger, NotFound, ValidationError, _date, _num
from .migrations import now_iso

KINDS = {"bank": "Bank balance", "property": "Property", "insurance": "Insurance", "other": "Other", "loan": "Loan"}
POLICY_TYPES = {"health": "Health", "term": "Term life", "life": "Life (endowment/ULIP)", "vehicle": "Vehicle", "other": "Other"}
POLICY_STATUS = ("active", "lapsed", "matured")
FREQUENCY_MONTHS = {"monthly": 1, "quarterly": 3, "half-yearly": 6, "yearly": 12}
POLICY_TEXT = ("insurer", "policy_no", "covers", "nominee")           # free text, optional
POLICY_FIELDS = ("type", *POLICY_TEXT, "premium", "frequency", "ends", "status")
DUE_WINDOW = 60                                                        # days: a premium due within this is listed on /insurance
INSURANCE_NOTE = ("Totals count active policies only: a lapsed policy's cover is not cover you have. Mark paid moves the "
                  "next due date on by one premium period from the due date, not from today, so paying a few days late "
                  "does not move the anniversary.")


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


def premium_year(a: dict) -> float:
    """What a year of premiums costs: the premium × the number of periods in a year (0 when none is set)."""
    if a.get("kind") != "insurance" or not a.get("premium"):
        return 0.0
    return round(float(a["premium"]) * 12 / FREQUENCY_MONTHS.get(a.get("frequency") or "yearly", 12), 2)


def _policy_fields(a: dict, today: date) -> dict:
    """The Phase 5 fields of a listing row: real on a policy, null (and 0) on every other kind."""
    if a["kind"] != "insurance":
        return {**{k: None for k in POLICY_FIELDS}, "type_label": None, "premium_year": 0.0, "days_to_due": None}
    typ, status, freq = a.get("type") or "other", a.get("status") or "active", a.get("frequency") or "yearly"
    return {"type": typ, "type_label": POLICY_TYPES.get(typ, POLICY_TYPES["other"]), "status": status, "frequency": freq,
            **{k: a.get(k) for k in POLICY_TEXT}, "premium": a.get("premium"), "ends": a.get("ends"),
            "premium_year": premium_year({**a, "frequency": freq}),
            "days_to_due": (to_date(a["due_date"]) - today).days if a.get("due_date") else None}


def listing(ledger: Ledger, scope: str | None, today: date) -> dict:
    rows = ledger._mine("assets", scope)
    out = [{**{k: a[k] for k in ("id", "owner", "kind", "name", "as_of", "rate", "emi", "cover", "due_date", "notes")},
            "kind_label": KINDS[a["kind"]], "value": round(value_on(a, today), 2), "saved_value": a["value"],
            "stale_days": (today - to_date(a["as_of"])).days, **_policy_fields(a, today),
            "ends": loan_ends(a) if a["kind"] == "loan" else a.get("ends") if a["kind"] == "insurance" else None} for a in rows]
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
        if kind != "insurance":
            raise ValidationError("Enter what it is worth" if kind != "loan" else "Enter how much is still owed")
        row["value"] = 0.0        # a surrender value is the exception, not the rule: term, health and vehicle cover have none
    today = date.today().isoformat()
    row["as_of"] = _date(data["as_of"]) if data.get("as_of") else today if "value" in data or not aid else cur["as_of"]
    due = data.get("due_date", cur.get("due_date"))
    row["due_date"] = _date(due, "due date") if due else None
    row["notes"] = data.get("notes", cur.get("notes"))
    row.update(_policy(kind, data, cur))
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


def _policy(kind: str, data: dict, cur: dict) -> dict:
    """The policy columns to store: validated on an insurance asset, cleared on every other kind."""
    if kind != "insurance":
        return {k: None for k in POLICY_FIELDS}
    out = {}
    typ = data.get("type", cur.get("type")) or "other"
    if typ not in POLICY_TYPES:
        raise ValidationError("type must be one of " + ", ".join(POLICY_TYPES))
    out["type"] = typ
    for k in POLICY_TEXT:
        v = data.get(k, cur.get(k))
        out[k] = (str(v).strip() or None) if v is not None else None
    out["premium"] = _num(data["premium"]) if "premium" in data else cur.get("premium")
    if out["premium"] is not None and out["premium"] < 0:
        raise ValidationError("premium cannot be negative")
    freq = data.get("frequency", cur.get("frequency")) or "yearly"
    if freq not in FREQUENCY_MONTHS:
        raise ValidationError("frequency must be one of " + ", ".join(FREQUENCY_MONTHS))
    out["frequency"] = freq
    ends = data.get("ends", cur.get("ends"))
    out["ends"] = _date(ends, "ends") if ends else None
    status = data.get("status", cur.get("status")) or "active"
    if status not in POLICY_STATUS:
        raise ValidationError("status must be one of " + ", ".join(POLICY_STATUS))
    out["status"] = status
    return out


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


# ── insurance (Phase 5, contract B) ──
def insurance_view(ledger: Ledger, scope: str | None, today: date) -> dict:
    """Insurance (contract B): the policies in scope, the cover and premiums the active ones add up to, and the
    premiums due within 60 days (overdue included)."""
    rows = [a for a in listing(ledger, scope, today)["rows"] if a["kind"] == "insurance"]
    rows.sort(key=lambda a: (a["status"] != "active", a["due_date"] is None, a["due_date"] or "", a["name"].lower(), a["id"]))
    active = [a for a in rows if a["status"] == "active"]
    due = sorted([{**a, "days_left": a["days_to_due"]} for a in active if a["days_to_due"] is not None and a["days_to_due"] <= DUE_WINDOW],
                 key=lambda a: (a["due_date"], a["id"]))
    return {"policies": rows,
            "life_cover": round(sum(float(a["cover"] or 0) for a in active if a["type"] in ("term", "life")), 2),
            "health_cover": round(sum(float(a["cover"] or 0) for a in active if a["type"] == "health"), 2),
            "premiums_year": round(sum(a["premium_year"] for a in active), 2),
            "active": len(active), "total": len(rows), "due": due, "note": INSURANCE_NOTE}


def mark_paid(ledger: Ledger, aid: int, scope: str | None, today: date) -> dict:
    """Move an insurance policy's next due date on by one premium period from the due date (contract B): paying a few
    days late does not move the anniversary. Value and as_of are left alone."""
    cur = _row(ledger, aid, scope)
    if cur["kind"] != "insurance":
        raise ValidationError("Only an insurance policy has a premium to mark paid")
    if not cur.get("due_date"):
        raise ValidationError("Set the next due date first")
    nxt = add_months(to_date(cur["due_date"]), FREQUENCY_MONTHS.get(cur.get("frequency") or "yearly", 12))
    ledger.db.execute("UPDATE assets SET due_date = ?, updated_at = ? WHERE id = ?", [nxt.isoformat(), now_iso(), aid])
    ledger._bump()
    return _row(ledger, aid, scope)
