"""GET /assumptions (Phase 5 contract F): every Book row with its default and the figure in use, and inflation."""
from conftest import ADMIN, GUEST, USER, auth
from tracker import domain as d
from tracker.analytics import assumptions as A
from tracker.api.household_api import ASSUMPTIONS_NOTE, assumptions_view

H, AD, G = auth(USER, "user"), auth(ADMIN, "admin"), auth(GUEST, "guest")
LABELS = {"Equity (India)": "Indian stocks", "Equity (USA)": "US stocks", "Mutual Funds": "Mutual funds",
          "Commodity": "Gold & silver", "P2P": "P2P lending", "Fixed Deposits": "Fixed deposits", "EPF": "EPF", "NPS": "NPS",
          "MF_DEBT": "Debt mutual funds"}


def test_defaults_list_every_key_in_book_order(client):
    r = client.get("/api/assumptions", headers=H)
    assert r.status_code == 200
    v = r.json
    assert [s["key"] for s in v["segments"]] == list(A.KEYS)
    assert [s["label"] for s in v["segments"]] == [LABELS[k] for k in A.KEYS]
    for s in v["segments"]:
        mu, sigma = A.ASSUMPTIONS[s["key"]]
        want = round((mu - A.P2P_LOSS if s["key"] == d.SEG_P2P else mu) * 100, 2)
        assert s["default_return_pct"] == want and s["return_pct"] == want
        assert s["default_vol_pct"] == round(sigma * 100, 2) and s["vol_pct"] == s["default_vol_pct"]
        assert s["source"] == "default"
        assert set(s) == {"key", "label", "default_return_pct", "default_vol_pct", "return_pct", "vol_pct", "source"}
    by = {s["key"]: s for s in v["segments"]}
    assert by[d.SEG_P2P]["default_return_pct"] == 7.0          # 10 gross less 3 expected loss
    assert by[d.SEG_EQ_IN]["default_return_pct"] == 12.0 and by[d.SEG_EQ_IN]["default_vol_pct"] == 18.0
    assert by[d.SEG_EPF]["default_return_pct"] == 8.25
    assert v["inflation"] == {"default_pct": 6.0, "pct": 6.0, "source": "default"}
    assert v["note"] == ASSUMPTIONS_NOTE and "goal paths" in v["note"]
    assert client.get("/api/assumptions", headers=G).status_code == 200


def test_an_override_shows_as_in_use_and_the_rest_stay_default(client):
    r = client.put("/api/settings/assumptions", headers=H,
                   json={"value": {"segments": {d.SEG_EQ_IN: {"return_pct": 10, "vol_pct": 20}}, "inflation_pct": 5}})
    assert r.status_code == 200, r.json
    v = client.get("/api/assumptions", headers=H).json
    by = {s["key"]: s for s in v["segments"]}
    eq = by[d.SEG_EQ_IN]
    assert eq["return_pct"] == 10.0 and eq["vol_pct"] == 20.0 and eq["source"] == "override"
    assert eq["default_return_pct"] == 12.0 and eq["default_vol_pct"] == 18.0      # the default is still shown
    for k in A.KEYS:
        if k != d.SEG_EQ_IN:
            assert by[k]["source"] == "default" and by[k]["return_pct"] == by[k]["default_return_pct"]
    assert v["inflation"] == {"default_pct": 6.0, "pct": 5.0, "source": "override"}
    # the overrides are the member's: the admin's family view does not carry them
    assert client.get("/api/assumptions", headers=AD).json["inflation"]["source"] == "default"
    # clearing puts everything back
    assert client.put("/api/settings/assumptions", headers=H, json={"value": None}).status_code == 200
    v = client.get("/api/assumptions", headers=H).json
    assert all(s["source"] == "default" for s in v["segments"]) and v["inflation"]["source"] == "default"


def test_only_inflation_overridden(client):
    assert client.put("/api/settings/assumptions", headers=H, json={"value": {"inflation_pct": 7.5}}).status_code == 200
    v = client.get("/api/assumptions", headers=H).json
    assert all(s["source"] == "default" for s in v["segments"])
    assert v["inflation"] == {"default_pct": 6.0, "pct": 7.5, "source": "override"}


def test_the_view_rounds_to_two_places_and_skips_a_malformed_stored_row():
    v = assumptions_view({"assumptions": {"segments": {d.SEG_MF: {"return_pct": 9.876, "vol_pct": 14.321},
                                                       d.SEG_FD: {"return_pct": "7"}},
                                          "inflation_pct": 5.567}})
    by = {s["key"]: s for s in v["segments"]}
    assert by[d.SEG_MF] == {"key": d.SEG_MF, "label": "Mutual funds", "default_return_pct": 11.0, "default_vol_pct": 15.0,
                            "return_pct": 9.88, "vol_pct": 14.32, "source": "override"}
    assert by[d.SEG_FD]["source"] == "default" and by[d.SEG_FD]["return_pct"] == 7.0
    assert v["inflation"]["pct"] == 5.57 and v["inflation"]["source"] == "override"
    assert assumptions_view({})["inflation"]["source"] == "default"
    assert assumptions_view(None)["segments"][0]["source"] == "default"


def test_start_more_carries_the_same_view(client, offline_prices):
    client.put("/api/settings/assumptions", headers=H, json={"value": {"inflation_pct": 4}})
    more = client.get("/api/start/more", headers=H).json
    assert more["assumptions"] == client.get("/api/assumptions", headers=H).json
    assert more["assumptions"]["inflation"]["pct"] == 4.0 and [s["key"] for s in more["assumptions"]["segments"]] == list(A.KEYS)
