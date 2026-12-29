"""Attacks the app must refuse."""
import gzip
import io
import time

import jwt
import openpyxl
import pytest
from conftest import ADMIN, GUEST, OTHER, USER, auth
from test_api import buy

from tracker import backups, push, security
from tracker.reports import to_xlsx


def token(**k):
    now = int(time.time())
    return jwt.encode({"email": USER, "role": "user", "iat": now, "exp": now + 600, **k}, security.jwt_secret(), algorithm="HS256")


def me(client, t):
    return client.get("/api/auth/me", headers={"Authorization": f"Bearer {t}"})


def test_every_route_needs_a_session(app, client):
    from tracker import PUBLIC_PATHS
    for rule in app.url_map.iter_rules():
        path = str(rule).replace("<int:", "<").replace("<path:", "<")
        path = "/".join("1" if x.startswith("<") else x for x in path.split("/"))
        if not path.startswith("/api/") or path in PUBLIC_PATHS:
            continue
        for method in rule.methods - {"OPTIONS", "HEAD"}:
            assert client.open(path, method=method, json={}).status_code == 401, (method, path)


def test_forged_and_incomplete_sessions_are_refused(client):
    now = int(time.time())
    assert me(client, token()).status_code == 200
    bad = [jwt.encode({"email": ADMIN, "iat": now, "exp": now + 600}, "another-secret-that-is-long-enough-here", algorithm="HS256"),
           jwt.encode({"email": ADMIN, "iat": now, "exp": now + 600}, "", algorithm="none"),
           jwt.encode({"email": ADMIN, "iat": now}, security.jwt_secret(), algorithm="HS256"),       # never expires
           token(exp=now - 5), token(email="stranger@example.com"), "x.y.z", ""]
    assert [me(client, t).status_code for t in bad] == [401] * len(bad)
    assert me(client, token(role="admin")).json["role"] == "user"       # the family list decides, not the token


def test_the_example_secret_is_refused(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", security.PLACEHOLDER_SECRET)
    with pytest.raises(RuntimeError):
        security.jwt_secret()


def test_sign_out_on_every_device(app, client):
    old, other = token(iat=int(time.time()) - 60), auth(OTHER, "user")
    assert me(client, old).status_code == 200
    assert client.post("/api/auth/sign-out-everywhere", headers={"Authorization": f"Bearer {old}"}).status_code == 200
    assert me(client, old).status_code == 401 and client.get("/api/auth/me", headers=other).status_code == 200
    monday = int(time.time()) - 30                      # signing in again afterwards works
    app.extensions["db"].execute("UPDATE users SET signed_out_at = ? WHERE LOWER(email) = LOWER(?)", (monday, USER))
    assert me(client, token(iat=monday)).status_code == 401 and me(client, token(iat=monday + 1)).status_code == 200


def test_a_session_in_use_is_renewed_but_not_for_ever(client):
    now, day = int(time.time()), 86400
    assert "X-Session-Token" not in me(client, security.issue_token(USER, "user")).headers
    fresh = me(client, security.issue_token(USER, "user", now - 9 * day, now - 2 * day)).headers["X-Session-Token"]
    assert security.decode_token(fresh)["since"] == now - 9 * day
    late = security.decode_token(security.issue_token(USER, "user", now - 175 * day))
    assert late["exp"] == now + 5 * day


def test_a_member_cannot_touch_someone_elses_money(client):
    mine, theirs = auth(USER, "user"), auth(OTHER, "user")
    t = buy(client, theirs).json
    iid, tid = t["instrument_id"], t["id"]
    calls = [("get", f"/api/trace/txn/{tid}"), ("put", f"/api/transactions/{tid}"), ("delete", f"/api/transactions/{tid}"),
             ("put", f"/api/instruments/{iid}"), ("delete", f"/api/instruments/{iid}"), ("get", f"/api/instruments/{iid}/history"),
             ("post", f"/api/instruments/{iid}/move"), ("post", f"/api/fixed-deposits/{iid}/mature")]
    for method, path in calls:
        assert getattr(client, method)(path, headers=mine, **({} if method == "get" else {"json": {"amount": 1}})).status_code in (400, 404), path
    assert client.post("/api/smart/entry", headers=mine, json={"instrument_id": iid, "amount": 5, "quantity": 1}).status_code == 404
    for extra in ({"X-Portfolio": OTHER}, {"X-View-As": OTHER}, {"X-View-As": ADMIN}):       # asking nicely doesn't help
        assert client.get("/api/instruments", headers={**mine, **extra}).json == []
    assert [i["id"] for i in client.get("/api/instruments", headers=theirs).json] == [iid]


def test_guests_only_look_and_only_admins_manage(app, client):
    guest, user = auth(GUEST, "guest"), auth(USER, "user")
    free = {"/api/prices/refresh", "/api/push/subscribe", "/api/push/unsubscribe", "/api/push/test", "/api/auth/sign-out-everywhere",
            "/api/auth/google-login", "/api/jobs/market-scan", "/api/jobs/daily-digest", "/api/feedback"}      # their own phone, or no change to the money
    for rule in app.url_map.iter_rules():
        path = "/".join("1" if x.startswith("<") else x for x in str(rule).split("/"))
        for method in (rule.methods & {"POST", "PUT", "PATCH", "DELETE"}) if path.startswith("/api/") and path not in free else ():
            assert client.open(path, method=method, headers=guest, json={}).status_code == 403, (method, path)
        if path.startswith(("/api/admin", "/api/backups")):
            for method in rule.methods - {"OPTIONS", "HEAD"}:
                assert client.open(path, method=method, headers=user, json={}).status_code == 403, (method, path)


def test_a_member_cannot_undo_a_transfer_that_changes_someone_else(client):
    admin = auth(ADMIN, "admin")
    t = buy(client, {**admin, "X-Portfolio": USER}).json
    moved = client.post(f"/api/instruments/{t['instrument_id']}/move", headers={**admin, "X-Portfolio": USER},
                        json={"action": "transfer", "date": t["date"], "to_owner": OTHER})
    assert moved.status_code == 201, moved.json
    got = client.get("/api/transactions", headers=auth(OTHER, "user")).json[0]
    assert client.delete(f"/api/transactions/{got['id']}", headers=auth(OTHER, "user")).status_code == 400
    assert client.delete(f"/api/transactions/{got['id']}", headers=admin).status_code == 200


@pytest.mark.parametrize("url", ["http://169.254.169.254/latest", "https://localhost/x", "https://fcm.googleapis.com.evil.example/x",
                                 "https://evil.example/fcm.googleapis.com", "https://fcm.googleapis.com@evil.example/", "http://fcm.googleapis.com/x",
                                 "https://fcm.googleapis.com:8443/x", "https://evilpush.apple.com/x", "https://[bad/"])
def test_notifications_only_go_to_real_services(app, url):
    with pytest.raises(ValueError):
        push.subscribe(app.extensions["db"], USER, {"endpoint": url, "keys": {"p256dh": "k", "auth": "a"}}, "x")


@pytest.mark.parametrize("url", ["https://fcm.googleapis.com/fcm/send/a", "https://web.push.apple.com/a", "https://updates.push.services.mozilla.com/wpush/v2/a",
                                 "https://wns2-pn1p.notify.windows.com/w/?token=a"])
def test_real_notification_services_work(app, url):
    push.subscribe(app.extensions["db"], USER, {"endpoint": url, "keys": {"p256dh": "k", "auth": "a"}}, "x")
    assert push.devices(app.extensions["db"], USER) == 1


def test_huge_requests_are_refused(client):
    assert client.post("/api/auth/google-login", data=b"x" * 20_000, content_type="application/json").status_code == 413
    r = client.post("/api/smart/statement", headers=auth(USER, "user"), data=b"x" * (30 * 1024 * 1024 + 1), content_type="application/json")
    assert r.status_code == 413 and "too large" in r.json["error"]


def test_a_backup_that_unpacks_into_gigabytes_is_refused(app, monkeypatch):
    monkeypatch.setattr(backups, "MAX_BYTES", 1000)
    with pytest.raises(backups.BadBackup):
        backups.restore(app.extensions["db"], gzip.compress(b" " * 100_000))


def test_a_name_never_becomes_a_formula_in_excel():
    evil = '=HYPERLINK("http://evil.example","Click")'
    rep = {"title": "Holdings", "generated_at": "2026-01-01T00:00:00", "columns": [{"key": "n", "label": "Name", "type": "text"}], "rows": [{"n": evil}]}
    ws = openpyxl.load_workbook(io.BytesIO(to_xlsx(rep, evil))).active
    assert [c.data_type for row in ws.iter_rows() for c in row if c.value == evil] == ["s"]


def test_answers_are_never_stored_or_framed(client):
    h = client.get("/api/portfolio", headers=auth(USER, "user")).headers
    assert h["Cache-Control"] == "no-store" and h["X-Content-Type-Options"] == "nosniff" and "frame-ancestors 'none'" in h["Content-Security-Policy"]
    assert "Access-Control-Allow-Origin" not in client.get("/api/ping", headers={"Origin": "https://evil.example"}).headers
