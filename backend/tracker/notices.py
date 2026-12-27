"""The morning reminder: one push naming what newly needs doing, taken from the same to-do list the app shows.

Each thing is sent once: a push that reached a device is recorded in `action_log.pushed_at`. A thing that can come
back (a tax step, a data problem) is recorded with its month, so it can be sent again in a later month. GitHub starts
the job hours late or not at all, so it is asked for many times a day: the first run after 8 in the morning sends, and
the rest of that day is quiet."""
from __future__ import annotations

from datetime import date

from .migrations import now_iso

MAX_ITEMS = 3
ONE_OFF = ("fd:maturing:", "due:", "premium:", "advance-tax:")     # belongs to one date, so once is enough
HOURS = range(8, 21)            # in India


def log_id(key: str, today: date) -> str:
    return f"todo:{key}" + ("" if key.startswith(ONE_OFF) else f":{today:%Y-%m}")


def keys(item: dict, today: date) -> list[str]:
    return [log_id(k, today) for k in item.get("keys") or [item["id"]]]


def payload(items: list[dict]) -> dict | None:
    if not items:
        return None
    if len(items) == 1:
        return {"title": items[0]["title"], "body": items[0].get("detail") or "", "url": "/add" if items[0]["id"] == "due" else "/", "tag": "todo"}
    return {"title": f"{len(items)} things need you", "body": "\n".join(i["title"] for i in items), "url": "/", "tag": "todo"}


def digest_owner(svc, push_mod, owner: str, role: str | None, today: date | None = None) -> dict:
    """Up to three to-dos never sent before, as one push. An admin's list covers the whole family, as their Home does.
    Nothing is recorded unless a device received it. Returns {owner, new, pushed} or {owner, skipped}."""
    if not role:
        return {"owner": owner, "skipped": "not a member"}
    today = today or date.today()
    settings = svc.ledger.get_settings(owner, role)
    if (settings.get("marketAlerts") or {}).get("digest") is not True:
        return {"owner": owner, "skipped": "reminders off"}
    todo = [i for i in svc.answers(owner if role == "user" else None, settings)["todo"] if not i["id"].startswith("flow:")]
    db, sent_today = svc.ledger.db, f"sent:{today.isoformat()}"
    sent_before = {r["id"] for r in db.query("SELECT id FROM action_log WHERE owner = ? AND pushed_at IS NOT NULL", (owner,))}
    if sent_today in sent_before:
        return {"owner": owner, "skipped": "sent today"}
    fresh = [i for i in todo if set(keys(i, today)) - sent_before][:MAX_ITEMS]
    pushed = push_mod.send(db, owner, payload(fresh)) if fresh else 0
    if pushed:
        rows = [(k, i["title"]) for i in fresh for k in keys(i, today)] + [(sent_today, "Reminder")]
        db.batch([("DELETE FROM action_log WHERE owner = ? AND id LIKE 'sent:%'", (owner,)),
                  *[("INSERT INTO action_log (owner, id, title, first_seen, pushed_at) VALUES (?,?,?,?,?) "
                     "ON CONFLICT (owner, id) DO UPDATE SET pushed_at = excluded.pushed_at",
                     (owner, k, title, today.isoformat(), now_iso())) for k, title in rows]])
    return {"owner": owner, "new": len(fresh), "pushed": pushed}
