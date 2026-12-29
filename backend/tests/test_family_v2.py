"""Phase 5, contract C and D: the family view (each person's share of the household) and people who are labels on
holdings rather than sign-ins. Everything runs offline on conftest's fixtures."""
from datetime import date, timedelta

import pytest
from conftest import ADMIN, GUEST, OTHER, USER, auth

from tracker.api import auth_api

A, U, O, G = auth(ADMIN, "admin"), auth(USER, "user"), auth(OTHER, "user"), auth(GUEST, "guest")
PRIYA = "priya@family.invalid"
AGO = lambda n: (date.today() - timedelta(days=n)).isoformat()      # noqa: E731


def buy(client, h, name="TCS", qty=10, amount=35000, day=None, ac="equity", **extra):
    r = client.post("/api/transactions", headers=h, json={
        "type": "BUY", "date": day or AGO(400), "quantity": qty, "amount": amount,
        "instrument": {"asset_class": ac, "name": name, "market": "India", **extra}})
    assert r.status_code == 201, r.json
    return r.json


def family(client, h):
    r = client.get("/api/family", headers=h)
    assert r.status_code == 200, r.json
    return r.json


def person(view, email):
    return next(p for p in view["people"] if p["owner"] == email)


# ── the family view ──
def test_an_admin_sees_everyone_self_first_and_zeros_for_the_idle(client):
    buy(client, U, "TCS", qty=10, amount=30000)
    buy(client, O, "Infosys", qty=20, amount=10000)
    buy(client, O, "Liquid fund", qty=100, amount=10000, ac="mutual_fund", category="Liquid")
    v = family(client, A)
    emails = [p["owner"] for p in v["people"]]
    assert emails[0] == ADMIN and v["people"][0]["self"] is True
    assert {ADMIN, USER, OTHER, GUEST} <= set(emails)       # a developer's ADMIN_EMAIL may be on the list too
    assert emails[1:3] == [USER, OTHER]       # then by value, highest first
    for idle in (ADMIN, GUEST):
        p = person(v, idle)
        assert (p["count"], p["put_in"], p["value"], p["gain"], p["xirr"], p["share"], p["equity_value"]) == (0, 0, 0, 0, None, 0, 0)
        assert p["mix"] == {"equity": 0, "debt": 0, "alternate": 0}
    assert person(v, ADMIN)["role"] == "admin" and person(v, GUEST)["role"] == "guest"
    assert all(p["login"] is True and p["relation"] is None for p in v["people"])
    # shares add to 100 across the people who hold something
    assert sum(p["share"] for p in v["people"] if p["value"]) == pytest.approx(100, abs=0.02)
    # the household is the family overview's total
    overview = client.get("/api/overview", headers=A).json["totals"]
    assert v["household"]["value"] == pytest.approx(overview["value"]) and v["household"]["count"] == 3
    assert v["household"]["value"] == pytest.approx(sum(p["value"] for p in v["people"]))
    assert v["household"]["xirr"] == overview["xirr"]
    # mix adds to 100 per person; an all-equity person's equity_value is their value
    u, o = person(v, USER), person(v, OTHER)
    assert u["mix"] == {"equity": 100, "debt": 0, "alternate": 0} and u["equity_value"] == u["value"]
    assert sum(o["mix"].values()) == pytest.approx(100) and o["mix"]["equity"] == 50 and o["mix"]["debt"] == 50
    assert o["equity_value"] == pytest.approx(o["value"] / 2) and o["count"] == 2
    assert (u["count"], u["put_in"]) == (1, 30000)
    assert v["note"].startswith("A person is a label on holdings")


def test_a_user_sees_only_themselves_and_a_guest_the_family(client):
    buy(client, U, "TCS")
    buy(client, O, "Infosys")
    v = family(client, U)
    assert [p["owner"] for p in v["people"]] == [USER] and v["people"][0]["self"]
    assert v["people"][0]["share"] == 100 and v["household"]["value"] == v["people"][0]["value"]
    g = family(client, G)
    assert len(g["people"]) == len(family(client, A)["people"]) and g["people"][0]["owner"] == GUEST
    # an admin who picked one member in the switcher sees that member's household
    picked = family(client, {**A, "X-Portfolio": OTHER})
    assert picked["household"]["value"] == person(picked, OTHER)["value"] and person(picked, USER)["value"] == 0


def test_family_rides_along_in_start_more(client):
    buy(client, U, "TCS")
    more = client.get("/api/start/more", headers=A).json
    assert more["family"] == family(client, A)


# ── people as labels or logins ──
def add_label(client, name="Priya", relation="spouse", **extra):
    return client.post("/api/admin/users", headers=A, json={"name": name, "relation": relation, "login": False, **extra})


def test_a_label_person_gets_a_made_up_address_and_cannot_sign_in(client, monkeypatch):
    r = add_label(client)
    assert r.status_code == 201, r.json
    assert r.json["member"] == {"email": PRIYA, "name": "Priya", "relation": "spouse", "login": False, "role": "user"}
    assert add_label(client).status_code == 409
    assert add_label(client, name="").status_code == 400
    assert client.post("/api/admin/users", headers=A, json={"login": False}).json["error"] == "Give the person a name"
    assert add_label(client, name="Ravi", relation="cousin").status_code == 400
    assert add_label(client, name="Dad!", relation="parent").json["member"]["email"] == "dad@family.invalid"
    # the admin list and the switcher carry the new fields
    users = client.get("/api/admin/users", headers=A).json["users"]
    priya = next(u for u in users if u["email"] == PRIYA)
    assert (priya["name"], priya["relation"], priya["login"], priya["role"]) == ("Priya", "spouse", False, "user")
    members = client.get("/api/portfolios", headers=A).json["members"]
    assert next(m for m in members if m["email"] == PRIYA)["login"] is False
    assert all(m["login"] is True for m in members if m["email"] != PRIYA and not m["email"].endswith("family.invalid"))
    assert next(m for m in members if m["email"] == ADMIN)["role"] == "admin"
    # Google vouches for the address, and it is still refused
    monkeypatch.setattr(auth_api, "verify_google_token", lambda token: {"email": PRIYA, "name": "Priya", "google_id": "1"})
    r = client.post("/api/auth/google-login", json={"token": "x"})
    assert r.status_code == 403 and r.json["error"] == "This name is a label for holdings, not a sign-in"
    monkeypatch.setattr(auth_api, "verify_google_token", lambda token: {"email": USER, "name": "U", "google_id": "2"})
    assert client.post("/api/auth/google-login", json={"token": "x"}).status_code == 200
    # a user can still be added the old way, now with a name and relation kept on the list
    r = client.post("/api/admin/users", headers=A, json={"email": "kid@example.com", "role": "user", "name": "Kid", "relation": "child"})
    assert r.status_code == 201 and r.json["member"] == {"email": "kid@example.com", "name": "Kid", "relation": "child", "login": True, "role": "user"}
    assert client.post("/api/admin/users", headers=A, json={"email": "kid@example.com"}).status_code == 409
    assert client.post("/api/admin/users", headers=A, json={"email": "nobody"}).status_code == 400


def test_an_admin_can_keep_the_label_persons_book_and_the_family_shows_it(client):
    assert add_label(client).status_code == 201
    as_priya = {**A, "X-Portfolio": PRIYA}
    t = buy(client, as_priya, "HDFC Bank", qty=5, amount=8000)
    assert client.get("/api/instruments", headers=as_priya).json[0]["owner"] == PRIYA
    v = family(client, A)
    p = person(v, PRIYA)
    assert (p["name"], p["relation"], p["login"], p["count"], p["put_in"]) == ("Priya", "spouse", False, 1, 8000)
    assert p["value"] > 0 and p["share"] == 100
    # she can never be viewed as, because she cannot sign in; but her scope works for the admin's reads
    assert client.get("/api/portfolio", headers=as_priya).json["totals"]["cost"] == 8000
    # the user's own view never includes her
    assert PRIYA not in [m["owner"] for m in family(client, U)["people"]]
    assert t["instrument_id"]


def test_patch_changes_name_relation_or_role(client):
    assert add_label(client).status_code == 201
    r = client.patch(f"/api/admin/users/{PRIYA}", headers=A, json={"name": "Priya S", "relation": "other"})
    assert r.status_code == 200, r.json
    assert r.json["member"] == {"email": PRIYA, "name": "Priya S", "relation": "other", "login": False, "role": "user"}
    assert client.patch(f"/api/admin/users/{PRIYA}", headers=A, json={"relation": "boss"}).status_code == 400
    assert client.patch(f"/api/admin/users/{PRIYA}", headers=A, json={"name": ""}).status_code == 400
    assert client.patch(f"/api/admin/users/{PRIYA}", headers=A, json={}).status_code == 400
    assert client.patch("/api/admin/users/nobody@example.com", headers=A, json={"name": "X"}).status_code == 404
    # the role rules are unchanged
    assert client.patch(f"/api/admin/users/{USER}", headers=A, json={"role": "guest", "name": "Usha"}).status_code == 200
    users = client.get("/api/admin/users", headers=A).json["users"]
    u = next(x for x in users if x["email"] == USER)
    assert (u["role"], u["name"]) == ("guest", "Usha")
    assert client.patch(f"/api/admin/users/{ADMIN}", headers=A, json={"role": "user"}).status_code == 400
    assert client.patch(f"/api/admin/users/{USER}", headers=A, json={"role": "boss"}).status_code == 400
    assert client.patch(f"/api/admin/users/{USER}", headers=U, json={"name": "Me"}).status_code == 403
    # a name an admin typed shows in the switcher over the one Google sent
    assert next(m for m in client.get("/api/portfolios", headers=A).json["members"] if m["email"] == USER)["name"] == "Usha"


def test_a_person_with_holdings_cannot_be_removed(client):
    assert add_label(client).status_code == 201
    as_priya = {**A, "X-Portfolio": PRIYA}
    iid = buy(client, as_priya, "HDFC Bank")["instrument_id"]
    r = client.delete(f"/api/admin/users/{PRIYA}", headers=A)
    assert r.status_code == 409 and r.json["error"] == "Move or delete their holdings first"
    assert client.delete(f"/api/instruments/{iid}", headers=as_priya).status_code == 200
    # an asset or a SIP plan holds her too
    aid = client.post("/api/assets", headers=as_priya, json={"kind": "bank", "name": "Savings", "value": 100}).json["id"]
    assert client.delete(f"/api/admin/users/{PRIYA}", headers=A).status_code == 409
    assert client.delete(f"/api/assets/{aid}", headers=as_priya).status_code == 200
    assert client.delete(f"/api/admin/users/{PRIYA}", headers=A).status_code == 200
    assert client.delete(f"/api/admin/users/{PRIYA}", headers=A).status_code == 404
    assert PRIYA not in [m["email"] for m in client.get("/api/portfolios", headers=A).json["members"]]
    # someone who can sign in is held back the same way
    buy(client, O, "Infosys")
    assert client.delete(f"/api/admin/users/{OTHER}", headers=A).status_code == 409
    assert client.delete(f"/api/admin/users/{ADMIN}", headers=A).status_code == 400
