"""Phase 3 foundation (design/upgrade/analysis/phase3/contract.md): the schema, the ledger's goal holdings cap and
buckets, the new routes and the neutral shapes the stub engines return until their builders fill them in."""
from datetime import date, timedelta

from conftest import OTHER, USER, auth

from tracker.db import SqliteDatabase
from tracker.migrations import run_migrations

TODAY = date.today()
H = auth(USER, "user")


def buy(client, who, name, qty=10, amount=35000, ac="equity", **extra):
    r = client.post("/api/transactions", headers=who, json={
        "type": "BUY", "date": (TODAY - timedelta(days=300)).isoformat(), "quantity": qty, "amount": amount,
        "instrument": {"asset_class": ac, "name": name, "market": "India", **extra}})
    assert r.status_code == 201, r.json
    return r.json["instrument_id"]


def goal(client, who, name, **extra):
    body = {"name": name, "target_amount": 1_000_000, "target_date": (TODAY + timedelta(days=5 * 365)).isoformat(), **extra}
    return client.post("/api/goals", headers=who, json=body)


# ── A. schema ──

def test_migration_12_adds_the_planning_columns_and_tables(tmp_path):
    db = SqliteDatabase(str(tmp_path / "m012.db"))
    assert 12 in run_migrations(db, log=lambda *_: None)     # later migrations may follow it
    for c in ("kind", "status", "inflation_pct", "today_money", "step_up_pct"):
        assert c in db.columns("goals")
    assert "equity_pct" in db.columns("instruments")
    assert db.columns("goal_holdings") == ["goal_id", "instrument_id", "pct"]
    assert db.columns("bucket_members") == ["bucket_id", "instrument_id"]
    assert {"id", "owner", "name", "description", "expected_return", "position"} <= set(db.columns("buckets"))
    assert run_migrations(db, log=lambda *_: None) == []     # idempotent


# ── B. ledger: goal fields, holdings and the cap rule ──

def test_a_goal_keeps_its_holdings_and_the_new_fields(client):
    tcs, infy = buy(client, H, "TCS"), buy(client, H, "Infosys")
    r = goal(client, H, "House", kind="home", status="active", inflation_pct=7, today_money=True, step_up_pct=10,
             holdings=[{"instrument_id": tcs, "pct": 60}, {"instrument_id": infy, "pct": 100}])
    assert r.status_code == 201, r.json
    rows = client.get("/api/goals", headers=H).json
    assert len(rows) == 1
    g = rows[0]
    assert (g["kind"], g["status"], g["inflation_pct"], g["today_money"], g["step_up_pct"]) == ("home", "active", 7.0, 1, 10.0)
    assert g["holdings"] == [{"instrument_id": tcs, "pct": 60.0}, {"instrument_id": infy, "pct": 100.0}]
    assert "projection" in g and g["projection"]["months_left"] > 0
    # the mapping is replaced on an update, and absent `holdings` leaves it alone
    assert client.put(f"/api/goals/{g['id']}", headers=H, json={"holdings": [{"instrument_id": tcs, "pct": 25}]}).status_code == 200
    assert client.put(f"/api/goals/{g['id']}", headers=H, json={"name": "Flat"}).status_code == 200
    g = client.get("/api/goals", headers=H).json[0]
    assert g["name"] == "Flat" and g["holdings"] == [{"instrument_id": tcs, "pct": 25.0}]
    # a bad kind, status or share is refused
    assert client.put(f"/api/goals/{g['id']}", headers=H, json={"kind": "yacht"}).status_code == 400
    assert client.put(f"/api/goals/{g['id']}", headers=H, json={"status": "done"}).status_code == 400
    assert client.put(f"/api/goals/{g['id']}", headers=H, json={"holdings": [{"instrument_id": tcs, "pct": 0}]}).status_code == 400
    assert client.put(f"/api/goals/{g['id']}", headers=H, json={"holdings": [{"instrument_id": 9999, "pct": 10}]}).status_code == 404
    # deleting the goal frees the holding
    assert client.delete(f"/api/goals/{g['id']}", headers=H).status_code == 200
    ledger = client.application.extensions["ledger"]
    assert ledger.goal_holdings(USER) == {}


def test_the_cap_refuses_a_claim_past_what_is_free(client):
    tcs = buy(client, H, "TCS")
    assert goal(client, H, "House", holdings=[{"instrument_id": tcs, "pct": 60}]).status_code == 201
    assert goal(client, H, "Car", holdings=[{"instrument_id": tcs, "pct": 30}]).status_code == 201
    r = goal(client, H, "Trip", holdings=[{"instrument_id": tcs, "pct": 20}])
    assert r.status_code == 400
    assert r.json["error"] == "TCS: only 10% is still free; 90% is promised to House, Car"
    assert goal(client, H, "Trip", holdings=[{"instrument_id": tcs, "pct": 10}]).status_code == 201
    # editing a goal counts the others, not itself
    house = next(g for g in client.get("/api/goals", headers=H).json if g["name"] == "House")
    assert client.put(f"/api/goals/{house['id']}", headers=H, json={"holdings": [{"instrument_id": tcs, "pct": 60}]}).status_code == 200
    assert client.put(f"/api/goals/{house['id']}", headers=H, json={"holdings": [{"instrument_id": tcs, "pct": 61}]}).status_code == 400
    ledger = client.application.extensions["ledger"]
    claims = ledger.goal_holdings(USER)[tcs]
    assert [(c["name"], c["pct"]) for c in claims] == [("House", 60.0), ("Car", 30.0), ("Trip", 10.0)]
    # another member's holding is not in scope
    theirs = buy(client, auth(OTHER, "user"), "Wipro")
    assert goal(client, H, "Theirs", holdings=[{"instrument_id": theirs, "pct": 10}]).status_code == 404


def test_equity_pct_is_bounded_on_instruments(client):
    tcs = buy(client, H, "TCS")
    assert client.put(f"/api/instruments/{tcs}", headers=H, json={"equity_pct": 55}).status_code == 200
    assert client.get("/api/instruments", headers=H).json[0]["equity_pct"] == 55.0
    assert client.put(f"/api/instruments/{tcs}", headers=H, json={"equity_pct": 101}).status_code == 400
    assert client.put(f"/api/instruments/{tcs}", headers=H, json={"equity_pct": None}).status_code == 200
    assert client.get("/api/instruments", headers=H).json[0]["equity_pct"] is None


# ── E. buckets through the API ──

def test_buckets_crud_and_order(client):
    tcs, infy = buy(client, H, "TCS"), buy(client, H, "Infosys")
    a = client.post("/api/buckets", headers=H, json={"name": "Long term", "description": "Ten years and more", "expected_return": 12,
                                                       "members": [tcs, infy]})
    assert a.status_code == 201, a.json
    assert a.json["members"] == [tcs, infy] and a.json["position"] == 0 and a.json["expected_return"] == 12.0
    b = client.post("/api/buckets", headers=H, json={"name": "Safety", "members": [tcs]})
    assert b.status_code == 201 and b.json["position"] == 1
    assert client.post("/api/buckets", headers=H, json={"name": ""}).status_code == 400
    assert client.post("/api/buckets", headers=H, json={"name": "x" * 61}).status_code == 400
    assert client.post("/api/buckets", headers=H, json={"name": "Hot", "expected_return": 30}).status_code == 400
    assert client.post("/api/buckets", headers=H, json={"name": "Theirs", "members": [9999]}).status_code == 404
    view = client.get("/api/buckets", headers=H).json
    assert [x["name"] for x in view["buckets"]] == ["Long term", "Safety"]
    assert set(view) == {"buckets", "unbucketed", "totals"} and view["unbucketed"]["name"] == "Not in a bucket"
    assert set(view["totals"]) == {"value", "grouped", "not_in_bucket", "count"}
    assert client.put(f"/api/buckets/{b.json['id']}", headers=H, json={"members": [], "name": "Cushion"}).json["members"] == []
    assert client.put("/api/buckets/order", headers=H, json={"ids": [b.json["id"], a.json["id"]]}).json == {"ok": True}
    assert [x["name"] for x in client.get("/api/buckets", headers=H).json["buckets"]] == ["Cushion", "Long term"]
    assert client.put(f"/api/buckets/{a.json['id']}", headers=auth(OTHER, "user"), json={"name": "Mine"}).status_code == 404
    assert client.delete(f"/api/buckets/{a.json['id']}", headers=H).status_code == 200
    assert [x["name"] for x in client.get("/api/buckets", headers=H).json["buckets"]] == ["Cushion"]
    # a guest cannot write
    assert client.post("/api/buckets", headers=auth("guest@example.com", "guest"), json={"name": "No"}).status_code == 403


# ── E/F. the new reads carry the contract's keys (neutral until the builders land) ──

def test_goal_project_and_funding(client):
    tcs = buy(client, H, "TCS")
    gid = goal(client, H, "House", holdings=[{"instrument_id": tcs, "pct": 50}]).json[0]["id"]
    r = client.get(f"/api/goals/{gid}/project?sip=5000&step_up=10&return_pct=11&vol_pct=15", headers=H)
    assert r.status_code == 200, r.json
    assert {"current", "projected", "probability", "status", "path", "months_left"} <= set(r.json)
    assert client.get(f"/api/goals/{gid}/project?sip=lots", headers=H).status_code == 400
    assert client.get("/api/goals/9999/project", headers=H).status_code == 400
    f = client.get("/api/goals/funding", headers=H)
    assert f.status_code == 200
    assert {"total", "cushion", "earmarked", "free", "over_allocated"} <= set(f.json)
    assert f.json["earmarked"][0]["name"] == "House"


def test_networth_history_and_rebalance_shapes(client):
    buy(client, H, "TCS")
    buy(client, H, "Index Fund", ac="mutual_fund", qty=100, amount=5000)
    assert client.post("/api/sips", headers=H, json={"instrument_id": client.get("/api/instruments", headers=H).json[0]["id"],
                                                     "amount": 2000, "start_date": (TODAY - timedelta(days=90)).isoformat()}).status_code == 201
    h = client.get("/api/networth/history", headers=H).json
    assert set(h) == {"points", "since", "note"} and h["note"].startswith("Assets and loans count")
    n = client.get("/api/networth", headers=H).json
    assert n["history"] == h["points"] and n["net_note"] == h["note"]
    r = client.get("/api/overview/rebalance?new_money=10000&targets=suggested", headers=H).json
    assert {"sip", "shocks", "goals", "targets_source"} <= set(r) and r["targets_source"] == "suggested"
    assert set(r["sip"]) == {"monthly", "redirect", "months_to_close", "after", "text"} and r["sip"]["monthly"] == 2000.0
    assert [s["shock_pct"] for s in r["shocks"]] == [-20, -10, -5, 5, 10, 20] and r["goals"] == []
    assert all({"shock_pct", "now_value", "now_equity_pct", "after_value", "after_equity_pct"} == set(s) for s in r["shocks"])
    assert all({"sip_now", "months_to_close"} <= set(row) for row in r["rows"])
    assert sum(row["sip_now"] for row in r["rows"]) == 2000.0
    assert any(row["months_to_close"] for row in r["rows"] if row["action"] == "buy")
    ov = client.get("/api/overview", headers=H).json
    assert set(ov["health"]) == {"score", "grade", "components", "focus"}


def test_start_carries_the_new_blocks(client):
    tcs = buy(client, H, "TCS")
    goal(client, H, "House", holdings=[{"instrument_id": tcs, "pct": 40}])
    client.post("/api/buckets", headers=H, json={"name": "Core", "members": [tcs]})
    a, b = client.get("/api/start", headers=H).json, client.get("/api/start/more", headers=H).json
    assert a["net"]["history"] == client.get("/api/networth/history", headers=H).json["points"]
    assert a["net"]["history"] and set(a["net"]["history"][0]) == {"date", "investments", "owned", "owed", "total"}
    assert a["net"]["net_note"] and "health" in a["overview"]
    assert b["goals"] == client.get("/api/goals", headers=H).json
    assert b["goals"][0]["holdings"] == [{"instrument_id": tcs, "pct": 40.0}] and "projection" in b["goals"][0]
    assert b["buckets"] == client.get("/api/buckets", headers=H).json and b["buckets"]["buckets"][0]["name"] == "Core"
