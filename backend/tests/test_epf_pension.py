"""The pension (EPS) share of EPF contributions: counted and shown, never added to the balance."""
import base64

from tracker.importers import epf_passbook as ep

from conftest import USER, auth
from test_epf_import import HEAD, NEW

H = auth(USER, "user")
# Two months with a pension share of 1,250 each; the pension column is the fifth number on the row
WITH_EPS = HEAD.format(mid="ABCDE00000030000000003", fy="2024-2025") + """OB Int. Updated upto 01/04/2024 1,000 2,000 500
Apr-2024 01-05-2024 CR Cont. for the Due-Month
202405 25,000 0 3,000 1,750 1,250
May-2024 01-06-2024 CR Cont. for Due-Month 062024 25,000 0 3,000 1,750 1,250
Total Contributions for the year [ 2024 ] 6,000 3,500 2,500
Int. Updated upto 31/03/2025 100 200 0
Closing Balance as on 31/03/2025 7,100 5,700 3,000
"""


def test_plan_sums_the_pension_share_across_contributions_only():
    s = ep.parse(WITH_EPS)
    assert [e["pension"] for e in s["entries"]] == [1250.0, 1250.0]
    p = ep.plan([s])
    assert p["pension_total"] == 2500
    assert p["closing_balance"] == 12800                       # employee + employer only
    assert all(t["amount"] in (3000, 4750, 300) for t in p["transactions"])
    assert ep.plan([ep.parse(NEW)])["pension_total"] == 0      # NEW's rows carry no pension share


def test_the_preview_notes_the_pension_share(client, monkeypatch):
    monkeypatch.setattr(ep, "pdf_text", lambda data, password=None: {b"%PDF-p": WITH_EPS, b"%PDF-n": NEW}[data])
    one = [{"name": "p.pdf", "file_data": base64.b64encode(b"%PDF-p").decode()}]
    r = client.post("/api/smart/statement", headers=H, json={"files": one})
    assert r.status_code == 200, r.json
    assert "Pension (EPS) contributions in these passbooks: ₹2,500. They sit in a separate scheme and are not part of the EPF balance." in r.json["notes"]
    none = [{"name": "n.pdf", "file_data": base64.b64encode(b"%PDF-n").decode()}]
    assert not any("Pension" in n for n in client.post("/api/smart/statement", headers=H, json={"files": none}).json["notes"])
