"""Phase 4 foundation (design/upgrade/analysis/phase4/contract.md): the tds column, the neutral new keys on tax and
performance, the after-tax and rate-card routes, the benchmark parameter and /start/more's new parts. Everything
runs offline on conftest's fixtures."""
from datetime import date, timedelta

from conftest import USER, auth
from tracker import migrations
from tracker.db import SqliteDatabase
from tracker.migrations import run_migrations

TODAY = date.today()
H = auth(USER, "user")


def buy(client, name="TCS", qty=10, amount=35000, day=None, **extra):
    return client.post("/api/transactions", headers=H, json={
        "type": "BUY", "date": (day or TODAY - timedelta(days=400)).isoformat(), "quantity": qty, "amount": amount,
        "instrument": {"asset_class": "equity", "name": name, "market": "India", "sector": "IT", **extra}})


def test_m013_adds_tds_once_and_is_idempotent(tmp_path, monkeypatch):
    db = SqliteDatabase(str(tmp_path / "m013.db"))
    monkeypatch.setattr(migrations, "MIGRATIONS", migrations.MIGRATIONS[:12])
    assert run_migrations(db, log=lambda *_: None)[-1] == 12
    monkeypatch.undo()
    assert "tds" not in db.columns("transactions")
    assert 13 in run_migrations(db, log=lambda *_: None)     # later migrations may follow it
    assert "tds" in db.columns("transactions")
    assert run_migrations(db, log=lambda *_: None) == []
    assert migrations.m013_tds(db) == []
    assert db.one("SELECT name FROM schema_migrations WHERE version = 13")["name"] == "tds"


def test_dividend_with_tds_round_trips(client):
    iid = buy(client).json["instrument_id"]
    r = client.post("/api/transactions", headers=H, json={
        "instrument_id": iid, "type": "DIVIDEND", "date": (TODAY - timedelta(days=30)).isoformat(), "amount": 900, "tds": 100})
    assert r.status_code in (200, 201), r.json
    assert r.json["tds"] == 100 and r.json["amount"] == 900
    rows = client.get("/api/transactions", headers=H).json
    div = next(t for t in rows if t["type"] == "DIVIDEND")
    assert div["tds"] == 100.0 and div["amount"] == 900.0
    assert next(t for t in rows if t["type"] == "BUY")["tds"] is None
    # tds is tax deducted: never negative, and only on an entry that pays income
    bad = client.post("/api/transactions", headers=H, json={
        "instrument_id": iid, "type": "DIVIDEND", "date": TODAY.isoformat(), "amount": 900, "tds": -1})
    assert bad.status_code == 400
    bad = client.post("/api/transactions", headers=H, json={
        "instrument_id": iid, "type": "BUY", "date": TODAY.isoformat(), "quantity": 1, "amount": 3000, "tds": 10})
    assert bad.status_code == 400
    # /start/more carries it too
    more = client.get("/api/start/more", headers=H).json
    assert next(t for t in more["txns"] if t["type"] == "DIVIDEND")["tds"] == 100.0


def test_tax_carries_the_phase4_keys(client):
    buy(client)
    t = client.get("/api/tax", headers=H).json
    assert t["unrealised"] == {"gain": 0.0, "lt_gain": 0.0, "lt_lots": 0, "st_gain": 0.0, "st_lots": 0, "unknown_gain": 0.0,
                              "unknown_lots": 0, "tax_if_sold": 0.0, "slab_base": 0.0, "exemption_used": 0.0,
                              "note": t["unrealised"]["note"]}
    assert t["unrealised"]["note"]
    assert t["positions"] == [] and t["income_entries"] == [] and t["income_rows"] == []
    assert t["income_totals"] == {"dividends": 0.0, "interest": 0.0, "gross": 0.0, "tds": 0.0, "net": 0.0, "entries": 0, "payers": 0}
    assert t["estimate"]["tds_credit"] == 0.0
    assert "open_lots" in t["opportunities"]


def test_family_tax_merges_the_phase4_keys(client):
    buy(client)
    other = auth("other@example.com", "user")
    client.post("/api/transactions", headers=other, json={
        "type": "BUY", "date": (TODAY - timedelta(days=100)).isoformat(), "quantity": 5, "amount": 7000,
        "instrument": {"asset_class": "equity", "name": "INFY", "market": "India"}})
    fam = client.get("/api/tax", headers=auth("admin@example.com", "admin")).json
    assert len(fam["people"]) == 2
    assert fam["unrealised"]["lt_lots"] == 0 and fam["unrealised"]["note"]
    assert fam["positions"] == [] and fam["income_rows"] == [] and fam["income_entries"] == []
    assert fam["income_totals"]["payers"] == 0 and fam["estimate"]["tds_credit"] == 0.0


def test_after_tax_and_rates_return_the_neutral_shapes(client):
    buy(client)
    a = client.get("/api/tax/after-tax", headers=H).json
    assert a == {"slab_rate": a["slab_rate"], "surcharge_rate": 0.0, "cess": 0.04, "portfolio_xirr": None, "after_tax_xirr": None,
                 "drag_pts": None, "tax_if_sold_today": 0.0, "rows": [], "note": a["note"]}
    assert 0 < a["slab_rate"] <= 1 and a["note"]
    r = client.get("/api/tax/rates", headers=H).json
    assert set(r) == {"as_of", "rows", "mandate_note"} and r["as_of"] == TODAY.isoformat()
    assert [row["key"] for row in r["rows"]] == ["equity", "foreign_equity", "listed_other", "physical", "debt_old", "debt_new"]
    for row in r["rows"]:
        assert set(row) == {"key", "asset", "note", "lt_after_months", "ltcg_rate", "stcg_rate", "exemption"}
    assert r["rows"][0]["exemption"] and r["rows"][0]["exemption"].startswith("Section 112A")
    assert r["rows"][-1] | {"lt_after_months": None, "ltcg_rate": None, "stcg_rate": None} == r["rows"][-1]
    assert r["mandate_note"].startswith("Tax reads a scheme")
    # a guest (read-only) can see both
    g = auth("guest@example.com", "guest")
    assert client.get("/api/tax/after-tax", headers=g).status_code == 200
    assert client.get("/api/tax/rates", headers=g).status_code == 200


def test_performance_takes_a_benchmark_and_carries_the_phase4_keys(client, offline_prices):
    buy(client, symbol="TCS.NS", qty=40, amount=120000)
    p = client.get("/api/performance?benchmark=NIFTY50", headers=H).json
    m = p["metrics"]
    assert m["benchmark_key"] == "NIFTY50" and m["risk_free"] == 6.5
    for k in ("sortino", "worst_fall", "beta", "alpha_pct", "r2_pct", "capture", "coverage"):
        assert k in m
    assert m["sortino"] is not None and m["beta"] is not None and m["r2_pct"] is not None
    assert set(m["capture"]) == {"up", "down"} and set(m["capture"]["up"]) == {"pct", "months"}
    assert m["coverage"]["priced"] == 1 and m["coverage"]["total"] == 1 and m["coverage"]["value_pct"] == 100.0
    assert m["coverage"]["left_out"] == []
    assert p["rolling"] and p["rolling"][0]["period"] == "1 year" and p["rolling"][0]["years"] == 1
    assert set(p["rolling"][0]["portfolio"]) == {"worst", "average", "best", "made_money_pct", "beat_risk_free_pct", "starts"}
    assert p["series"] and all(pt["drawdown"] <= 0.0 for pt in p["series"])
    assert p["series"][0]["bench_index"] == 1.0 and all(pt["bench_index"] is not None for pt in p["series"])
    assert p["benchmarks"] and all("annualised" in b for b in p["benchmarks"])
    # the default is the first of the window's benchmarks; a lower-case key is accepted; an unknown one is a 400
    assert client.get("/api/performance", headers=H).json["metrics"]["benchmark_key"] == "NIFTY50"
    assert client.get("/api/performance?benchmark=gold", headers=H).json["metrics"]["benchmark_key"] == "GOLD"
    assert client.get("/api/performance?benchmark=XYZ", headers=H).status_code == 400
    # a segment with a narrower list still answers for any valid key
    assert client.get("/api/performance?segment=Equity%20(USA)&benchmark=GOLD", headers=H).status_code == 200


def test_start_more_carries_after_tax_and_rates(client, offline_prices):
    buy(client, symbol="TCS.NS", qty=40, amount=120000)
    more = client.get("/api/start/more", headers=H).json
    assert more["after_tax"]["rows"] == [] and more["after_tax"]["cess"] == 0.04
    assert more["rates"]["as_of"] == TODAY.isoformat()
    assert "sales" in more
