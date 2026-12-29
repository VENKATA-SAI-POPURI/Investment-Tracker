"""Feedback (Phase 5 contract E): anyone signed in sends it, the admin reads it in Settings, and every admin's
devices hear about it when push is on. Runs offline on conftest's fixtures (push is off there)."""
import pytest

from conftest import ADMIN, GUEST, OTHER, USER, auth
from tracker import push

H, A, G = auth(USER, "user"), auth(ADMIN, "admin"), auth(GUEST, "guest")
OK = {"kind": "idea", "message": "The goals page could show the gap in words"}


def send(client, h=G, **over):
    return client.post("/api/feedback", headers=h, json={**OK, **over})


@pytest.mark.parametrize("bad", [
    {"message": "Hi!"},                        # 3 chars
    {"message": "    hi    "},                 # 2 after trim
    {"message": "x" * 4001},
    {"message": ""},
    {"message": None},
    {"message": 12345},
    {"kind": "wrong"},
    {"kind": None},
])
def test_a_short_long_or_mislabelled_message_is_a_400(client, bad):
    r = send(client, **bad)
    assert r.status_code == 400 and r.json["error"], r.json


def test_an_empty_body_is_a_400_not_a_crash(client):
    assert client.post("/api/feedback", headers=G, json=None).status_code == 400
    assert client.post("/api/feedback", headers=G, json=[1, 2]).status_code == 400


def test_a_guest_can_send_and_the_admin_reads_it_with_a_name(client):
    r = send(client)
    assert r.status_code == 201
    assert r.json["id"] >= 1 and r.json["message"] == "Sent. The admin will see it in Settings."
    items = client.get("/api/feedback", headers=A).json["items"]
    assert len(items) == 1
    it = items[0]
    assert it["id"] == r.json["id"] and it["owner"] == GUEST and it["name"] == "guest" and it["kind"] == "idea"
    assert it["message"] == OK["message"] and it["page"] is None and it["ua"] is None
    assert it["created_at"].endswith("Z") and it["read_at"] is None
    # a user or a guest may not read the list, the count or mark one read
    for h in (H, G):
        assert client.get("/api/feedback", headers=h).status_code == 403
        assert client.get("/api/feedback/count", headers=h).status_code == 403
        assert client.post(f"/api/feedback/{it['id']}/read", headers=h).status_code == 403


def test_the_message_is_trimmed_and_extra_fields_are_dropped(client):
    r = send(client, h=H, message="  A bug on the tax page  ", kind="bug", page="/tax", ua="TestBrowser/1.0",
             owner=ADMIN, read_at="2026-01-01", created_at="2020-01-01", extra="no")
    assert r.status_code == 201
    it = client.get("/api/feedback", headers=A).json["items"][0]
    assert it["message"] == "A bug on the tax page" and it["kind"] == "bug" and it["page"] == "/tax" and it["ua"] == "TestBrowser/1.0"
    assert it["owner"] == USER and it["read_at"] is None and it["created_at"] != "2020-01-01"
    assert set(it) == {"id", "owner", "name", "kind", "message", "page", "ua", "created_at", "read_at"}


def test_page_and_ua_are_cut_to_their_limits(client):
    assert send(client, page="/" + "p" * 200, ua="u" * 400).status_code == 201
    it = client.get("/api/feedback", headers=A).json["items"][0]
    assert len(it["page"]) == 120 and len(it["ua"]) == 300


def test_the_list_is_newest_first_and_an_admin_can_view_as_someone_else_and_still_read(client):
    first = send(client, message="first thought here").json["id"]
    second = send(client, h=H, message="second thought here").json["id"]
    ids = [i["id"] for i in client.get("/api/feedback", headers=A).json["items"]]
    assert ids == [second, first]
    assert client.get("/api/feedback", headers=auth(ADMIN, "admin", view_as=USER)).status_code == 200


def test_viewing_as_someone_else_still_files_it_under_the_real_sender(client):
    r = client.post("/api/feedback", headers=auth(ADMIN, "admin", view_as=USER), json=OK)
    assert r.status_code == 201
    assert client.get("/api/feedback", headers=A).json["items"][0]["owner"] == ADMIN


def test_mark_read_sets_read_at_once_and_the_count_falls(client):
    fid = send(client).json["id"]
    assert client.get("/api/feedback/count", headers=A).json == {"unread": 1}
    r = client.post(f"/api/feedback/{fid}/read", headers=A)
    assert r.status_code == 200 and r.json["id"] == fid and r.json["read_at"]
    assert client.get("/api/feedback/count", headers=A).json == {"unread": 0}
    assert client.get("/api/feedback", headers=A).json["items"][0]["read_at"] == r.json["read_at"]
    # idempotent: the first read time stays
    assert client.post(f"/api/feedback/{fid}/read", headers=A).json["read_at"] == r.json["read_at"]
    assert client.post("/api/feedback/999/read", headers=A).status_code == 404


def test_every_admin_is_pushed_once_when_push_is_on(client, monkeypatch):
    client.application.extensions["db"].execute(
        "INSERT INTO allowlist (email, added_date, role) VALUES ('second-admin@example.com', '2026-01-01', 'admin')")
    calls = []
    monkeypatch.setattr(push, "enabled", lambda: True)
    monkeypatch.setattr(push, "send", lambda db, owner, payload: calls.append((owner, payload)) or 1)
    r = send(client, h=H, message="m" * 300)
    assert r.status_code == 201
    admins = sorted(r["email"] for r in client.application.extensions["directory"].list() if r["role"] == "admin")
    assert ADMIN in admins and "second-admin@example.com" in admins
    assert sorted(o for o, _ in calls) == admins            # once each, nobody else
    for _, p in calls:
        assert p == {"title": "Feedback from user", "body": "m" * 120, "url": "/settings", "tag": "feedback"}
    assert OTHER not in [o for o, _ in calls]


def test_a_push_failure_does_not_lose_the_feedback(client, monkeypatch):
    def boom(db, owner, payload):
        raise RuntimeError("push service down")
    monkeypatch.setattr(push, "enabled", lambda: True)
    monkeypatch.setattr(push, "send", boom)
    assert send(client).status_code == 201
    assert client.get("/api/feedback/count", headers=A).json == {"unread": 1}


def test_no_push_when_push_is_off(client, monkeypatch):
    calls = []
    monkeypatch.setattr(push, "send", lambda db, owner, payload: calls.append(owner) or 1)
    assert not push.enabled()        # conftest blanks the VAPID keys
    assert send(client).status_code == 201
    assert calls == []
