import base64

from conftest import ADMIN, GUEST, OTHER, USER, auth


def buy(client, who, name="TCS", qty=10, amount=35000, date="2026-01-05", ac="equity", **extra):
    return client.post("/api/transactions", headers=who, json={
        "type": "BUY", "date": date, "quantity": qty, "amount": amount,
        "instrument": {"asset_class": ac, "name": name, "market": "India", "sector": "IT", **extra}})


def test_requires_auth(client):
    assert client.get("/api/portfolio").status_code == 401
    assert client.get("/api/ping").status_code == 200


def test_revoked_user_is_rejected(client, app):
    h = auth(USER, "user")
    assert client.get("/api/portfolio", headers=h).status_code == 200
    app.extensions["directory"].remove(USER)
    assert client.get("/api/portfolio", headers=h).status_code == 401


def test_buy_sell_and_oversell_validation(client):
    h = auth(USER, "user")
    r = buy(client, h)
    assert r.status_code == 201, r.json
    iid = r.json["instrument_id"]
    bad = client.post("/api/transactions", headers=h, json={"instrument_id": iid, "type": "SELL", "date": "2026-02-01",
                                                             "quantity": 11, "amount": 40000})
    assert bad.status_code == 400 and "held 10" in bad.json["error"]
    ok = client.post("/api/transactions", headers=h, json={"instrument_id": iid, "type": "SELL", "date": "2026-02-01",
                                                            "quantity": 4, "amount": 16000})
    assert ok.status_code == 201
    pos = next(p for p in client.get("/api/portfolio", headers=h).json["positions"] if p["id"] == iid)
    assert pos["quantity"] == 6 and pos["realized"] == 2000


def test_guest_is_read_only(client):
    assert buy(client, auth(GUEST, "guest")).status_code == 403


def test_users_only_see_their_own_data(client):
    buy(client, auth(USER, "user"), name="Infosys")
    assert client.get("/api/instruments", headers=auth(OTHER, "user")).json == []
    assert len(client.get("/api/instruments", headers=auth(ADMIN, "admin")).json) == 1
    assert len(client.get("/api/instruments", headers=auth(ADMIN, "admin", view_as=OTHER)).json) == 0


def test_mf_buy_creates_linked_capital_flow_that_follows_edits(client):
    h = auth(USER, "user")
    t = buy(client, h, name="Axis ELSS", ac="mutual_fund", qty=5, amount=500, category="ELSS").json
    flows = client.get("/api/cash?account=capital", headers=h).json
    assert len(flows) == 1 and flows[0]["amount"] == 500 and flows[0]["transaction_id"] == t["id"]
    client.put(f"/api/transactions/{t['id']}", headers=h, json={"amount": 750})
    assert client.get("/api/cash?account=capital", headers=h).json[0]["amount"] == 750
    client.delete(f"/api/transactions/{t['id']}", headers=h)
    assert client.get("/api/cash?account=capital", headers=h).json == []


def test_p2p_loan_repayment_and_escrow(client):
    h = auth(USER, "user")
    loan = client.post("/api/p2p/loans", headers=h, json={"name": "Borrower", "ref2": "LOA-1", "date": "2026-01-01",
                                                          "amount": 1000, "tenure_months": 3, "rate": 40}).json
    assert loan["ref"] == "P2P-001" and loan["maturity_date"] == "2026-04-05"
    r = client.post("/api/transactions", headers=h, json={"instrument_id": loan["id"], "type": "REPAYMENT",
                                                           "date": "2026-02-05", "amount": 360, "principal": 330})
    assert r.status_code == 201
    pos = next(p for p in client.get("/api/portfolio", headers=h).json["positions"] if p["id"] == loan["id"])
    assert pos["outstanding"] == 670 and pos["interest"] == 30
    # the loan was funded from the P2P wallet; the repayment went to the bank and left the wallet alone
    escrow = client.get("/api/cash?account=p2p_escrow", headers=h).json
    assert len(escrow) == 1 and escrow[0]["kind"] == "Loan funded" and escrow[0]["direction"] == "out"
    capital = client.get("/api/cash?account=capital", headers=h).json
    assert [(c["direction"], c["amount"]) for c in capital] == [("out", 360)]


def test_settings_validation(client):
    h = auth(ADMIN, "admin")
    bad = client.put("/api/settings/targetAllocation", headers=h, json={"value": {"Equity (India)": 50}})
    assert bad.status_code == 400
    ok = client.put("/api/settings/targetAllocation", headers=h,
                    json={"value": {"Equity (India)": 60, "Mutual Funds": 40}})
    assert ok.status_code == 200
    assert client.get("/api/settings", headers=h).json["targetAllocation"]["Mutual Funds"] == 40


def test_csv_import_preview_and_commit(client):
    h = auth(USER, "user")
    csv = ("date,type,asset_class,name,symbol,quantity,amount\n"
           "2026-01-02,BUY,equity,HDFC Bank,HDFCBANK.NS,5,8000\n"
           "2026-01-03,SELL,equity,HDFC Bank,HDFCBANK.NS,2,3300\n")
    prev = client.post("/api/transactions/import/preview", headers=h, json={"csv": csv}).json
    assert len(prev["rows"]) == 2 and not prev["errors"]
    res = client.post("/api/transactions/import/commit", headers=h, json={"rows": prev["rows"]}).json
    assert res["imported"] == 2
    again = client.post("/api/transactions/import/preview", headers=h, json={"csv": csv}).json
    assert all(r["duplicate"] for r in again["rows"])


def test_family_switcher_scopes_reads_and_writes(client):
    me, other = auth(ADMIN, "admin"), auth(OTHER, "user")
    buy(client, other, name="INFY")
    as_member = {**me, "X-Portfolio": OTHER}
    names = [p["name"] for p in client.get("/api/portfolio", headers=as_member).json["positions"]]
    assert names == ["INFY"]
    # a purchase made while a member is selected belongs to that member
    assert buy(client, as_member, name="HDFC Bank").status_code == 201
    mine = client.get("/api/portfolio", headers=other).json["positions"]
    assert sorted(p["name"] for p in mine) == ["HDFC Bank", "INFY"]
    fam = client.get("/api/portfolios", headers=me).json
    assert fam["family"] and fam["members"][0]["self"]
    assert client.get("/api/portfolios", headers=other).json["family"] is False
    # members cannot widen their own scope
    assert len(client.get("/api/portfolio", headers={**other, "X-Portfolio": "family"}).json["positions"]) == 2


def test_reports_render_and_export(client):
    h = auth(USER, "user")
    buy(client, h)
    client.post("/api/transactions", headers=h, json={"type": "BUY", "date": "2026-01-10", "amount": 5000,
                                                      "instrument": {"asset_class": "epf", "name": "EPF"}})
    cat = client.get("/api/reports", headers=h).json
    assert {r["key"] for r in cat["reports"]} == {"summary", "holdings", "performance", "capital_gains", "schedule_112a", "income", "transactions"}
    for key in ("summary", "holdings", "transactions", "income", "capital_gains", "schedule_112a"):
        r = client.get(f"/api/reports/{key}", headers=h)
        assert r.status_code == 200, (key, r.json)
        assert r.json["columns"] and "rows" in r.json
    xl = client.get("/api/reports/holdings/export.xlsx", headers=h)
    assert xl.status_code == 200 and xl.data[:2] == b"PK"


SHARED_READS = ("/api/overview", "/api/answers", "/api/networth", "/api/checks", "/api/portfolio", "/api/tax")


def test_shared_context_builds_the_portfolio_once_per_write(client, offline_prices, monkeypatch):
    import tracker.services as services
    calls = []
    real = services.compute_portfolio
    monkeypatch.setattr(services, "compute_portfolio", lambda *a, **k: calls.append(1) or real(*a, **k))
    h = auth(USER, "user")
    assert buy(client, h, symbol="TCS.NS").status_code == 201
    for path in SHARED_READS:
        assert client.get(path, headers=h).status_code == 200, path
    assert len(calls) == 1
    assert buy(client, h, name="Infosys", symbol="INFY.NS").status_code == 201  # a write invalidates once
    for path in SHARED_READS:
        assert client.get(path, headers=h).status_code == 200, path
    assert len(calls) == 2


def test_portfolio_response_is_a_copy_and_tax_keeps_realised_lots(client):
    h = auth(USER, "user")
    iid = buy(client, h, date="2026-05-04").json["instrument_id"]
    sell = client.post("/api/transactions", headers=h, json={"instrument_id": iid, "type": "SELL", "date": "2026-06-01",
                                                              "quantity": 4, "amount": 16000})
    assert sell.status_code == 201
    first = client.get("/api/tax", headers=h).json
    port = client.get("/api/portfolio", headers=h).json
    assert "realized_lots" not in port and port["positions"]
    again = client.get("/api/tax", headers=h).json
    assert again["realized"] and again["realized"] == first["realized"]
    assert again["total_realized"] == 2000 and again["fy"] in again["years"]
    assert client.get("/api/tax?fy=FY2025-26", headers=h).json["realized"] == []


def test_peek_reads_the_memo_without_building_it(app, client, offline_prices):
    h = auth(USER, "user")
    buy(client, h, symbol="TCS.NS")
    svc = app.extensions["services"]
    assert svc.peek_performance(USER) is None
    assert client.get("/api/performance", headers=h).status_code == 200
    assert svc.peek_performance(USER) is not None
    buy(client, h, name="Infosys", symbol="INFY.NS")  # a ledger write makes the entry stale
    assert svc.peek_performance(USER) is None


def test_refresh_stores_the_nifty_quote_and_keeps_it_on_failure(app, client, monkeypatch):
    import json
    from tracker import prices as px
    h = auth(USER, "user")
    buy(client, h, symbol="TCS.NS")
    seen = []

    def quotes(syms, timeout=15):
        seen.append(list(syms))
        return {s: ({"price": 24100.0, "prev_close": 24000.0, "date": "2026-11-13"} if s == "^NSEI" else
                    {"price": 3600.0, "prev_close": 3550.0} if s == "TCS.NS" else None) for s in syms}
    monkeypatch.setattr(px, "fetch_quotes", quotes)
    svc, ledger = app.extensions["services"], app.extensions["ledger"]
    res = svc.refresh_prices(USER, force=True)
    assert "^NSEI" in seen[0] and "TCS.NS" in seen[0] and len(seen) == 1   # one batch
    assert res["failed"] == [] and res["updated"] == 1                     # the index is not a holding
    assert json.loads(ledger.system_value("quote:^NSEI")) == {"price": 24100.0, "prev_close": 24000.0, "date": "2026-11-13"}
    stamp = ledger.system_value("prices:last_refresh")
    ledger.set_system_value("prices:last_refresh", "2026-01-01T00:00:00+00:00")
    monkeypatch.setattr(px, "fetch_quotes", lambda syms, timeout=15: {s: None for s in syms})
    res = svc.refresh_prices(USER, force=True)
    assert json.loads(ledger.system_value("quote:^NSEI"))["price"] == 24100.0
    # an outage (no holding quote came back) does not stamp prices as refreshed
    assert stamp and ledger.system_value("prices:last_refresh") == "2026-01-01T00:00:00+00:00"
    assert res["updated"] == 0 and res["failed"] == ["TCS.NS"] and res["last_refresh"] == "2026-01-01T00:00:00+00:00"


def _xlsx(blocks: list[list[tuple]]) -> str:
    """A workbook with one sheet per block, base64-encoded the way the frontend uploads it."""
    import base64
    import io
    import openpyxl
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for i, rows in enumerate(blocks):
        ws = wb.create_sheet(f"S{i}")
        for r in rows:
            ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


ORDER_HDR = ("Order ID", "Loan ID", "Lending Type", "Interest Rate (%)", "Tenure (months)", "Loan Order Amount (₹)",
             "Repayment Type", "LenDenClub Score", "Order Date", "Disbursement Date", "Disbursed Amount (₹)",
             "Cancellation Date", "Cancelled Amount (₹)", "Loan Status", "Platform Fee (₹)")
LOAN_HDR = ("Lending Type", "Product", "Order ID", "Loan ID", "Repayment Type", "Disbursement Date", "Repayment Start Date",
            "Invested Amount (₹)", "Interest Rate (%p.a.)", "Tenure (in months)", "LDC Score", "Loan Status", "DPD",
            "Total Received (₹)", "Principal Received (₹)", "Interest Received (₹)", "NPA Recovery (₹)", "Platform Fee (₹)",
            "Recovery Fees (₹)", "Recovery Expenses (₹)", "Net Received  (sent to bank) (₹)", "Absolute Return (%)",
            "Annualised Net Return (%)", "Principal Outstanding (₹)", "NPA (₹)", "Closure / NPA Date")


def _investment_report(loans):
    head = [("Investment report",), (), ("Period summary",), ("From Date", "01/01/2026"), ("To Date", "10/04/2026"),
            ("Disbursed/ invested amount", sum(l[7] for l in loans)), ()]
    return [[("Order Level Summary",), ("Lending Type", "Order ID")], head + [LOAN_HDR, *loans]]


def test_lenden_reports_reconcile_on_net_cash(client):
    h = auth(USER, "user")
    loan = client.post("/api/p2p/loans", headers=h, json={"ref2": "LOA-A", "date": "2026-01-02", "amount": 1000,
                                                          "tenure_months": 3}).json
    # One EMI already recorded the app's way: cash to the bank (after the ₹3 fee), fee kept for reference
    client.post("/api/transactions", headers=h, json={"instrument_id": loan["id"], "type": "REPAYMENT", "date": "2026-02-01",
                                                       "amount": 360, "principal": 333.33, "fees": 3})
    order = [("Lender Details",), ("From Date", "01/01/2026"), ("To Date", "10/04/2026"), ("Order Amount", "₹1500.0"), (),
             ORDER_HDR,
             ("11", "LOA-A", "MANUAL_LENDING", 40, 3, 1000, "MONTHLY", 750, "02/01/2026", "02/01/2026", 1000, None, 0, "DISBURSED", 0),
             ("22", "LOA-B", "LUMPSUM", 36, 2, 500, "MONTHLY", 780, "05/03/2026", "05/03/2026", 500, None, 0, "DISBURSED", 0),
             ("22", "LOA-C", "LUMPSUM", 36, 2, 500, "MONTHLY", 780, "05/03/2026", "05/03/2026", 0, "06/03/2026", 500, "CANCELLED", 0)]
    report = _investment_report([
        ("Manual", "Personal Loan", "11", "LOA-A", "Monthly", "02/01/2026", "01/02/2026", 1000, 40, 3, 750, "CLOSED", "0",
         1090, 1000, 90, 0, 9, 0, 0, 1081, 8.1, 40, 0, 0, "01/04/2026"),
        ("Lumpsum", "Personal Loan", "22", "LOA-B", "Monthly", "05/03/2026", "01/04/2026", 500, 36, 2, 780, "ACTIVE", "1-30",
         265, 250, 15, 0, 2, 0, 0, 263, "—", "—", 250, 0, "—")])
    files = [{"name": "order.xlsx", "file_data": _xlsx([order])}, {"name": "report.xlsx", "file_data": _xlsx(report)}]
    pv = client.post("/api/p2p/import/preview", headers=h, json={"files": files})
    assert pv.status_code == 200, pv.json
    p = pv.json
    assert [f["kind"] for f in p["files"]] == ["order_report", "investment_report"]
    assert p["files"][1]["summary"]["invested"] == 1500 and p["review"] == []
    # LOA-A: the rest of the loan, measured on net cash (1081 − 360), dated on closure
    (rp,) = p["repayments"]
    assert (rp["loan_id"], rp["date"], rp["amount"], rp["principal"], rp["fees"]) == ("LOA-A", "2026-04-01", 721, 666.67, 6)
    assert [(s["loan_id"], s["new_status"]) for s in p["status_changes"]] == [("LOA-A", "closed")]
    # LOA-B is new (LOA-C was cancelled): created with its receipts so far, on the latest EMI date
    (nl,) = p["new_loans"]
    assert nl["loan_id"] == "LOA-B" and nl["lending_type"] == "Lumpsum" and nl["order_id"] == "22"
    assert nl["repayment"]["date"] == "2026-04-01" and nl["repayment"]["amount"] == 263 and nl["maturity_date"] == "2026-05-01"
    assert p["overdue"] == [] and p["details"][0]["fields"]["category"] == "Manual"

    done = client.post("/api/p2p/import/commit", headers=h, json=p).json
    assert done == {"loans_added": 1, "repayments": 1, "status_updated": 1, "details_filled": 1, "errors": []}
    pos = {x["ref2"]: x for x in client.get("/api/portfolio", headers=h).json["positions"] if x["asset_class"] == "p2p"}
    a, b = pos["LOA-A"], pos["LOA-B"]
    assert a["status"] == "closed" and a["principal_repaid"] == 1000 and a["interest"] == 81 and a["category"] == "Manual"
    assert b["outstanding"] == 250 and b["interest"] == 13 and b["sub_category"] == "22"
    # Importing the same files again finds nothing left to do
    again = client.post("/api/p2p/import/preview", headers=h, json={"files": files}).json
    assert not (again["new_loans"] or again["repayments"] or again["status_changes"] or again["details"])
    assert again["overdue"] == [{"loan_id": "LOA-B", "ref": "P2P-002", "dpd": "1-30"}]


def _manual_loan(principal, interest, fee, net, status="ACTIVE", closed="—"):
    return ("Manual", "Personal Loan", "11", "LOA-A", "Monthly", "02/01/2026", "01/02/2026", 1000, 40, 3, 750, status, "0",
            principal + interest, principal, interest, 0, fee, 0, 0, net, "—", "—", 1000 - principal, 0, closed)


def test_lenden_records_a_repayment_whose_fee_is_more_than_its_interest(client):
    h = auth(USER, "user")
    loan = client.post("/api/p2p/loans", headers=h, json={"ref2": "LOA-A", "date": "2026-01-02", "amount": 1000, "tenure_months": 3}).json
    client.post("/api/transactions", headers=h, json={"instrument_id": loan["id"], "type": "REPAYMENT", "date": "2026-02-01",
                                                       "amount": 360, "principal": 333.33, "fees": 3})
    # since then: ₹30.48 principal, no interest, ₹0.26 more fee, so ₹30.22 of cash
    files = [{"name": "r.xlsx", "file_data": _xlsx(_investment_report([_manual_loan(363.81, 29.67, 3.26, 390.22)]))}]
    p = client.post("/api/p2p/import/preview", headers=h, json={"files": files}).json
    assert p["review"] == []
    (rp,) = p["repayments"]
    assert (rp["amount"], rp["principal"], rp["fees"], rp["interest"]) == (30.22, 30.48, 0.26, -0.26)
    done = client.post("/api/p2p/import/commit", headers=h, json=p).json
    assert done["repayments"] == 1 and done["errors"] == []
    pos = next(x for x in client.get("/api/portfolio", headers=h).json["positions"] if x["id"] == loan["id"])
    assert pos["principal_repaid"] == 363.81 and pos["outstanding"] == 636.19 and pos["interest"] == 26.41 and pos["fees"] == 3.26
    # nothing left on a second import, and the entry can still be corrected without retyping the fee
    again = client.post("/api/p2p/import/preview", headers=h, json={"files": files}).json
    assert again["repayments"] == [] and again["review"] == []
    t = next(t for t in client.get("/api/transactions", headers=h).json if t["type"] == "REPAYMENT" and t["amount"] == 30.22)
    assert client.put(f"/api/transactions/{t['id']}", headers=h, json={"notes": "checked"}).status_code == 200
    steps = client.get(f"/api/trace/txn/{t['id']}", headers=h).json["steps"]
    assert "fee was more than the interest" in next(s for s in steps if s["key"] == "split")["text"]
    # dated 1 April, so it is alone in the new tax year: the loss counts for nothing there, and last year keeps its own
    assert t["date"] == "2026-04-01"
    taxes = client.get("/api/start/more", headers=h).json["taxes"]
    assert taxes["FY2025-26"]["income"]["p2p_interest"] == 26.67 and taxes["FY2026-27"]["income"]["p2p_interest"] == 0


def test_lenden_still_asks_when_the_fee_does_not_explain_the_gap(client):
    h = auth(USER, "user")
    loan = client.post("/api/p2p/loans", headers=h, json={"ref2": "LOA-A", "date": "2026-01-02", "amount": 1000, "tenure_months": 3}).json
    client.post("/api/transactions", headers=h, json={"instrument_id": loan["id"], "type": "REPAYMENT", "date": "2026-02-01",
                                                       "amount": 360, "principal": 333.33, "fees": 3})
    files = [{"name": "r.xlsx", "file_data": _xlsx(_investment_report([_manual_loan(363.81, 25.0, 3.26, 385.55)]))}]
    p = client.post("/api/p2p/import/preview", headers=h, json={"files": files}).json
    assert p["repayments"] == [] and "doesn't explain the gap" in p["review"][0]["message"]
    bad = client.post("/api/transactions", headers=h, json={"instrument_id": loan["id"], "type": "REPAYMENT", "date": "2026-03-01",
                                                             "amount": 90, "principal": 100, "fees": 2})
    assert bad.status_code == 400 and "platform fee" in bad.json["error"]


def test_a_p2p_fee_loss_does_not_reduce_tax_on_other_income(client):
    h = auth(USER, "user")
    loan = client.post("/api/p2p/loans", headers=h, json={"ref2": "LOA-A", "date": "2026-04-02", "amount": 1000, "tenure_months": 3}).json
    client.post("/api/transactions", headers=h, json={"instrument_id": loan["id"], "type": "REPAYMENT", "date": "2026-05-01",
                                                       "amount": 99, "principal": 100, "fees": 1})
    tax = client.get("/api/start/more", headers=h).json["taxes"]["FY2026-27"]
    assert tax["income"]["p2p_interest"] == 0 and tax["income_total"] == 0 and tax["estimate"]["income_tax"] == 0


def test_lenden_flags_reports_showing_less_than_recorded(client):
    h = auth(USER, "user")
    loan = client.post("/api/p2p/loans", headers=h, json={"ref2": "LOA-A", "date": "2026-01-02", "amount": 1000,
                                                          "tenure_months": 3}).json
    client.post("/api/transactions", headers=h, json={"instrument_id": loan["id"], "type": "REPAYMENT", "date": "2026-02-01",
                                                       "amount": 700, "principal": 600})
    report = _investment_report([("Manual", "Personal Loan", "11", "LOA-A", "Monthly", "02/01/2026", "01/02/2026", 1000, 40,
                                  3, 750, "ACTIVE", "0", 400, 333, 67, 0, 3, 0, 0, 397, "—", "—", 667, 0, "—")])
    p = client.post("/api/p2p/import/preview", headers=h, json={"files": [{"name": "r.xlsx", "file_data": _xlsx(report)}]}).json
    assert p["repayments"] == [] and len(p["review"]) == 1 and "less received" in p["review"][0]["message"]
    bad = client.post("/api/p2p/import/preview", headers=h, json={"files": [{"name": "x.xlsx", "file_data": _xlsx([[("hello",)]])}]})
    assert bad.status_code == 400 and "x.xlsx" in bad.json["error"]


KITE_HDR = ("", "Symbol", "ISIN", "Trade Date", "Exchange", "Segment", "Series", "Trade Type", "Auction", "Quantity", "Price",
            "Trade ID", "Order ID", "Order Execution Time")


def _kite_book(trades):
    """Kite's .xlsx layout: a few header lines, then the table starting in column B."""
    head = [("", "Client ID", "AB1234"), (), ("", "Tradebook for Equity from 2026-04-01 to 2026-06-30"), ()]
    body = [("", sym, "INE000000000", day, ex, "EQ", "EQ", side, False, qty, price, f"T{n}", f"O{n}", f"{day}T10:00:00")
            for n, (sym, day, ex, side, qty, price) in enumerate(trades)]
    return [{"name": "tradebook-AB1234-EQ.xlsx", "file_data": _xlsx([head + [KITE_HDR, *body]])}]


def test_kite_tradebook_splits_combined_entries_and_adds_missing_trades(client):
    h = auth(USER, "user")
    # The app holds one combined row for three Kite fills, an IPO allotment, and a buy ₹10 off Kite's figure
    red = buy(client, h, name="Redington", symbol="REDINGTON.NS", qty=30, amount=6300, date="2026-05-13").json["instrument_id"]
    ipo = buy(client, h, name="Jio", symbol="JPL.NS", qty=12, amount=13428, date="2026-05-20").json["instrument_id"]
    gold = buy(client, h, name="Goldbees", symbol="GOLDBEES.NS", qty=10, amount=1010, date="2026-05-26", ac="commodity").json["instrument_id"]
    files = _kite_book([("REDINGTON", "2026-05-13", "NSE", "buy", 10, 200), ("REDINGTON", "2026-05-13", "BSE", "buy", 5, 200),
                        ("REDINGTON", "2026-05-14", "NSE", "buy", 15, 220), ("JPL", "2026-05-20", "BSE", "sell", 12, 1356.5),
                        ("GOLDBEES", "2026-05-26", "NSE", "buy", 10, 100), ("KEC", "2026-06-02", "NSE", "buy", 5, 325.1)])
    pv = client.post("/api/import/tradebook/preview", headers=h, json={"files": files})
    assert pv.status_code == 200, pv.json
    st = {s["symbol"]: s for s in pv.json["stocks"]}
    assert pv.json["trades"] == 6 and pv.json["from_date"] == "2026-04-01" and pv.json["client_ids"] == ["AB1234"]
    (split,) = st["REDINGTON"]["split"]
    assert [r["id"] for r in split["remove"]] and [(r["date"], r["quantity"], r["amount"]) for r in split["add"]] == \
        [("2026-05-13", 15, 3000), ("2026-05-14", 15, 3300)]
    assert st["REDINGTON"]["add"] == [] and split["selected"]
    assert st["JPL"]["kept"][0]["quantity"] == 12 and st["JPL"]["add"][0]["type"] == "SELL"   # IPO stays; the sale is added
    (fix,) = st["GOLDBEES"]["corrections"]
    assert (fix["app_amount"], fix["kite_amount"], fix["selected"]) == (1010, 1000, False)
    assert st["KEC"]["instrument_id"] is None and st["KEC"]["new_instrument"]["symbol"] == "KEC.NS"

    stocks = [{**s, "corrections": []} for s in pv.json["stocks"]]  # leave the amount difference alone
    res = client.post("/api/import/tradebook/commit", headers=h, json={"stocks": stocks}).json
    assert (res["added"], res["removed"], res["corrected"]) == (4, 1, 0), res  # two Redington days, the Jio sale, KEC
    pos = {p["name"]: p for p in client.get("/api/portfolio", headers=h).json["positions"]}
    assert pos["Redington"]["quantity"] == 30 and pos["Redington"]["cost"] == 6300     # same holding, now per trade
    assert pos["Jio"]["quantity"] == 0 and pos["Jio"]["realized"] == 2850
    assert pos["Goldbees"]["cost"] == 1010 and pos["KEC"]["quantity"] == 5
    again = client.post("/api/import/tradebook/preview", headers=h, json={"files": files}).json
    assert all(not (s["add"] or s["split"] or s["review"]) for s in again["stocks"])
    assert [len(s["corrections"]) for s in again["stocks"] if s["corrections"]] == [1]
    assert {red, ipo, gold} <= {p["id"] for p in pos.values()}


def test_kite_tradebook_csv_and_guards(client):
    h = auth(USER, "user")
    csv = ("symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time\n"
           "ONGC,INE213A01029,2026-05-13,NSE,EQ,EQ,sell,false,5,250,1,1,2026-05-13T10:00:00\n"
           "NIFTY26MAYFUT,,2026-05-13,NFO,FO,,buy,false,50,22000,2,2,2026-05-13T10:00:00\n")
    files = [{"name": "tradebook.csv", "file_data": base64.b64encode(csv.encode()).decode()}]
    pv = client.post("/api/import/tradebook/preview", headers=h, json={"files": files}).json
    (ongc,) = pv["stocks"]
    assert pv["trades"] == 1 and ongc["add"][0]["type"] == "SELL"
    res = client.post("/api/import/tradebook/commit", headers=h, json={"stocks": pv["stocks"]}).json
    assert res["added"] == 0 and "sold without a matching buy" in res["results"][0]["error"]
    # Tradebooks dropped into the template CSV importer are sent to the reconciling import instead
    bad = client.post("/api/transactions/import/preview", headers=h, json={"csv": csv})
    assert bad.status_code == 400 and "Kite tradebook" in bad.json["error"]


# ── wave 2: /brief, /actions and the status POST (SPEC §7.2–§7.4, AMENDMENTS E3–E13) ──

BRIEF_KEYS = {"status", "hero", "vitals", "actions", "on_track", "why", "allocation", "upcoming", "tax", "deploy",
              "freshness", "pending", "empty", "context_line", "assumptions_check", "market_state",
              "assumptions", "cushion", "risk_est"}   # H11: the P1 fields services adds to build_brief's A6 keys
ACTIONS_KEYS = {"summary", "actions", "planned", "done", "snoozed", "follow_through", "notes"}


