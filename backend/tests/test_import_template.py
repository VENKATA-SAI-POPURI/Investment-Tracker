"""The spreadsheet template: downloaded from the app, filled in, and read back as the app's own CSV format."""
import base64
import io
from datetime import date

import openpyxl

from tracker import smart
from tracker.importers.csv_import import TEMPLATE_HEADERS

from conftest import GUEST, USER, auth

H = auth(USER, "user")


def _book(rows, sheet="Entries", header=TEMPLATE_HEADERS) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(header)
    for r in rows:
        ws.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _row(**kw):
    return [kw.get(h) for h in TEMPLATE_HEADERS]


def test_the_template_downloads_as_a_workbook_with_the_csv_headers(client):
    r = client.get("/api/import/template.xlsx", headers=H)
    assert r.status_code == 200
    assert r.headers["Content-Disposition"] == 'attachment; filename="investments-template.xlsx"'
    assert r.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    assert wb.sheetnames == ["Entries", "How to fill"]
    ws = wb["Entries"]
    assert [c.value for c in ws[1]] == TEMPLATE_HEADERS
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    assert [(r[1], r[2]) for r in rows] == [("BUY", "equity"), ("BUY", "mutual_fund"), ("BUY", "commodity")]
    assert rows[0][4] == "INFY.NS" and rows[1][4] == "AMFI:120503" and rows[1][11] == "Equity" and rows[2][11] == "Physical"
    help_rows = list(wb["How to fill"].iter_rows(values_only=True))
    assert [r[0] for r in help_rows[1:1 + len(TEMPLATE_HEADERS)]] == TEMPLATE_HEADERS
    text = "\n".join(str(c) for r in help_rows for c in r if c)
    assert "BUY, SELL or DIVIDEND" in text and "mutual_fund" in text and "YYYY-MM-DD" in text and "quantity is required for BUY and SELL" in text
    # Anyone signed in can fetch it, guests included; nobody signed out
    assert client.get("/api/import/template.xlsx", headers=auth(GUEST, "guest")).status_code == 200
    assert client.get("/api/import/template.xlsx").status_code == 401


def test_the_template_itself_previews_its_three_example_rows(client):
    data = client.get("/api/import/template.xlsx", headers=H).data
    assert smart.detect("investments-template.xlsx", data, None) == "csv"
    r = client.post("/api/smart/statement", headers=H, json={"files": [{"name": "investments-template.xlsx", "file_data": base64.b64encode(data).decode()}]})
    assert r.status_code == 200, r.json
    assert r.json["kind"] == "csv" and r.json["new"] == 3 and r.json["notes"] == []


def test_a_filled_workbook_is_read_as_the_csv_template(client):
    data = _book([_row(date=date(2026, 3, 4), type="BUY", asset_class="equity", name="Infosys", symbol="INFY.NS", quantity=10, amount=15000.0)])
    assert smart.detect("mine.xlsx", data, None) == "csv"
    text = smart.as_csv_text(data)
    assert text.splitlines()[0] == ",".join(TEMPLATE_HEADERS)
    assert text.splitlines()[1] == "2026-03-04,BUY,equity,Infosys,INFY.NS,10,15000,,,,,,"
    files = [{"name": "mine.xlsx", "file_data": base64.b64encode(data).decode()}]
    r = client.post("/api/smart/statement", headers=H, json={"files": files})
    assert r.status_code == 200, r.json
    assert r.json["label"] == "App template" and r.json["new"] == 1
    assert r.json["lines"] == [{"text": "Infosys", "value": "Buy · ₹15,000", "fresh": True}]
    s = client.post("/api/smart/statement/save", headers=H, json={"files": files})
    assert s.status_code == 200 and s.json["saved"] == 1, s.json
    (inst,) = client.get("/api/instruments", headers=H).json
    assert (inst["name"], inst["symbol"], inst["asset_class"]) == ("Infosys", "INFY.NS", "equity")
    assert client.post("/api/smart/statement", headers=H, json={"files": files}).json["new"] == 0


def test_other_workbooks_still_go_to_the_other_detectors():
    data = _book([("x", 1)], sheet="Sheet1", header=["hello", "world"])
    try:
        smart.detect("x.xlsx", data, None)
    except Exception as e:  # noqa: BLE001
        assert "asset_class" not in str(e)
    else:
        raise AssertionError("a workbook without the template headers must not be read as the template")
