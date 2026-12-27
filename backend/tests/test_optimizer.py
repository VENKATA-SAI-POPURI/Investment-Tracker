"""optimizer.suggest P2 (SPEC §6.13; AMENDMENTS E16, K1, K14): KEEP_SHARE a quarter, FD/P2P left to mature,
the E16 MF split without a ninth variable, and tax_if_sold on every trim row."""
from datetime import date


from tracker import domain as d
from tracker.analytics.portfolio import compute_portfolio
from tracker.analytics.tax import CHARGES_NOTE

TODAY = date(2025, 12, 1)          # FY2025-26: STCG 20%, LTCG 12.5% over ₹1.25 L
FY = "FY2025-26"


def T(id_, iid, date_, type_, qty=None, amount=0.0):
    return {"id": id_, "instrument_id": iid, "date": date_, "type": type_, "quantity": qty, "amount": amount,
            "amount_fc": None, "principal": None, "fees": None, "owner": "a"}


def I(id_, ac, name, **kw):
    base = {"id": id_, "owner": "a", "asset_class": ac, "name": name, "currency": "INR", "status": "active"}
    base.update(kw)
    base["tax_class"] = d.default_tax_class(ac, base.get("market"), base.get("category"), name)
    return base


def seg_port(values: dict, positions=None) -> dict:
    port = {"totals": {"value": sum(values.values())},
            "segments": [{"segment": k, "value": v} for k, v in values.items()]}
    if positions is not None:
        port["positions"] = positions
    return port


# ── moved from test_forecast.py (K1), with the K14 floor ──


# ── KEEP_SHARE (K14) ──


# ── FD and P2P are left to mature (K14) ──


# ── the E16 MF split: no ninth variable ──


# ── tax_if_sold on every trim row (K14) ──

def _equity_book():
    inst = [I(1, d.EQUITY, "Oldie", last_price=900.0, market="India"),
            I(2, d.EQUITY, "Newbie", last_price=600.0, market="India"),
            I(3, d.EQUITY, "Loser", last_price=950.0, market="India")]
    txns = [T(1, 1, "2023-06-01", d.BUY, 200, 100000), T(2, 2, "2025-06-01", d.BUY, 200, 100000),
            T(3, 3, "2025-03-01", d.BUY, 100, 100000)]
    return compute_portfolio(inst, txns, None, today=TODAY), txns, inst


def test_charges_note_reaches_the_sell_plan():
    from tracker.analytics.tax import plan_sales
    port, txns, inst = _equity_book()
    res = plan_sales(port, txns, inst, [], slab_rate=0.30, today=TODAY)
    assert res == {"legs": [], "tax_total": 0.0, "exemption_used": 0.0, "note": res["note"]}
    assert CHARGES_NOTE in res["note"] and "₹1.25 L exemption is used once" in res["note"]
    assert "30% slab incl. 4% cess" in res["note"]


# ── the base Book (AMENDMENTS R4) ──

