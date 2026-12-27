"""Alerts: push subscriptions and the scheduled price scan."""
from __future__ import annotations

import hmac
import os
from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, g, jsonify, request

from .. import markets as mk
from .. import notices, push
from ..ledger import ValidationError
from ..migrations import now_iso

bp = Blueprint("markets_api", __name__)
IST = timezone(timedelta(hours=5, minutes=30))


def L():
    return current_app.extensions["ledger"]


def S():
    return current_app.extensions["services"]


def body() -> dict:
    return request.get_json(silent=True) or {}


# ── alerts and push ──


@bp.get("/push/config")
def push_config():
    return jsonify({"available": push.enabled(), "public_key": push.public_key(), "devices": push.devices(L().db, g.email)})


@bp.post("/push/subscribe")
def push_subscribe():
    if not push.enabled():
        raise ValidationError("Push notifications aren't set up on the server yet")
    try:
        push.subscribe(L().db, g.email, body().get("subscription") or {}, request.headers.get("User-Agent"))
    except ValueError as e:
        raise ValidationError(str(e))
    return jsonify({"devices": push.devices(L().db, g.email)})


@bp.post("/push/unsubscribe")
def push_unsubscribe():
    push.unsubscribe(L().db, g.email, body().get("endpoint"), everywhere=bool(body().get("all")))
    return jsonify({"devices": push.devices(L().db, g.email)})


@bp.post("/push/test")
def push_test():
    n = push.send(L().db, g.email, {"title": "Alerts are on", "body": "You'll hear about big moves in your holdings here.",
                                    "url": "/", "tag": "test"})
    if not n:
        raise ValidationError("No device received it; turn alerts on again on this device")
    return jsonify({"sent": n})


# ── scheduled scan (called by the GitHub Actions workflow, not by people) ──

def market_open(now: datetime | None = None) -> bool:
    t = (now or datetime.now(IST)).astimezone(IST)
    return t.weekday() < 5 and (9, 0) <= (t.hour, t.minute) <= (16, 0)


def scan_owner(owner: str, role: str) -> dict:
    """Alerts for one person's holdings; stores new ones and pushes them if enabled."""
    settings = L().get_settings(owner, role)
    cfg = {**mk.DEFAULT_ALERTS, **(settings.get("marketAlerts") or {})}
    if not cfg["enabled"]:
        return {"owner": owner, "skipped": "alerts off"}
    port, _ = S().portfolio(owner, settings)
    holds = mk.tracked_holdings(port)
    syms = sorted({p["symbol"] for p in holds})
    data = mk.load_market(L(), syms, syms) if syms else {}
    holdings = [{"id": p["id"], "name": p["name"], "symbol": p["symbol"], "metrics": data.get(p["symbol"])} for p in holds]
    fresh = []
    for a in mk.holding_alerts(holdings, cfg, datetime.now(IST).date().isoformat()):
        res = L().db.execute("INSERT OR IGNORE INTO market_alerts (owner, key, kind, symbol, title, body, severity, link, created_at) "
                             "VALUES (?,?,?,?,?,?,?,?,?)", (owner, a["key"], a["kind"], a["symbol"], a["title"], a["body"],
                                                            a["severity"], a["link"], now_iso()))
        if res.rowcount:
            fresh.append(a)
    pushed = 0
    if fresh and cfg["push"]:
        if len(fresh) == 1:
            payload = {"title": fresh[0]["title"], "body": fresh[0]["body"], "url": fresh[0]["link"], "tag": fresh[0]["key"]}
        else:
            payload = {"title": f"{len(fresh)} price alerts", "body": " · ".join(a["title"] for a in fresh[:3]),
                       "url": "/", "tag": "alerts"}
        pushed = push.send(L().db, owner, payload)
        if pushed:
            L().db.execute(f"UPDATE market_alerts SET pushed = 1 WHERE owner = ? AND key IN ({','.join('?' * len(fresh))})",
                           [owner, *[a["key"] for a in fresh]])
    return {"owner": owner, "new_alerts": len(fresh), "pushed": pushed}


def _job_allowed() -> bool:
    """The scheduled jobs' guard: the X-Job-Token header equals the JOB_TOKEN environment variable (constant-time);
    with no JOB_TOKEN set, nothing is allowed."""
    token = os.environ.get("JOB_TOKEN") or ""
    given = request.headers.get("X-Job-Token") or ""
    return bool(token) and hmac.compare_digest(token.encode(), given.encode())


def _job_result(results: list[dict]):
    """What happened, without saying to whom: the workflow's log can be read by anyone who can see the repository."""
    return jsonify({"at": now_iso(), "people": [{k: v for k, v in r.items() if k != "owner"} for r in results]})


@bp.post("/jobs/market-scan")
def market_scan():
    if not _job_allowed():
        return jsonify({"error": "Not allowed"}), 403
    if not market_open() and not request.args.get("force"):
        return jsonify({"skipped": "market closed"})
    S().refresh_prices(None, force=True)  # keeps every holding's price current as well
    directory = current_app.extensions["directory"]
    owners = {r["owner"] for r in L().db.query("SELECT DISTINCT owner FROM instruments")}
    results = [scan_owner(o, directory.role(o) or "user") for o in sorted(owners)]
    return _job_result(results)


@bp.post("/jobs/daily-digest")
def daily_digest():
    """The morning reminder (.github/workflows/daily-digest.yml), for each person who turned it on."""
    if not _job_allowed():
        return jsonify({"error": "Not allowed"}), 403
    now = datetime.now(IST)
    if now.hour not in notices.HOURS and not request.args.get("force"):
        return jsonify({"skipped": "not the time"})
    directory = current_app.extensions["directory"]
    results, owners = [], push.owners(L().db)
    if owners:
        S().refresh_prices(None)       # also looks for new splits and dividends
    for owner in owners:
        try:
            results.append(notices.digest_owner(S(), push, owner, directory.role(owner), now.date()))
        except Exception as e:  # noqa: BLE001 — one person's failure must not stop everyone else's reminder
            print(f"[digest] {owner}: {e!r}")
            results.append({"owner": owner, "error": "reminder failed"})
    return _job_result(results)
