"""A CAS lists only folios with units: the preview says which funds in the app it leaves out."""
import base64

from tracker.importers import cas_import, epf_passbook

from conftest import USER, auth

H = auth(USER, "user")


def _fund(client, name, symbol, sell=False):
    r = client.post("/api/transactions", headers=H, json={"type": "BUY", "date": "2026-01-05", "amount": 10000, "quantity": 100,
                                                          "instrument": {"name": name, "asset_class": "mutual_fund", "symbol": symbol}})
    assert r.status_code == 201, r.json
    if sell:
        s = client.post("/api/transactions", headers=H, json={"type": "SELL", "date": "2026-02-05", "amount": 11000, "quantity": 100,
                                                              "instrument_id": r.json["instrument_id"]})
        assert s.status_code == 201, s.json
    return r.json["instrument_id"]


def _cas(funds):
    return {"file_type": "CAMS", "cas_type": "DETAILED", "investor": "X", "period": {"from": None, "to": "2026-02-28"}, "nps": [], "demat": [],
            "warnings": [], "funds": [{"key": n, "name": n, "amfi": a, "amc": "A", "folio": "1", "category": None, "closing_units": 100,
                                       "opening_only": False, "transactions": [{"date": "2026-01-05", "type": "BUY", "quantity": 100, "amount": 10000, "notes": None}]}
                                      for n, a in funds]}


def _preview(client):
    return client.post("/api/smart/statement", headers=H, json={"files": [{"name": "c.pdf", "file_data": base64.b64encode(b"%PDF-c").decode()}]})


def test_funds_held_in_the_app_but_missing_from_the_statement_are_named(client, monkeypatch):
    monkeypatch.setattr(epf_passbook, "pdf_text", lambda data, password=None: "Consolidated Account Statement")
    monkeypatch.setattr(cas_import, "parse", lambda pdf, pw: _cas([("Flexi Fund", "1")]))
    _fund(client, "Flexi Fund", "AMFI:1")
    r = _preview(client)
    assert r.status_code == 200 and r.json["notes"] == [], r.json
    _fund(client, "Other Fund", "AMFI:2")
    _fund(client, "Sold Fund", "AMFI:3", sell=True)          # exited in the app already: nothing to warn about
    r = _preview(client)
    assert r.json["notes"] == ["1 fund in the app is not in this statement: Other Fund. If you have exited them, ask for a CAS that "
                               "includes zero-balance folios; otherwise they stay at their last known units."]
    for k in range(4, 9):
        _fund(client, f"Fund {k}", f"AMFI:{k}")
    (note,) = _preview(client).json["notes"]
    assert note.startswith("6 funds in the app are not in this statement: Fund 4, Fund 5, Fund 6, Fund 7 and more. If you have exited them")
