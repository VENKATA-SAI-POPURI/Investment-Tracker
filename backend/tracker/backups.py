"""Automatic backups of everything the family typed or imported.

A compressed copy is kept inside the database once a day (the last 14 days, then one a month for a year), which
undoes mistakes; downloading one now and then keeps a copy safe if the database itself is lost. Market prices and
other data the app can fetch again are left out.
"""
from __future__ import annotations

import base64
import gzip
import io
import json
import threading
from datetime import date

from .db import Database
from .migrations import now_iso

# Parents before children, so a restore can put rows back in order
TABLES = ("instruments", "transactions", "cash_movements", "goals", "sip_plans", "assets", "asset_values", "user_settings",
          "action_log", "kpi_snapshots", "watchlist")
KEEP_DAYS, KEEP_MONTHS = 14, 12
MAX_BYTES = 150 * 1024 * 1024       # unpacked; a tiny file can be made to unpack into gigabytes
_lock = threading.Lock()


class BadBackup(ValueError):
    pass


def dump(db: Database) -> tuple[bytes, int]:
    data = {t: db.query(f"SELECT * FROM {t}") for t in TABLES}
    rows = sum(len(v) for v in data.values())
    return gzip.compress(json.dumps({"format": 1, "at": now_iso(), "tables": data}, separators=(",", ":"), default=str).encode()), rows


def take(db: Database) -> int:
    blob, rows = dump(db)
    bid = db.execute("INSERT INTO backups (at, rows, bytes, data) VALUES (?, ?, ?, ?)",
                     (now_iso(), rows, len(blob), base64.b64encode(blob).decode())).lastrowid
    _prune(db)
    return bid


def listing(db: Database) -> list[dict]:
    return db.query("SELECT id, at, rows, bytes FROM backups ORDER BY at DESC, id DESC")


def daily(db: Database) -> int | None:
    """Take today's backup if there isn't one yet."""
    with _lock:
        last = db.one("SELECT MAX(at) AS at FROM backups")["at"]
        if last and str(last)[:10] >= now_iso()[:10]:
            return None
        return take(db)


def _prune(db: Database):
    rows, keep, months = listing(db), set(), {}
    for r in rows:
        day = str(r["at"])[:10]
        if (date.fromisoformat(now_iso()[:10]) - date.fromisoformat(day)).days < KEEP_DAYS:
            keep.add(r["id"])
        months.setdefault(day[:7], r["id"])           # newest of each month
    keep |= {months[m] for m in sorted(months, reverse=True)[:KEEP_MONTHS]}
    gone = [("DELETE FROM backups WHERE id = ?", (r["id"],)) for r in rows if r["id"] not in keep]
    if gone:
        db.batch(gone)


def load(db: Database, bid: int) -> bytes | None:
    row = db.one("SELECT data FROM backups WHERE id = ?", (bid,))
    return base64.b64decode(row["data"]) if row else None


def restore(db: Database, blob: bytes) -> dict:
    """Replace everything with the backup, in one step (all of it or none). Today's state is backed up first."""
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(blob)) as f:
            raw = f.read(MAX_BYTES + 1)
        assert len(raw) <= MAX_BYTES
        data = json.loads(raw)
        tables = data["tables"]
        assert data["format"] == 1 and isinstance(tables["transactions"], list)
    except Exception:
        raise BadBackup("This file isn't a backup made by this app")
    before = take(db)
    stmts = [(f"DELETE FROM {t}", None) for t in reversed(TABLES)]
    for t in TABLES:
        known = set(db.columns(t))
        for r in tables.get(t) or []:
            cols = [c for c in r if c in known]
            stmts.append((f"INSERT INTO {t} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", [r[c] for c in cols]))
    db.batch(stmts)
    return {"restored_from": data["at"], "rows": sum(len(v) for v in tables.values()), "undo_id": before}
