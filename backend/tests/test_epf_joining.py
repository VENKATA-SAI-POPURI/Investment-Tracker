"""EPF passbooks that arrive a year at a time, in any order: the balance must always be the passbook's own."""
import base64
import itertools
from datetime import date

import pytest
from conftest import USER, auth
from test_calculations import inst, port, txn
from test_epf_import import HEAD

from tracker import domain as d
from tracker.analytics.history import build_history
from tracker.analytics.overview import group_explain, group_view
from tracker.analytics.portfolio import epf_accrued
from tracker.analytics.simulate import epf_monthly_average
from tracker.importers import epf_passbook as ep

A, B = "ABCDE00000010000000001", "ABCDE00000020000000002"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def pays(y, first=4, last=15, each=5000):
    """Employee and employer each pay `each` on the 15th, months 4 (April) to 15 (next March)."""
    return [(f"{MONTHS[(m - 2) % 12]}-{y + (m > 13)}", f"15-{(m - 1) % 12 + 1:02d}-{y + (m > 12)}", "CR", "Cont. for Due-Month", each) for m in range(first, last + 1)]


def book(mid, y, opening, rows, interest):
    """One passbook; amounts are per share, and the closing balance follows from the rows."""
    text, bal = HEAD.format(mid=mid, fy=f"{y}-{y + 1}").replace("ACME LLP", "ACME LLP" if mid == A else "BETA LTD"), opening
    text += f"OB Int. Updated upto 01/04/{y} {opening:,} {opening:,} 0\n"
    for wage, day, way, what, amt in rows:
        text += f"{wage} {day} {way} {what} 0 0 {amt:,} {amt:,} 0\n"
        bal += amt if way == "CR" else -amt
    bal += interest
    return text + f"Total Contributions for the year [ {y} ] 0 0 0\nInt. Updated upto 31/03/{y + 1} {interest:,} {interest:,} 0\nClosing Balance as on 31/03/{y + 1} {bal:,} {bal:,} 0\n", bal


def load(batches, held=()):
    held, n = [dict(t) for t in held], 1000
    for b in batches:
        p = ep.plan([ep.parse(t) for t in b], held)
        held = [t for t in held if t["id"] not in p["remove"]]
        for t in p["transactions"]:
            if not t["duplicate"]:
                n += 1
                held.append({k: t[k] for k in ("date", "type", "amount", "notes")} | {"id": n, "source": "import:epf"})
    return held, p


def total(rows, *types):
    return round(sum(t["amount"] * (-1 if t["type"] == d.SELL else 1) for t in rows if not types or t["type"] in types), 2)


Y23, C23 = book(A, 2023, 0, pays(2023), 2269)
Y24, C24 = book(A, 2024, C23, pays(2024), 7406)
Y25, C25 = book(A, 2025, C24, pays(2025), 12967)


@pytest.mark.parametrize("order", list(itertools.permutations([Y23, Y24, Y25])))
def test_one_passbook_at_a_time_in_any_order(order):
    held, _ = load([[t] for t in order])
    assert total(held) == 2 * C25 and total(held, d.BUY) == 360000
    again, p = load([[Y23, Y24, Y25]], held)
    assert again == held and p["remove"] == [] and all(t["duplicate"] for t in p["transactions"])


def test_balances_an_earlier_import_counted_twice_are_put_right():
    doubled = [{k: t[k] for k in ("date", "type", "amount", "notes")} | {"source": "import:epf"}
               for y in (Y23, Y24, Y25) for t in ep.plan([ep.parse(y)])["transactions"]]
    doubled = [t | {"id": i + 1} for i, t in enumerate(doubled)]
    assert total(doubled) > 1.5 * 2 * C25
    held, p = load([[Y25]], doubled)
    assert total(held) == 2 * C25 and len(p["remove"]) == 2


def test_interest_posted_after_the_passbook_was_downloaded():
    early, _ = book(A, 2025, C24, pays(2025), 0)
    nxt, close = book(A, 2026, C25, pays(2026, 4, 6), 0)
    for batches in ([[early, nxt]], [[early], [nxt]], [[nxt], [early]], [[early], [nxt], [Y25]]):
        held, _ = load([[Y23, Y24], *batches])
        assert total(held) == 2 * close and total(held, d.BUY) == 390000, batches


def test_interest_added_while_money_moves_to_a_new_employer():
    moved = C24 + 20000
    old, _ = book(A, 2025, C24, pays(2025, 4, 7) + [("Jul-2025", "25-07-2025", "DR", "Claim Against - PARA 57(1)", moved)], 0)
    new, close = book(B, 2025, 0, [("Aug-2025", "10-08-2025", "CR", f"TRANSFER IN (Old Member Id- :{A} )", moved + 3500)] + pays(2025, 9, 15), 1000)
    for order in itertools.permutations([Y24, old, new]):
        for batches in ([[t] for t in order], [list(order)], [order[:1], order[1:]]):
            held, _ = load([[Y23], *batches])
            assert total(held) == 2 * close and total(held, d.BUY, d.SELL) == 240000 + 40000 + 70000
    # the same pay from two employers on the same day is two payments
    side, c2 = book(B, 2024, 0, pays(2024), 0)
    assert total(load([[Y23], [Y24], [side]])[0]) == 2 * (C24 + c2)


def test_the_opening_balance_earns_from_april_and_is_not_a_contribution():
    e = inst(d.EPF, rate=8.25)
    first = {**txn(e, d.BUY, "2025-04-01", 500000), "notes": f"Opening balance, FY 2025-26 ({A})"}
    tx = [first] + [txn(e, d.BUY, f"2025-{m:02d}-15", 10000) for m in (4, 5)]
    assert epf_accrued(tx, 8.25, date(2026, 3, 31)) == pytest.approx((500000 * 12 + 10000 * (11 + 10)) * 8.25 / 1200, abs=0.01)
    assert epf_monthly_average(tx, date(2025, 5, 20)) == 10000


def test_interest_is_a_gain_in_the_history_and_epf_is_compared_with_nothing():
    e = inst(d.EPF, rate=8.25)
    tx = [txn(e, d.BUY, f"{2025 + (m > 12)}-{(m - 1) % 12 + 1:02d}-15", 10000) for m in range(4, 16)] + [txn(e, d.CREDIT, "2026-03-31", 4537.5)]
    now = date(2026, 6, 30)
    p = port([e], tx, today=now)
    last = build_history([e], tx, {}, [], {}, today=now)["series"][-1]
    assert last["cost"] == p["positions"][0]["cost"] == 120000 and last["value"] == pytest.approx(p["positions"][0]["value"], abs=0.05)
    (g,) = [g for g in group_view(p, tx, {}, {}, [], now)["groups"] if g["key"] == d.GRP_EPF]
    assert g["bench"] is None and g["gain"] == 4537.5
    assert group_view(p, tx, {}, {}, [], now)["market"]["end_value"] is None
    # beside other holdings it counts as it is, in the totals and in the market's figure alike
    f = inst(d.FIXED_DEPOSIT, rate=7)
    both = [*tx, txn(f, d.BUY, "2025-06-30", 50000)]
    v = group_view(port([e, f], both, today=now), both, {}, {}, [], now)
    assert v["market"]["end_value"] == pytest.approx(124537.5 + 50000 * 1.07, abs=0.01)
    assert group_explain(p, tx, d.GRP_EPF, {}, [], now)["market"]["where"] is None


def test_a_gap_is_the_passbooks_own_difference_never_a_worked_out_amount():
    held, _ = load([[Y23], [Y25]])      # 2024-25 is missing: its contributions and interest arrive as one amount
    assert total(held) == 2 * C25
    assert [t["amount"] for t in held if t["type"] == d.CREDIT] == [2 * 2269, 2 * 12967]
    assert [t["amount"] for t in held if t["notes"].startswith("Carried")] == [2 * (C24 - C23)]
    held, _ = load([[Y24]], held)       # uploading it replaces that with the real entries
    assert total(held) == 2 * C25 and total(held, d.CREDIT) == 2 * (2269 + 7406 + 12967)


def test_saving_yearly_uploads_through_the_app(client, monkeypatch):
    texts = {"23": Y23, "24": Y24, "25": Y25}
    monkeypatch.setattr(ep, "pdf_text", lambda data, password=None: texts[data.decode()[5:]])
    h = auth(USER, "user")
    client.post("/api/transactions", headers=h, json={"type": "BUY", "date": "2025-04-02", "amount": 50000, "instrument": {"asset_class": "epf", "name": "PPF", "category": "PPF"}})
    for y in ("24", "23", "25"):
        files = [{"name": f"{y}.pdf", "file_data": base64.b64encode(b"%PDF-" + y.encode()).decode()}]
        seen = client.post("/api/smart/statement", headers=h, json={"files": files})
        assert seen.status_code == 200, seen.json
        saved = client.post("/api/smart/statement/save", headers=h, json={"files": files})
        assert saved.status_code == 200, saved.json
    ps = [p for p in client.get("/api/portfolio", headers=h).json["positions"] if p["asset_class"] == "epf"]
    assert {p["name"]: p["invested"] for p in ps} == {"PPF": 50000, "EPF": 360000}      # a PPF account is never the EPF one
    (e,) = [p for p in ps if p["name"] == "EPF"]
    assert e["invested"] + e["interest_credited"] == 2 * C25


def test_a_move_that_left_as_one_amount_and_arrived_as_two():
    """EPFO can send the whole balance at once and book it in the new account as the balance, then "INTEREST AMOUNT ONLY"."""
    sent, extra = 90000, 4000
    old = pays(2024, 4, 12, 10000) + [("Jan-2025", "26-02-2025", "DR", "Claim Against - PARA 57(2)", sent + extra)]
    a, left = book(A, 2024, 0, old, extra)
    who = f"(Old Member Id- :{A} )"
    new = [("Jan-2025", "01-02-2025", "CR", f"TRANSFER IN - SAME OFFICE {who}", sent), *pays(2024, 14, 14),
           ("Feb-2025", "01-03-2025", "CR", f"TRANSFER IN - INTEREST AMOUNT ONLY {who}", extra)]
    b, c1 = book(B, 2024, 0, new, 600)
    c, c2 = book(B, 2025, c1, pays(2025, 4, 10), 0)
    assert left == 0
    for n in (1, 2, 3):
        for order in itertools.permutations([a, b, c]):
            held, _ = load([list(order[:n]), *([t] for t in order[n:])])
            assert total(held) == 2 * c2 and total(held, d.BUY) == 2 * (90000 + 5000 + 35000)
            for batch in ([a, b, c], [a], [b], [c]):
                again, p = load([batch], held)
                assert total(again) == 2 * c2, p["notes"]
