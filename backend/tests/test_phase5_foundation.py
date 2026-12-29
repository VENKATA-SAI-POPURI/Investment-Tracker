"""Phase 5 foundation (design/upgrade/analysis/phase5/contract.md): migration 14, the household blueprint's routes in
their neutral shapes, and /start/more's new parts. Everything runs offline on conftest's fixtures."""
from datetime import date, timedelta

from conftest import ADMIN, GUEST, USER, auth
from tracker import migrations
from tracker.db import SqliteDatabase
from tracker.migrations import run_migrations

TODAY = date.today()
H = auth(USER, "user")
A = auth(ADMIN, "admin")
G = auth(GUEST, "guest")
ASSET_COLS = ("type", "insurer", "policy_no", "covers", "nominee", "premium", "frequency", "ends", "status")
PEOPLE_COLS = ("name", "relation", "login")
FEEDBACK_COLS = ("id", "owner", "kind", "message", "page", "ua", "created_at", "read_at")
ZERO_TOTALS = {"count": 0, "put_in": 0.0, "value": 0.0, "day_change": None, "day_change_pct": None, "gain": 0.0, "xirr": None,
               "equity_value": 0.0, "mix": {"equity": 0.0, "debt": 0.0, "alternate": 0.0}}


def buy(client, name="TCS", qty=10, amount=35000, day=None, **extra):
    return client.post("/api/transactions", headers=H, json={
        "type": "BUY", "date": (day or TODAY - timedelta(days=400)).isoformat(), "quantity": qty, "amount": amount,
        "instrument": {"asset_class": "equity", "name": name, "market": "India", "sector": "IT", **extra}})


def test_m014_adds_the_household_columns_and_table_once(tmp_path, monkeypatch):
    db = SqliteDatabase(str(tmp_path / "m014.db"))
    monkeypatch.setattr(migrations, "MIGRATIONS", migrations.MIGRATIONS[:13])
    assert run_migrations(db, log=lambda *_: None)[-1] == 13
    monkeypatch.undo()
    assert not any(c in db.columns("assets") for c in ASSET_COLS)
    assert not any(c in db.columns("allowlist") for c in PEOPLE_COLS)
    assert not db.table_exists("feedback")
    assert run_migrations(db, log=lambda *_: None) == [14]
    assert all(c in db.columns("assets") for c in ASSET_COLS)
    assert all(c in db.columns("allowlist") for c in PEOPLE_COLS)
    assert all(c in db.columns("feedback") for c in FEEDBACK_COLS)
    # a person on the allowlist can sign in unless said otherwise
    db.execute("INSERT INTO allowlist (email, added_date, role) VALUES ('a@b.c', '2026-01-01', 'user')")
    assert db.one("SELECT login FROM allowlist WHERE email = 'a@b.c'")["login"] == 1
    # idempotent: nothing to do the second time, and the statements it would run are only the CREATE IF NOT EXISTS
    assert run_migrations(db, log=lambda *_: None) == []
    stmts = migrations.m014_household(db)
    assert len(stmts) == 1 and stmts[0][0].lstrip().startswith("CREATE TABLE IF NOT EXISTS feedback")
    db.batch(stmts)       # re-running the table statement is harmless
    assert db.one("SELECT name FROM schema_migrations WHERE version = 14")["name"] == "household"
    assert migrations.MIGRATIONS[-1][0] == 14


def test_a_fresh_database_has_every_phase5_column(app):
    db = app.extensions["db"]
    assert all(c in db.columns("assets") for c in ASSET_COLS)
    assert all(c in db.columns("allowlist") for c in PEOPLE_COLS)
    assert db.table_exists("feedback")


def test_insurance_returns_the_neutral_shape(client):
    r = client.get("/api/insurance", headers=H)
    assert r.status_code == 200
    assert {k: v for k, v in r.json.items() if k != "note"} == {"policies": [], "life_cover": 0, "health_cover": 0, "premiums_year": 0,
                                                              "active": 0, "total": 0, "due": []}
    assert r.json["note"].startswith("Totals count active policies only")       # the insurance builder's text (contract B)
    assert client.get("/api/insurance", headers=G).status_code == 200


def test_mark_paid_on_a_non_insurance_asset_is_a_400(client):
    a = client.post("/api/assets", headers=H, json={"kind": "bank", "name": "HDFC", "value": 1000})
    assert a.status_code == 201, a.json
    r = client.post(f"/api/assets/{a.json['id']}/paid", headers=H)
    assert r.status_code == 400 and r.json["error"]
    # a missing asset is a 404, a guest may not write
    assert client.post("/api/assets/999/paid", headers=H).status_code == 404
    assert client.post(f"/api/assets/{a.json['id']}/paid", headers=G).status_code == 403


def test_family_returns_the_contract_shape(client):
    buy(client)
    for h in (H, A, G):
        r = client.get("/api/family", headers=h)
        assert r.status_code == 200
        assert set(r.json) == {"people", "household", "note"} and set(r.json["household"]) == set(ZERO_TOTALS)
        assert r.json["people"] and r.json["people"][0]["self"] is True and r.json["household"]["count"] == 1


def test_assumptions_returns_the_contract_shape(client):
    r = client.get("/api/assumptions", headers=H)
    assert r.status_code == 200
    assert r.json["inflation"] == {"default_pct": 6, "pct": 6, "source": "default"}
    assert r.json["note"] and len(r.json["segments"]) == 9   # filled in by the feedback/assumptions builder (tests/test_assumptions_view.py)


def test_feedback_routes_answer_every_role(client):
    # the shapes are tested in tests/test_feedback.py (filled in by the feedback builder)
    for h in (H, A, G):
        r = client.post("/api/feedback", headers=h, json={"kind": "idea", "message": "A thought about the goals page"})
        assert r.status_code == 201
        assert r.json["id"] >= 1 and r.json["message"] == "Sent. The admin will see it in Settings."
    assert len(client.get("/api/feedback", headers=A).json["items"]) == 3
    assert client.get("/api/feedback/count", headers=A).json == {"unread": 3}
    assert client.post("/api/feedback/1/read", headers=A).json["id"] == 1
    # only an admin reads the list, the count and marks one read
    for h in (H, G):
        assert client.get("/api/feedback", headers=h).status_code == 403
        assert client.get("/api/feedback/count", headers=h).status_code == 403
        assert client.post("/api/feedback/1/read", headers=h).status_code == 403


def test_start_more_carries_insurance_family_and_assumptions(client, offline_prices):
    buy(client, symbol="TCS.NS", qty=40, amount=120000)
    more = client.get("/api/start/more", headers=H).json
    assert more["insurance"]["policies"] == [] and more["insurance"]["total"] == 0
    assert more["family"] == client.get("/api/family", headers=H).json and more["family"]["household"]["count"] == 1
    assert more["assumptions"]["inflation"] == {"default_pct": 6, "pct": 6, "source": "default"}
    assert "after_tax" in more and "rates" in more     # Phase 4's parts are still there
