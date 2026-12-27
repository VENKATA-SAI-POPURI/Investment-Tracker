"""Price alerts: stored daily closes plus the live quote for each holding, and the day / week moves worth a push."""
from __future__ import annotations

import re
import statistics
from datetime import date, timedelta

from . import domain as d
from . import prices as px
from .analytics import signals as sg
from .analytics.signals import MONTH

HISTORY_DAYS = 70          # enough trading days for a 1-month window plus a little slack
DEFAULT_ALERTS = {"enabled": True, "push": True, "day": 5.0, "week": 10.0}


_pct = sg.pct_text


# ── metrics ──

def metrics(closes: list[tuple[str, float]], live: dict | None = None) -> dict | None:
    """Last price and 1-day / 1-week / 1-month change from daily closes, optionally overlaid with a live quote."""
    series = [c for _, c in closes if c]
    if live and live.get("price") and series:
        # The quote is either today's price (a new day, or an update to today's partial candle) or, outside
        # trading hours, just the last close again; only a new trading day adds a point
        last_day = closes[-1][0]
        quote_day = live.get("date")
        if quote_day == last_day or (not quote_day and abs(live["price"] - series[-1]) < 1e-9):
            series[-1] = live["price"]
        elif not quote_day or quote_day > last_day:
            series.append(live["price"])
    if len(series) < 2:
        return None
    last = series[-1]

    def chg(ref):
        return round((last / ref - 1) * 100, 2) if ref else None

    prev = live.get("prev_close") if live and live.get("prev_close") else series[-2]
    rets = [series[i] / series[i - 1] - 1 for i in range(max(1, len(series) - MONTH), len(series)) if series[i - 1]]
    window = series[-(MONTH + 1):]
    win = sg.windows(series)    # w1 and m1 by the one signal model's rule (K16)
    return {"price": round(last, 2), "d1": chg(prev), "w1": win["w1"], "m1": win["m1"],
            "vol": round(statistics.pstdev(rets) * 100, 2) if len(rets) > 5 else None,
            "high_1m": round(max(window), 2), "low_1m": round(min(window), 2),
            "spark": [round(v, 2) for v in series[-(MONTH + 1):]]}


# ── market data for a set of symbols ──

def load_market(ledger, symbols: list[str], live_symbols: list[str] = (), max_age_hours: float = 6) -> dict[str, dict]:
    """{yahoo symbol: metrics}; `live_symbols` also get a fresh quote (holdings and watchlist)."""
    start = date.today() - timedelta(days=HISTORY_DAYS * 7 // 5 + 10)
    wanted = set(symbols) | set(live_symbols)
    # Yahoo quotes REITs / InvITs under NAME-RR.NS but keeps their daily history under NAME.NS
    alias = {sym: re.sub(r"-(RR|IV)\.", ".", sym) for sym in wanted if re.search(r"-(RR|IV)\.", sym)}
    hist = px.ensure_history(ledger.db, sorted(wanted | set(alias.values())), start, max_age_hours=max_age_hours)
    for sym, base in alias.items():
        if len(hist.get(sym) or []) < 10:
            hist[sym] = hist.get(base) or hist.get(sym) or []
        if base not in wanted:
            hist.pop(base, None)
    quotes = px.fetch_quotes(sorted(set(live_symbols))) if live_symbols else {}
    out = {}
    for sym, closes in hist.items():
        m = metrics(closes, quotes.get(sym))
        if m:
            out[sym] = m
    return out


# ── holdings, watchlist and ideas ──

def tracked_holdings(port: dict) -> list[dict]:
    """Indian stocks and ETFs held now, with a Yahoo symbol to price them."""
    return [p for p in port["positions"] if p.get("is_open") and p["asset_class"] in (d.EQUITY, d.COMMODITY)
            and (p.get("market") or "India") == "India" and p.get("symbol") and not px.is_amfi(p["symbol"])]


# ── alerts ──

def holding_alerts(holdings: list[dict], cfg: dict, today: str | None = None) -> list[dict]:
    """Drastic moves on holdings and watchlist targets reached, each keyed so it fires once per day."""
    today = today or date.today().isoformat()
    out = []
    for h in holdings:
        m = h.get("metrics")
        if not m:
            continue
        if m.get("d1") is not None and abs(m["d1"]) >= cfg["day"]:
            up = m["d1"] > 0
            out.append({"key": f"day:{h['symbol']}:{today}", "kind": "move", "symbol": h["symbol"],
                        "severity": "info" if up else "warning",
                        "title": f"{h['name']} {'up' if up else 'down'} {abs(m['d1']):.1f}% today",
                        "body": f"Now ₹{m['price']:,.2f}; {_pct(m['w1'])} this week, {_pct(m['m1'])} this month.",
                        "link": f"/h/{h['id']}"})
        if m.get("w1") is not None and abs(m["w1"]) >= cfg["week"]:
            up = m["w1"] > 0
            week = date.fromisoformat(today).isocalendar()
            out.append({"key": f"week:{h['symbol']}:{week[0]}-{week[1]}", "kind": "move", "symbol": h["symbol"],
                        "severity": "info" if up else "warning",
                        "title": f"{h['name']} {'up' if up else 'down'} {abs(m['w1']):.1f}% this week",
                        "body": f"Now ₹{m['price']:,.2f}; {_pct(m['m1'])} over the month.", "link": f"/h/{h['id']}"})
    return out
