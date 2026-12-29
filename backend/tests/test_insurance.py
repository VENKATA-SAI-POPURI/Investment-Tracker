"""Insurance (Phase 5, contract B): a policy record on the insurance asset kind, the /insurance view, mark paid, and
the premium reminder. Everything runs offline on conftest's fixtures."""
from datetime import date, timedelta

import pytest

from conftest import ADMIN, GUEST, OTHER, USER, auth
from tracker import assets

TODAY = date.today()
H = auth(USER, "user")
A = auth(ADMIN, "admin")
O = auth(OTHER, "user")
G = auth(GUEST, "guest")


def day(n):
    return (TODAY + timedelta(days=n)).isoformat()


def policy(client, headers=H, **over):
    body = {"kind": "insurance", "type": "health", "insurer": "Star", "name": "Family floater", "policy_no": "P-123",
            "covers": "Self, spouse and two children", "nominee": "Spouse", "cover": 1000000, "premium": 32000,
            "frequency": "yearly", "due_date": day(24), **over}
    r = client.post("/api/assets", headers=headers, json=body)
    assert r.status_code == 201, r.json
    return r.json


def view(client, headers=H):
    r = client.get("/api/insurance", headers=headers)
    assert r.status_code == 200, r.json
    return r.json


def listed(client, aid, headers=H):
    return next(a for a in client.get("/api/networth", headers=headers).json["rows"] if a["id"] == aid)


# ── the record ──
def test_a_health_policy_needs_no_value_and_carries_its_fields(client):
    p = policy(client)
    assert p["value"] == 0 and p["kind"] == "insurance" and p["type"] == "health" and p["insurer"] == "Star"
    assert p["policy_no"] == "P-123" and p["covers"].startswith("Self") and p["nominee"] == "Spouse"
    assert p["cover"] == 1000000 and p["premium"] == 32000 and p["frequency"] == "yearly" and p["status"] == "active"
    assert p["due_date"] == day(24) and p["ends"] is None
    row = listed(client, p["id"])
    assert row["type_label"] == "Health" and row["premium_year"] == 32000 and row["days_to_due"] == 24
    assert row["kind_label"] == "Insurance" and row["value"] == 0
    # the saved figure is recorded like any other asset's
    assert client.get("/api/networth/history", headers=H).status_code == 200


def test_premium_year_follows_the_frequency(client):
    monthly = policy(client, name="Car", type="vehicle", premium=1500, frequency="monthly")
    quarterly = policy(client, name="Bike", type="vehicle", premium=1500, frequency="quarterly")
    half = policy(client, name="Scooter", type="vehicle", premium=1500, frequency="half-yearly")
    none = policy(client, name="Old", type="other", premium=None)
    rows = {a["name"]: a for a in view(client)["policies"]}
    assert rows["Car"]["premium_year"] == 18000 and rows["Bike"]["premium_year"] == 6000
    assert rows["Scooter"]["premium_year"] == 3000 and rows["Old"]["premium_year"] == 0
    assert rows["Car"]["type_label"] == "Vehicle" and rows["Old"]["type_label"] == "Other"
    assert monthly["id"] != quarterly["id"] != half["id"] != none["id"]


@pytest.mark.parametrize("bad", [{"type": "pet"}, {"frequency": "weekly"}, {"status": "paused"}, {"premium": -1},
                                 {"cover": -5}, {"ends": "soon"}])
def test_an_unknown_value_is_a_400_in_plain_words(client, bad):
    body = {"kind": "insurance", "name": "Term plan", **bad}
    r = client.post("/api/assets", headers=H, json=body)
    assert r.status_code == 400 and r.json["error"]


def test_defaults_and_edits(client):
    p = policy(client, type=None, frequency=None, status=None, premium=None, cover=None, due_date=None)
    assert p["type"] == "other" and p["frequency"] == "yearly" and p["status"] == "active" and p["value"] == 0
    r = client.put(f"/api/assets/{p['id']}", headers=H, json={"type": "term", "cover": 5000000, "ends": "2050-06-30", "status": "lapsed"})
    assert r.status_code == 200, r.json
    assert r.json["type"] == "term" and r.json["cover"] == 5000000 and r.json["ends"] == "2050-06-30" and r.json["status"] == "lapsed"
    assert r.json["insurer"] == "Star"                                  # untouched fields stay
    assert listed(client, p["id"])["type_label"] == "Term life"


def test_other_kinds_still_need_a_value_and_carry_no_policy_fields(client):
    r = client.post("/api/assets", headers=H, json={"kind": "bank", "name": "HDFC"})
    assert r.status_code == 400 and "worth" in r.json["error"]
    r = client.post("/api/assets", headers=H, json={"kind": "loan", "name": "Car loan"})
    assert r.status_code == 400 and "owed" in r.json["error"]
    b = client.post("/api/assets", headers=H, json={"kind": "bank", "name": "HDFC", "value": 1000, "type": "health", "premium": 5})
    assert b.status_code == 201 and b.json["type"] is None and b.json["premium"] is None
    row = listed(client, b.json["id"])
    assert row["type_label"] is None and row["premium_year"] == 0 and row["days_to_due"] is None and row["ends"] is None
    loan = client.post("/api/assets", headers=H, json={"kind": "loan", "name": "Car loan", "value": 100000, "rate": 10, "emi": 5000})
    assert loan.status_code == 201 and listed(client, loan.json["id"])["ends"]       # a loan's `ends` is still its payoff month


# ── the view ──
def test_totals_count_active_policies_only(client):
    policy(client, name="Floater", type="health", cover=1000000, premium=32000)
    policy(client, name="Term plan", type="term", cover=20000000, premium=24000, due_date=day(100))
    policy(client, name="Endowment", type="life", cover=500000, premium=12000, frequency="monthly", value=150000, due_date=None)
    policy(client, name="Old term", type="term", cover=5000000, premium=9000, status="lapsed", due_date=day(5))
    policy(client, name="Car", type="vehicle", cover=800000, premium=9000, due_date=day(-3))
    v = view(client)
    assert v["total"] == 5 and v["active"] == 4
    assert v["life_cover"] == 20500000 and v["health_cover"] == 1000000
    assert v["premiums_year"] == 32000 + 24000 + 12000 * 12 + 9000
    assert v["note"] == assets.INSURANCE_NOTE
    # active first, then by due date, no due date last
    assert [p["name"] for p in v["policies"]] == ["Car", "Floater", "Term plan", "Endowment", "Old term"]
    # due within 60 days: the overdue car (negative days) then the floater; not the lapsed one nor the far term plan
    assert [(p["name"], p["days_left"]) for p in v["due"]] == [("Car", -3), ("Floater", 24)]


def test_the_view_is_the_callers_scope(client):
    policy(client, name="Mine")
    policy(client, headers=O, name="Theirs")
    assert [p["name"] for p in view(client)["policies"]] == ["Mine"]
    assert sorted(p["name"] for p in view(client, A)["policies"]) == ["Mine", "Theirs"]
    assert view(client, G)["total"] == 2
    more = client.get("/api/start/more", headers=H).json["insurance"]
    assert more["total"] == 1 and more["policies"][0]["name"] == "Mine"


# ── mark paid ──
def test_mark_paid_rolls_from_the_old_due_date_not_today(client):
    old = TODAY - timedelta(days=10)
    p = policy(client, due_date=old.isoformat())
    r = client.post(f"/api/assets/{p['id']}/paid", headers=H)
    assert r.status_code == 200, r.json
    want = old.replace(year=old.year + 1) if not (old.month == 2 and old.day == 29) else date(old.year + 1, 2, 28)
    assert r.json["due_date"] == want.isoformat()
    assert r.json["due_date"] < (TODAY + timedelta(days=360)).isoformat()      # not today + 1 year
    assert r.json["value"] == 0 and r.json["as_of"] == p["as_of"]
    q = policy(client, name="Bike", frequency="quarterly", due_date="2026-11-30")
    r = client.post(f"/api/assets/{q['id']}/paid", headers=H)
    assert r.status_code == 200 and r.json["due_date"] == "2027-02-28"       # the 30th clamps to the month's end
    m = policy(client, name="Car", frequency="monthly", due_date="2026-01-31")
    assert client.post(f"/api/assets/{m['id']}/paid", headers=H).json["due_date"] == "2026-02-28"
    h = policy(client, name="Scooter", frequency="half-yearly", due_date="2026-03-15")
    assert client.post(f"/api/assets/{h['id']}/paid", headers=H).json["due_date"] == "2026-09-15"


def test_mark_paid_refusals(client):
    b = client.post("/api/assets", headers=H, json={"kind": "bank", "name": "HDFC", "value": 1000}).json
    r = client.post(f"/api/assets/{b['id']}/paid", headers=H)
    assert r.status_code == 400 and "insurance" in r.json["error"]
    p = policy(client, due_date=None)
    r = client.post(f"/api/assets/{p['id']}/paid", headers=H)
    assert r.status_code == 400 and r.json["error"] == "Set the next due date first"
    theirs = policy(client, headers=O, name="Theirs")
    assert client.post(f"/api/assets/{theirs['id']}/paid", headers=H).status_code in (403, 404)
    assert client.post(f"/api/assets/{theirs['id']}/paid", headers=G).status_code == 403
    assert client.post(f"/api/assets/{theirs['id']}/paid", headers=A).status_code == 200    # the admin sees everyone


# ── net worth and the reminder ──
def test_net_worth_counts_a_surrender_value_only_when_there_is_one(client):
    policy(client, name="Term plan", type="term", cover=20000000)
    assert client.get("/api/networth", headers=H).json["owned"] == 0
    policy(client, name="Endowment", type="life", cover=500000, value=150000)
    nw = client.get("/api/networth", headers=H).json
    assert nw["owned"] == 150000 and nw["total"] == nw["investments"] + 150000


def test_the_premium_todo_links_to_insurance(client):
    policy(client, name="Term plan", type="term", due_date=day(2))
    policy(client, name="Car", type="vehicle", due_date=day(-4))
    policy(client, name="Old", type="term", due_date=day(1), status="lapsed")
    client.post("/api/assets", headers=H, json={"kind": "other", "name": "Club", "value": 100, "due_date": day(3)})
    todo = {t["title"].split(" ")[0]: t for t in client.get("/api/answers", headers=H).json["todo"] if t["id"].startswith("premium:")}
    assert todo["Term"]["link"] == "/insurance" and todo["Term"]["detail"] == "Mark paid once it is"
    assert todo["Car"]["link"] == "/insurance" and todo["Car"]["detail"] == "Paid? Mark it paid" and "was due" in todo["Car"]["title"]
    assert "Old" not in todo                                                  # a lapsed policy has no premium to pay
    assert todo["Club"]["link"] == "/own" and todo["Club"]["detail"] == "Other"   # other kinds as before
