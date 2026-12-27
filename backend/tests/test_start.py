"""The app's two reads: the same figures as the separate ones, few database trips, and never out of date."""
import threading
from datetime import date, timedelta

import pytest
from conftest import ADMIN, OTHER, USER, auth, walk

from tracker import prices as px
from tracker.api.start_api import TXN, year
from tracker.db import SqliteDatabase

SYMS = ("TCS.NS", "AAPL", px.USDINR, "^NSEI", "^CRSLDX", "^GSPC", "GOLDBEES.NS")


@pytest.fixture
def book(client, app):
    db = app.extensions["db"]
    for i, s in enumerate(SYMS):
        rows = walk(100 + i, 900, seed=i)
        db.batch([("INSERT INTO price_history (symbol, date, close) VALUES (?,?,?)", (s, dt, c)) for dt, c in rows]
                 + [("INSERT INTO price_meta (symbol, fetched_at, first_date, last_date) VALUES (?, ?, '2015-01-01', ?)",
                     (s, "2999-01-01T00:00:00+00:00", date.today().isoformat()))])
    app.extensions["ledger"].set_system_value("fx:USDINR", '{"price": 85}')
    day = lambda n: (date.today() - timedelta(days=n)).isoformat()      # noqa: E731
    for who in (USER, OTHER):
        h = auth(who, "user")
        for body in ({"instrument": {"asset_class": "equity", "name": "TCS", "market": "India", "symbol": "TCS.NS"}, "quantity": 10, "amount": 1000},
                     {"instrument": {"asset_class": "equity", "name": "Apple", "market": "USA", "symbol": "AAPL"}, "quantity": 2, "amount": 17000, "amount_fc": 200}):
            assert client.post("/api/transactions", headers=h, json={"type": "BUY", "date": day(400), **body}).status_code == 201
        assert client.post("/api/assets", headers=h, json={"kind": "bank", "name": "Bank", "value": 5000, "as_of": day(3)}).status_code == 201
    return db


@pytest.mark.parametrize("who", ["user", "family", "picked"])
def test_same_figures_as_the_separate_reads(client, book, who):
    h = auth(USER, "user") if who == "user" else {**auth(ADMIN, "admin"), **({"X-Portfolio": USER} if who == "picked" else {})}
    def get(path):
        r = client.get("/api" + path, headers=h)
        assert r.status_code == 200, (path, r.json)
        return r.json
    a, b = get("/start"), get("/start/more")
    for key, path in (("portfolio", "/portfolio"), ("overview", "/overview"), ("answers", "/answers"), ("expected", "/smart/expected"),
                      ("net", "/networth"), ("settings", "/settings")):
        assert a[key] == get(path), key
    assert a["members"] == get("/portfolios")["members"]
    assert a["series"] and a["series"] == [{k: p.get(k) for k in ("date", "value", "net_invested", "groups")} for p in get("/performance?range=ALL")["series"]]
    assert b["txns"] == [{k: t[k] for k in TXN if t[k] is not None} for t in get("/transactions")]
    assert b["reports"] == get("/reports") and b["sips"] == get("/sips")["plans"]
    assert list(b["taxes"]) == get("/tax")["years"][:4] and all(b["taxes"][y] == year(get(f"/tax?fy={y}")) for y in b["taxes"])
    for key, path in (("cash", "/cash"), ("checks", "/checks")):
        assert b[key] == get(path), key
    assert len(b["txns"]) == (4 if who == "family" else 2)
    assert b["groups"] and all(b["groups"][k] == get(f"/overview/group/{k}") for k in b["groups"])
    held = [p for p in a["portfolio"]["positions"] if p["is_open"] and p["symbol"]]
    assert held and set(b["lines"]) == {str(p["id"]) for p in held}
    for p in held:
        i, full = str(p["id"]), [v for _, v in get(f"/instruments/{p['id']}/history")["points"]]
        assert len(b["lines"][i]) <= 200 and b["lines"][i][-1] == round(full[-1], 4)
        assert p["has_price"] and b["sales"][i] == get(f"/tax/what-if?instrument_id={i}&qty={p['quantity']}")


def test_many_entries_explained_at_once(client, book):
    h = auth(USER, "user")
    ids = [t["id"] for t in client.get("/api/transactions", headers=auth(ADMIN, "admin")).json]
    mine = [t["id"] for t in client.get("/api/transactions", headers=h).json]
    got = client.get(f"/api/trace/txns?ids={','.join(map(str, ids))},x,999", headers=h).json
    assert len(ids) == 4 and set(got) == {str(i) for i in mine}      # never someone else's
    assert all(got[str(i)] == client.get(f"/api/trace/txn/{i}", headers=h).json["steps"] for i in mine)


def test_a_save_costs_one_trip_and_shows_at_once(client, book, monkeypatch):
    h = auth(USER, "user")
    client.get("/api/start", headers=h), client.get("/api/start/more", headers=h)
    trips, run = [], SqliteDatabase._batch
    monkeypatch.setattr(SqliteDatabase, "_batch", lambda self, st, atomic: (trips.append(st[0][0]), run(self, st, atomic))[1])
    client.get("/api/start", headers=h), client.get("/api/start/more", headers=h)
    assert trips == []
    iid = client.get("/api/portfolio", headers=h).json["positions"][0]["id"]
    assert client.post("/api/transactions", headers=h, json={"instrument_id": iid, "type": "BUY", "date": date.today().isoformat(), "quantity": 1, "amount": 50}).status_code == 201
    del trips[:]
    a, b = client.get("/api/start", headers=h).json, client.get("/api/start/more", headers=h).json
    assert len(trips) == 1, trips
    assert next(p for p in a["portfolio"]["positions"] if p["id"] == iid)["quantity"] in (3, 11) and len(b["txns"]) == 3


def test_new_closes_and_changed_people_are_seen(client, book, app):
    h, d = auth(USER, "user"), app.extensions["directory"]
    start = date.today() - timedelta(days=30)
    before = px._stored(book, ["TCS.NS"], start)["TCS.NS"]
    book.execute("INSERT OR REPLACE INTO price_history (symbol, date, close) VALUES ('TCS.NS', '2999-01-01', 7)")
    assert px._stored(book, ["TCS.NS"], start)["TCS.NS"] == before + [("2999-01-01", 7)]
    older = px._stored(book, ["TCS.NS"], start - timedelta(days=60))["TCS.NS"]
    assert len(older) > len(before) + 1 and all(dt >= (start - timedelta(days=60)).isoformat() for dt, _ in older)
    d.set_role(USER, "guest")
    assert client.post("/api/assets", headers=h, json={"kind": "bank", "name": "X", "value": 1}).status_code == 403
    d.remove(USER)
    assert client.get("/api/start", headers=h).status_code == 401


def test_a_read_overtaken_by_a_save_is_not_kept(app):
    ledger, reading, saved = app.extensions["ledger"], threading.Event(), threading.Event()

    def slow():
        reading.set()
        saved.wait(5)
        return "before the save"
    t = threading.Thread(target=lambda: ledger._cached(("x",), slow))
    t.start()
    reading.wait(5)
    ledger._bump()
    saved.set()
    t.join()
    assert ledger._cached(("x",), lambda: "after the save") == "after the save"
