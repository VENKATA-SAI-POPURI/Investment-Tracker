"""The app's two reads. /start is everything Home and the other first screens show; /start/more is everything behind
them. The app keeps both on the device, so moving around it never waits for the network, and a save is followed by one
answer rather than a dozen."""
from __future__ import annotations

from flask import Blueprint, g, jsonify

from .. import domain as d
from .analytics_api import settings_view
from .auth_api import members_view
from .family_api import networth_view
from .ledger_api import L, S
from .reports_api import catalog_view
from .smart_api import expected_view

bp = Blueprint("start", __name__)
TXN = ("id", "instrument_id", "date", "type", "quantity", "amount", "amount_fc", "principal", "fees", "notes", "source", "kind",
       "acquired_on", "link", "instrument_name", "asset_class", "currency")
SOLD = ("instrument_id", "name", "buy_date", "sell_date", "qty", "cost", "proceeds", "gain", "term")
YEARS = 4         # tax years Review offers
POINTS = 200      # closes in a holding's line, which is drawn about as many pixels wide


@bp.get("/start")
def start():
    s = S().settings()
    port, _ = S().portfolio(g.scope, s)
    return jsonify({
        "portfolio": {k: v for k, v in port.items() if k != "realized_lots"},
        "overview": S().overview(g.scope, s), "answers": S().answers(g.scope, s), "expected": expected_view(), "net": networth_view(),
        "series": [{k: p.get(k) for k in ("date", "value", "net_invested", "groups")} for p in S().performance(g.scope)["series"]],
        "settings": settings_view(), "members": members_view()["members"]})


@bp.get("/start/more")
def more():
    s = S().settings()
    port, data = S().portfolio(g.scope, s)
    now = S().tax(g.scope, s)
    live = [p for p in port["positions"] if p["id"] > 0 and p["is_open"]]
    return jsonify({
        "txns": [{k: t[k] for k in TXN if t[k] is not None} for t in L().transaction_rows(g.scope)],
        "cash": sorted(data["cash_movements"], key=lambda r: (r["date"], r["id"]), reverse=True),
        "checks": S().checks(g.scope, s), "taxes": {y: year(now if y == now["fy"] else S().tax(g.scope, s, y)) for y in now["years"][:YEARS]},
        "goals": [{"id": x["id"], "allocation": x["allocation"]} for x in S().goals(g.scope, s)],
        "sips": L().sips(g.scope), "reports": catalog_view(),
        "groups": {k: S().group_explain(g.scope, s, k) for k in sorted({p["group"] for p in port["positions"]})},
        "lines": {p["id"]: line(p["id"]) for p in live if p.get("symbol")},
        "sales": {p["id"]: sale(p, s) for p in live if p["asset_class"] in d.TRADABLE and p["has_price"]}})


def year(t: dict) -> dict:
    return {**t, "realized": [{k: r[k] for k in SOLD} for r in t["realized"]]}


def line(iid: int) -> list[float]:
    """A holding's closes since shortly before it was bought, thinned to what a phone can draw; the last is kept."""
    c = [v for _, v in S().instrument_history(g.scope, iid)["points"]]
    step = max(1, -(-len(c) // POINTS))
    return [round(v, 4) for v in c[::-1][::step][::-1]]


def sale(p: dict, settings: dict) -> dict | None:
    """The tax if everything that can be sold were sold today."""
    qty = p["elss"]["unlocked_qty"] if p.get("elss") else p["quantity"]
    try:
        return S().what_if(g.scope, settings, p["id"], qty) if qty and qty > 0 else None
    except ValueError:      # nothing to say for this one, as when its own page asks
        return None
