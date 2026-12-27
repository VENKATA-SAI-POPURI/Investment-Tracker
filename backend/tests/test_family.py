"""Other assets and loans, demergers / mergers / transfers, late sales, and backups."""
import base64
from datetime import date

import pytest

from tracker import assets
from tracker import domain as d

from conftest import ADMIN, OTHER, USER, auth

U, A = auth(USER, "user"), auth(ADMIN, "admin")


def buy(client, h, name="Tata Motors", qty=10, amount=10000, day="2022-05-02", ac="equity", **k):
    r = client.post("/api/transactions", headers=h, json={"type": "BUY", "date": day, "quantity": qty, "amount": amount,
                                                          "instrument": {"asset_class": ac, "name": name, "market": "India"}, **k})
    assert r.status_code == 201, r.json
    return r.json


def pos(client, h, name):
    return next((p for p in client.get("/api/portfolio", headers=h).json["positions"] if p["name"] == name), None)


def totals(client, h):
    return client.get("/api/overview", headers=h).json["totals"]


def test_net_worth_counts_assets_and_loans_but_returns_do_not(client):
    buy(client, U)
    before = totals(client, U)
    for a in ({"kind": "bank", "name": "Savings", "value": 50000}, {"kind": "property", "name": "Flat", "value": 4000000},
              {"kind": "loan", "name": "Home loan", "value": 1000000, "rate": 8.5, "emi": 20000}):
        assert client.post("/api/assets", headers=U, json=a).status_code == 201
    n = client.get("/api/networth", headers=U).json
    assert (n["owned"], n["owed"]) == (4050000, 1000000) and n["total"] == pytest.approx(before["value"] + 3050000)
    after = totals(client, U)
    assert (after["value"], after["xirr"]) == (before["value"], before["xirr"])
    aid = n["rows"][0]["id"]
    assert client.put(f"/api/assets/{aid}", headers=U, json={"value": 60000}).json["value"] == 60000
    assert client.put(f"/api/assets/{aid}", headers=auth(OTHER, "user"), json={"value": 1}).status_code == 404
    assert client.delete(f"/api/assets/{aid}", headers=U).status_code == 200


def test_a_loan_pays_itself_down():
    loan = {"kind": "loan", "value": 100000, "as_of": "2026-01-10", "rate": 12, "emi": 10000}
    assert assets.value_on(loan, date(2026, 2, 9)) == 100000
    assert assets.value_on(loan, date(2026, 2, 10)) == pytest.approx(91000)
    assert assets.value_on(loan, date(2026, 3, 10)) == pytest.approx(81910)
    assert assets.loan_ends(loan) == "2026-12-10" and assets.value_on(loan, date(2030, 1, 1)) == 0
    assert assets.loan_ends({**loan, "emi": 900}) is None       # never covers the interest


def test_demerger_splits_the_cost_and_keeps_the_dates(client):
    iid = buy(client, U, qty=10, amount=10000, day="2022-05-02")["instrument_id"]
    buy(client, U, qty=5, amount=7500, day="2024-06-03")
    before = totals(client, U)
    body = {"action": "demerger", "date": "2025-10-14", "ratio": 1, "cost_pct": 31.15, "new": {"name": "Tata Motors CV"}}
    p = client.post(f"/api/instruments/{iid}/move/preview", headers=U, json=body).json
    assert p["units_received"] == 15 and p["cost_moved"] == pytest.approx(17500 * 0.3115, abs=0.01)
    assert client.post(f"/api/instruments/{iid}/move", headers=U, json=body).status_code == 201
    old, new = pos(client, U, "Tata Motors"), pos(client, U, "Tata Motors CV")
    assert old["quantity"] == 15 and old["cost"] == pytest.approx(17500 * 0.6885, abs=0.02)
    assert [(l["date"], l["qty"]) for l in new["open_lots"]] == [("2022-05-02", 10), ("2024-06-03", 5)]
    after = totals(client, U)
    assert after["put_in"] == pytest.approx(before["put_in"], abs=0.02) and after["gain"] == pytest.approx(before["gain"], abs=0.02)
    assert client.get("/api/cash?account=capital", headers=U).json == []
    # deleting either side removes both
    tid = next(t["id"] for t in client.get("/api/transactions", headers=U).json if t["kind"] == "demerger" and t["type"] == "SELL")
    assert client.delete(f"/api/transactions/{tid}", headers=U).status_code == 200
    assert pos(client, U, "Tata Motors")["cost"] == 17500 and not (pos(client, U, "Tata Motors CV") or {}).get("quantity")


def test_merger_moves_every_unit_and_books_no_gain(client):
    iid = buy(client, U, name="Old Fund", qty=100, amount=10000, ac="mutual_fund")["instrument_id"]
    r = client.post(f"/api/instruments/{iid}/move", headers=U, json={"action": "merger", "date": "2025-01-10", "ratio": 0.5, "new": {"name": "New Fund"}})
    assert r.status_code == 201, r.json
    assert pos(client, U, "New Fund")["quantity"] == 50 and pos(client, U, "New Fund")["cost"] == 10000
    assert not pos(client, U, "Old Fund")["is_open"] and pos(client, U, "Old Fund")["realized"] == 0
    assert client.get("/api/tax?fy=FY2024-25", headers=U).json["realized"] == []


def test_transfer_to_family_moves_cost_and_dates_and_needs_an_admin(client):
    iid = buy(client, U, qty=10, amount=10000)["instrument_id"]
    body = {"action": "transfer", "date": "2025-01-10", "quantity": 4, "to_owner": OTHER}
    assert client.post(f"/api/instruments/{iid}/move", headers=U, json=body).status_code == 400
    assert client.post(f"/api/instruments/{iid}/move", headers=A, json=body).status_code == 201
    assert pos(client, U, "Tata Motors")["quantity"] == 6
    got = pos(client, auth(OTHER, "user"), "Tata Motors")
    assert (got["quantity"], got["cost"], got["open_lots"][0]["date"]) == (4, 4000, "2022-05-02")


def test_moves_are_checked(client):
    iid = buy(client, U)["instrument_id"]
    for bad in ({"action": "swap"}, {"action": "demerger", "date": "2025-01-10", "ratio": 1, "new": {"name": "X"}},
                {"action": "merger", "date": "2025-01-10", "new": {"name": "X"}}, {"action": "merger", "date": "2020-01-10", "ratio": 1, "new": {"name": "X"}}):
        assert client.post(f"/api/instruments/{iid}/move", headers=U, json=bad).status_code == 400, bad


def test_a_sale_entered_late_cannot_strand_a_later_one(client):
    iid = buy(client, U, qty=10)["instrument_id"]
    sell = lambda day, qty: client.post("/api/transactions", headers=U, json={"instrument_id": iid, "type": "SELL", "date": day, "quantity": qty, "amount": 1000})
    assert sell("2025-06-02", 8).status_code == 201
    r = sell("2024-06-03", 5)
    assert r.status_code == 400 and "sold" in r.json["error"]
    assert sell("2024-06-03", 2).status_code == 201


def test_backup_restore_round_trip(client):
    buy(client, U)
    client.post("/api/assets", headers=U, json={"kind": "bank", "name": "Savings", "value": 500})
    assert client.get("/api/backups", headers=U).status_code == 403
    bid = client.post("/api/backups", headers=A).json[0]["id"]
    blob = client.get(f"/api/backups/{bid}/file", headers=A).data
    buy(client, U, name="Mistake")
    r = client.post("/api/backups/restore", headers=A, json={"id": bid})
    assert r.status_code == 200, r.json
    assert pos(client, U, "Mistake") is None and pos(client, U, "Tata Motors")["quantity"] == 10
    assert client.get("/api/networth", headers=U).json["owned"] == 500
    client.post("/api/backups/restore", headers=A, json={"id": r.json["undo_id"]})      # and the restore itself can be undone
    assert pos(client, U, "Mistake")["quantity"] == 10
    assert client.post("/api/backups/restore", headers=A, json={"file": base64.b64encode(blob).decode()}).status_code == 200
    assert pos(client, U, "Mistake") is None
    assert client.post("/api/backups/restore", headers=A, json={"file": base64.b64encode(b"nonsense").decode()}).status_code == 400
    assert pos(client, U, "Tata Motors")["quantity"] == 10


def test_backups_keep_two_weeks_and_a_year_of_months(app):
    from tracker import backups
    db = app.extensions["ledger"].db
    for y, m in ((2024, 1), *((2025, k) for k in range(1, 13)), (2026, 1)):
        for day in (5, 20):
            db.execute("INSERT INTO backups (at, rows, bytes, data) VALUES (?, 0, 0, '')", (f"{y}-{m:02d}-{day:02d}T00:00:00Z",))
    assert backups.daily(db) and backups.daily(db) is None
    kept = [r["at"][:10] for r in backups.listing(db)]
    assert len(kept) == 12 and all(k.endswith("-20") for k in kept[1:])
