"""What the app sends to a phone: price alerts during market hours and the morning reminder."""
from datetime import date, datetime, timedelta

import pytest
from conftest import ADMIN, USER, auth
from test_api import buy

from tracker import markets as mk
from tracker import notices, push
from tracker import prices as px
from tracker.api import markets_api
from tracker.analytics import signals as sg

JOB = {"X-Job-Token": "test-job-token"}
TODAY = date(2026, 11, 14)


def series(start: float, daily: list[float]) -> list[tuple[str, float]]:
    """Daily closes ending yesterday, from a start price and day-on-day % moves."""
    first, p = date.today() - timedelta(days=len(daily) + 1), start
    out = [(first.isoformat(), p)]
    for n, r in enumerate(daily, start=1):
        p *= 1 + r / 100
        out.append(((first + timedelta(days=n)).isoformat(), round(p, 4)))
    return out


def only(run):
    assert "@" not in str(run)             # the workflow's log is public: nobody's email in it
    return run["people"][0]


def subscribe(app, owner):
    push.subscribe(app.extensions["db"], owner, {"endpoint": f"https://fcm.googleapis.com/fcm/send/{owner}", "keys": {"p256dh": "k", "auth": "a"}}, "test")


def reminders(client, h, on):
    r = client.put("/api/settings/marketAlerts", headers=h, json={"value": {"enabled": True, "digest": on}})
    assert r.status_code == 200 and r.json["value"]["digest"] is on


@pytest.mark.parametrize("path", ["/api/jobs/daily-digest", "/api/jobs/market-scan?force=1"])
def test_jobs_need_the_token_and_a_session_is_not_one(client, path):
    for h in ({}, {"X-Job-Token": "wrong"}, auth(ADMIN, "admin")):
        assert client.post(path, headers=h).status_code == 403
    assert client.post(path, headers=JOB).status_code == 200


def test_push_needs_keys_on_the_server(client):
    h = auth(USER, "user")
    assert client.get("/api/push/config", headers=h).json == {"available": False, "public_key": None, "devices": 0}
    assert client.post("/api/push/subscribe", headers=h, json={"subscription": {}}).status_code == 400


def test_moves_over_a_week_and_a_month():
    pts = series(100, [0.6] * 30)
    m = mk.metrics(pts)
    assert sg.windows([c for _, c in pts]) == {"w1": m["w1"], "m1": m["m1"]}
    assert m["w1"] == pytest.approx((1.006 ** 5 - 1) * 100, abs=0.01)
    assert sg.windows([100.0]) == {"w1": None, "m1": None} and sg.windows([]) == {"w1": None, "m1": None}


def test_a_big_move_is_sent_once_and_opens_the_holding(app, client, monkeypatch):
    hist = {"ONGC.NS": series(250, [0.0] * 30)}
    monkeypatch.setattr(px, "ensure_history", lambda db, syms, start, max_age_hours=12: {s: hist.get(s, []) for s in syms})
    monkeypatch.setattr(px, "fetch_quotes", lambda syms, timeout=15: {s: {"price": 267.5, "prev_close": 250.0} if s == "ONGC.NS" else None for s in syms})
    sent = []
    monkeypatch.setattr(push, "send", lambda db, owner, payload: sent.append(payload) or 1)
    h = auth(USER, "user")
    iid = client.post("/api/transactions", headers=h, json={"type": "BUY", "date": "2026-01-05", "quantity": 10, "amount": 2400, "instrument": {
        "asset_class": "equity", "name": "ONGC", "symbol": "ONGC.NS", "market": "India"}}).json["instrument_id"]
    scan = lambda: only(client.post("/api/jobs/market-scan?force=1", headers=JOB).json)  # noqa: E731
    assert scan() == {"new_alerts": 1, "pushed": 1}
    assert sent[0]["title"] == "ONGC up 7.0% today" and sent[0]["url"] == f"/h/{iid}"
    assert scan()["new_alerts"] == 0 and len(sent) == 1
    assert client.put("/api/settings/marketAlerts", headers=h, json={"value": {"enabled": False}}).status_code == 200
    assert scan() == {"skipped": "alerts off"}
    assert client.put("/api/settings/marketAlerts", headers=h, json={"value": {"day": 50}}).status_code == 400


class Todo:
    """Services with a fixed to-do list over a real ledger."""

    def __init__(self, ledger, items):
        self.ledger, self.items = ledger, items

    def answers(self, scope, settings):
        return {"todo": self.items}


def item(i, title="Do it"):
    return {"id": i, "title": title, "detail": "Because"}


def test_the_reminder_sends_each_thing_once(app, monkeypatch):
    ledger = app.extensions["ledger"]
    ledger.set_setting(USER, "user", "marketAlerts", {"enabled": True, "push": True, "day": 5, "week": 10, "digest": True})
    svc = Todo(ledger, [item("flow:invest"), item("fd:maturing:4", "HDFC matures in 9 days"), item("tax:harvest"), item("review:7"), item("data:checks")])
    sent = []
    monkeypatch.setattr(push, "send", lambda db, owner, payload: sent.append(payload) or 2)
    run = lambda days=0: notices.digest_owner(svc, push, USER, "user", TODAY + timedelta(days=days))  # noqa: E731
    assert run() == {"owner": USER, "new": 3, "pushed": 2}                    # three at most; money to invest is never a nag
    assert sent[0]["title"] == "3 things need you" and "HDFC matures in 9 days" in sent[0]["body"] and sent[0]["url"] == "/"
    assert run() == {"owner": USER, "skipped": "sent today"} and len(sent) == 1       # the job runs many times a day
    assert run(1)["new"] == 1 and sent[1]["title"] == "Do it" and sent[1]["body"] == "Because"
    assert run(2) == {"owner": USER, "new": 0, "pushed": 0} and len(sent) == 2
    later = run(30)                                                           # a new month: all but the deposit may be said again
    assert later["new"] == 3 and "HDFC" not in sent[2]["body"]


def test_a_grouped_reminder_comes_back_only_for_something_new(app, monkeypatch):
    ledger, sent = app.extensions["ledger"], []
    ledger.set_setting(USER, "user", "marketAlerts", {"digest": True})
    monkeypatch.setattr(push, "send", lambda db, owner, payload: sent.append(payload) or 1)
    svc = Todo(ledger, [{**item("due", "1 entry to confirm"), "keys": ["due:sip:1:2026-11-05"]}])
    run = lambda days: notices.digest_owner(svc, push, USER, "user", TODAY + timedelta(days=days))["new"]  # noqa: E731
    assert run(0) == 1 and sent[0]["url"] == "/add" and run(1) == 0 and run(40) == 0
    svc.items[0]["keys"].append("due:sip:1:2026-12-05")
    assert run(41) == 1 and run(42) == 0


@pytest.mark.parametrize("hour,quiet", [(7, True), (8, False), (13, False), (20, False), (21, True), (2, True)])
def test_the_reminder_waits_for_the_morning_in_india(client, monkeypatch, hour, quiet):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 14, hour, 30, tzinfo=markets_api.IST)
    monkeypatch.setattr(markets_api, "datetime", Clock)
    r = client.post("/api/jobs/daily-digest", headers=JOB).json
    assert r == {"skipped": "not the time"} if quiet else r["people"] == []


def test_the_reminder_keeps_trying_until_a_phone_gets_it(app, client, offline_prices):
    h = auth(USER, "user")
    buy(client, h, symbol="TCS.NS")
    subscribe(app, USER)
    reminders(client, h, False)
    run = lambda: client.post("/api/jobs/daily-digest?force=1", headers=JOB).json["people"]  # noqa: E731
    assert run() == [{"skipped": "reminders off"}]
    reminders(client, h, True)
    first = run()
    assert first[0]["new"] >= 1 and first[0]["pushed"] == 0                    # no keys here, so nothing is delivered
    assert run() == first


def test_someone_no_longer_in_the_family_gets_nothing(app):
    assert notices.digest_owner(Todo(app.extensions["ledger"], [item("tax:x")]), push, "gone@example.com", None) == {
        "owner": "gone@example.com", "skipped": "not a member"}
