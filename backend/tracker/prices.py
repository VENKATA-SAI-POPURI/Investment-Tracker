"""Market data: Yahoo Finance (stocks, ETFs, MFs, FX, indices) and AMFI via mfapi.in (Indian MF NAVs).

Symbols for AMFI are stored as 'AMFI:<scheme code>'. Daily closes are cached in price_history so
history/benchmark analytics only fetch what is missing.
"""
from __future__ import annotations

import csv
import io
import re
import threading
import time
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction

import requests

from .db import Database

USDINR = "USDINR=X"
BENCHMARKS = {
    "NIFTY50": {"symbol": "^NSEI", "label": "Nifty 50", "currency": "INR"},
    "NIFTY500": {"symbol": "^CRSLDX", "label": "Nifty 500", "currency": "INR"},
    "SP500": {"symbol": "^GSPC", "label": "S&P 500 (in ₹)", "currency": "USD"},
    "GOLD": {"symbol": "GOLDBEES.NS", "label": "Gold (GOLDBEES)", "currency": "INR"},
}

_session = requests.Session()
_session.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) InvestmentTracker/2.0"})
_adapter = requests.adapters.HTTPAdapter(pool_connections=20, pool_maxsize=20)
_session.mount("https://", _adapter)


def _get_json(url: str, timeout: int = 10):
    r = _session.get(url, timeout=timeout)
    r.raise_for_status()
    return r.json()


def is_amfi(symbol: str) -> bool:
    return symbol.upper().startswith("AMFI:")


# ── Latest quotes ──

def _yahoo_quote(symbol: str) -> dict | None:
    j = _get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(symbol)}?interval=1d&range=5d")
    res = (j.get("chart") or {}).get("result") or []
    if not res:
        return None
    meta = res[0].get("meta", {})
    closes = [c for c in ((res[0].get("indicators") or {}).get("quote") or [{}])[0].get("close") or [] if c is not None]
    price = meta.get("regularMarketPrice") or (closes[-1] if closes else None)
    if price is None:
        return None
    prev = closes[-2] if len(closes) >= 2 else meta.get("chartPreviousClose")
    when = meta.get("regularMarketTime")
    day = datetime.fromtimestamp(when + (meta.get("gmtoffset") or 0), tz=timezone.utc).date().isoformat() if when else None
    return {"price": float(price), "prev_close": float(prev) if prev else None, "currency": meta.get("currency"), "date": day}


def _amfi_quote(symbol: str) -> dict | None:
    code = symbol.split(":", 1)[1]
    data = (_get_json(f"https://api.mfapi.in/mf/{code}").get("data") or [])[:2]
    if not data:
        return None
    price = float(data[0]["nav"])
    prev = float(data[1]["nav"]) if len(data) > 1 else None
    return {"price": price, "prev_close": prev, "currency": "INR"}


def fetch_quotes(symbols: list[str], timeout: float = 15) -> dict[str, dict | None]:
    symbols = sorted(set(s for s in symbols if s))
    if not symbols:
        return {}

    def one(sym):
        try:
            return sym, (_amfi_quote(sym) if is_amfi(sym) else _yahoo_quote(sym))
        except Exception as e:  # noqa: BLE001 — a bad symbol must not fail the batch
            print(f"[prices] {sym}: {e}")
            return sym, None

    out: dict[str, dict | None] = {s: None for s in symbols}
    with ThreadPoolExecutor(max_workers=min(len(symbols), 16)) as ex:
        for fut in [ex.submit(one, s) for s in symbols]:
            try:
                sym, q = fut.result(timeout=timeout)
                out[sym] = q
            except Exception:  # noqa: BLE001
                pass
    return out


# ── Daily history (cached) ──

def _yahoo_history(symbol: str, start: date) -> list[tuple[str, float]]:
    p1 = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp())
    p2 = int(time.time()) + 86400
    j = _get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(symbol)}"
                  f"?interval=1d&period1={p1}&period2={p2}", timeout=20)
    res = (j.get("chart") or {}).get("result") or []
    if not res:
        return []
    ts = res[0].get("timestamp") or []
    closes = ((res[0].get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    gmt = (res[0].get("meta") or {}).get("gmtoffset") or 0
    out = {}
    for t, c in zip(ts, closes):
        if c is not None:
            out[datetime.fromtimestamp(t + gmt, tz=timezone.utc).date().isoformat()] = float(c)
    return sorted(out.items())


def _amfi_history(symbol: str, start: date) -> list[tuple[str, float]]:
    code = symbol.split(":", 1)[1]
    data = _get_json(f"https://api.mfapi.in/mf/{code}", timeout=20).get("data") or []
    out = []
    for row in data:
        dd, mm, yy = row["date"].split("-")
        iso = f"{yy}-{mm}-{dd}"
        if iso >= start.isoformat():
            out.append((iso, float(row["nav"])))
    return sorted(out)


# SBI's telegraphic transfer buying rate for the dollar, the one the tax return asks for. SBI publishes only today's
# card; this public archive keeps every card since January 2020.
SBI_USD = "SBI:USDINR"
SBI_CSV = "https://raw.githubusercontent.com/sahilgupta/sbi-fx-ratekeeper/main/csv_files/SBI_REFERENCE_RATES_USD.csv"


def _sbi_history(start: date) -> list[tuple[str, float]]:
    r = _session.get(SBI_CSV, timeout=20)
    r.raise_for_status()
    out: dict[str, float] = {}
    last = None
    for row in csv.DictReader(io.StringIO(r.text)):
        try:
            day, rate = date.fromisoformat(row["DATE"][:10]).isoformat(), float(row["TT BUY"])
        except (KeyError, TypeError, ValueError):
            continue
        if rate <= 0 or (last and abs(rate / last - 1) > 0.05):
            continue        # a card with no rate, or a misread one: the dollar has never moved 5% between two cards
        out[day] = last = rate
    return [(day, rate) for day, rate in sorted(out.items()) if day >= start.isoformat()]


def _fetch_history(symbol: str, start: date) -> list[tuple[str, float]]:
    if symbol == SBI_USD:
        return _sbi_history(start)
    return _amfi_history(symbol, start) if is_amfi(symbol) else _yahoo_history(symbol, start)


# ── Splits, bonuses and dividends ──

EVENTS_AGE_HOURS = 20
MAX_RATIO = 100      # 2:1, 3:2 and 1:10 are splits; 1281:1000 is how a demerger is reported


def _yahoo_events(symbol: str, start: date) -> list[tuple[str, str, float]]:
    """(ex-date, "split" | "dividend", value) since `start`. A split's value is new shares per old one, and a bonus is
    reported as a split. A dividend is per share, in today's shares: it is already divided by every later split."""
    p1 = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp())
    base = re.sub(r"-(RR|IV)\.", ".", symbol)      # REITs keep their history under the plain name
    j = _get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(base)}"
                  f"?interval=1d&period1={p1}&period2={int(time.time()) + 86400}&events=div%2Csplits", timeout=20)
    res = (j.get("chart") or {}).get("result") or []
    if not res:
        return []
    gmt, ev, out = (res[0].get("meta") or {}).get("gmtoffset") or 0, res[0].get("events") or {}, {}

    def day(e: dict) -> str:
        return datetime.fromtimestamp(int(e["date"]) + gmt, tz=timezone.utc).date().isoformat()

    for e in (ev.get("dividends") or {}).values():
        if float(e.get("amount") or 0) > 0:
            out[(day(e), "dividend")] = out.get((day(e), "dividend"), 0.0) + float(e["amount"])
    for e in (ev.get("splits") or {}).values():
        a, b = float(e.get("numerator") or 0), float(e.get("denominator") or 0)
        if a > 0 and b > 0 and a != b:
            r = Fraction(a / b).limit_denominator(MAX_RATIO)
            if r.numerator <= MAX_RATIO and abs(float(r) / (a / b) - 1) < 1e-4:
                out[(day(e), "split")] = float(r)
    return [(dt, kind, v) for (dt, kind), v in sorted(out.items())]


def refresh_events(db: Database, starts: dict[str, date], max_age_hours: float = EVENTS_AGE_HOURS) -> bool:
    """Store the splits and dividends of each symbol since its date, at most once a day each. True if any changed.

    Yahoo restates every past price when a share splits, so a newly seen split also marks that share's stored closes
    to be fetched again in full; until then half of them would be in old shares and half in new ones."""
    starts = {s: v for s, v in starts.items() if s and not is_amfi(s)}
    if not starts:
        return False
    keys = [f"EVENTS:{s}" for s in starts]
    meta = _meta(db, keys)
    now = datetime.now(timezone.utc)
    todo = []
    for s, start in starts.items():
        m = meta.get(f"EVENTS:{s}")
        fresh = m and m["fetched_at"] and (now - datetime.fromisoformat(m["fetched_at"])).total_seconds() < max_age_hours * 3600
        if not fresh or m["first_date"] > start.isoformat():
            todo.append((s, start))

    def one(item):
        try:
            return *item, _yahoo_events(*item)
        except Exception as e:  # noqa: BLE001 — what is stored stays, and the next refresh tries again
            print(f"[events] {item[0]}: {e}")
            return *item, None

    if not todo:
        return False
    with ThreadPoolExecutor(max_workers=min(len(todo), 12)) as ex:
        results = list(ex.map(one, todo))
    before = stored_events(db, [s for s, _ in todo])
    stmts, changed = [], False
    for sym, start, rows in results:
        if rows is None:
            continue
        old = {(e["date"], e["kind"]): e["value"] for e in before.get(sym, []) if e["date"] >= start.isoformat()}
        new = {(dt, kind): v for dt, kind, v in rows}
        if new != old:
            changed = True
            stmts.append(("DELETE FROM price_events WHERE symbol = ? AND date >= ?", (sym, start.isoformat())))
            stmts += [("INSERT INTO price_events (symbol, date, kind, value) VALUES (?,?,?,?)", (sym, dt, kind, v)) for (dt, kind), v in new.items()]
            if {k: v for k, v in new.items() if k[1] == "split"} != {k: v for k, v in old.items() if k[1] == "split"}:
                stmts.append(("UPDATE price_meta SET fetched_at = NULL, first_date = NULL WHERE symbol = ?", (sym,)))
        stmts.append(("INSERT OR REPLACE INTO price_meta (symbol, fetched_at, first_date, last_date) VALUES (?,?,?,?)",
                      (f"EVENTS:{sym}", now.isoformat(timespec="seconds"), start.isoformat(), now.date().isoformat())))
    if stmts:
        db.batch(stmts)
    return changed


def stored_events(db: Database, symbols: list[str]) -> dict[str, list[dict]]:
    symbols = sorted(set(s for s in symbols if s))
    if not symbols:
        return {}
    kept, _ = _kept(db)
    if "events" not in kept:
        every: dict[str, list[dict]] = {}
        for r in db.query("SELECT symbol, date, kind, value FROM price_events ORDER BY date"):
            every.setdefault(r["symbol"], []).append({"date": r["date"], "kind": r["kind"], "value": float(r["value"])})
        kept["events"] = every
    return {s: [dict(e) for e in kept["events"][s]] for s in symbols if s in kept["events"]}


_BG_LOCK = threading.Lock()
_BG_RUNNING: set[str] = set()


def _kept(db: Database) -> tuple[dict, int]:
    """The market data already read from this database, dropped whole when any of it is written. Closes change a few
    times a day but every screen needs years of them, so reading them again after each save was most of the wait."""
    rev, old = db.rev("market"), db.__dict__.get("_market")
    if not old or old[0] != rev:
        old = db.__dict__["_market"] = (rev, {"series": {}})
    return old[1], rev


def _meta(db: Database, symbols: list[str]) -> dict[str, dict]:
    kept, _ = _kept(db)
    if "meta" not in kept:
        kept["meta"] = {m["symbol"]: m for m in db.query("SELECT * FROM price_meta")}
    return {s: kept["meta"][s] for s in symbols if s in kept["meta"]}


def _stored(db: Database, symbols: list[str], start: date) -> dict[str, list[tuple[str, float]]]:
    kept, _ = _kept(db)
    series, frm = kept["series"], start.isoformat()
    ask = [s for s in symbols if s not in series or series[s][0] > frm]
    if ask:
        ph = ",".join("?" * len(ask))
        got: dict[str, list[tuple[str, float]]] = {s: [] for s in ask}
        for r in db.query(f"SELECT symbol, date, close FROM price_history WHERE symbol IN ({ph}) AND date >= ? ORDER BY date", ask + [frm]):
            got[r["symbol"]].append((r["date"], r["close"]))
        series.update({s: (frm, rows) for s, rows in got.items()})
    return {s: series[s][1][bisect_left(series[s][1], (frm,)):] for s in symbols}


def history_fast(db: Database, symbols: list[str], start: date, max_age_hours: float = 12,
                 on_refreshed=None) -> dict[str, list[tuple[str, float]]]:
    """Like ensure_history, but a read never waits on the network for data it already has.

    Symbols with no stored history reaching back to `start` are fetched now (the first time only). Symbols whose
    history is merely older than `max_age_hours` are returned as stored and refreshed in a background thread
    (one per symbol at a time); `on_refreshed()` runs when that thread has stored new closes, so cached results
    can be dropped and the next read sees them."""
    symbols = sorted(set(s for s in symbols if s))
    if not symbols:
        return {}
    meta = _meta(db, symbols)
    now = datetime.now(timezone.utc)
    missing, stale = [], []
    for sym in symbols:
        m = meta.get(sym)
        covers = m and m["first_date"] and m["first_date"] <= (start + timedelta(days=7)).isoformat()
        fresh = m and m["fetched_at"] and (now - datetime.fromisoformat(m["fetched_at"])).total_seconds() < max_age_hours * 3600
        if not covers:
            missing.append(sym)
        elif not fresh:
            stale.append(sym)
    if missing:
        ensure_history(db, missing, start, max_age_hours)
    with _BG_LOCK:
        todo = [s_ for s_ in stale if s_ not in _BG_RUNNING]
        _BG_RUNNING.update(todo)
    if todo:
        def work():
            try:
                ensure_history(db, todo, start, max_age_hours)
                if on_refreshed:
                    on_refreshed()
            except Exception as e:  # noqa: BLE001 — a background refresh must never take the app down
                print(f"[history] background refresh failed: {e!r}")
            finally:
                with _BG_LOCK:
                    _BG_RUNNING.difference_update(todo)
        threading.Thread(target=work, name="history-refresh", daemon=True).start()
    return _stored(db, symbols, start)


def ensure_history(db: Database, symbols: list[str], start: date, max_age_hours: float = 12) -> dict[str, list[tuple[str, float]]]:
    """Return {symbol: [(iso_date, close), ...]} from start, fetching only stale/missing ranges."""
    symbols = sorted(set(s for s in symbols if s))
    if not symbols:
        return {}
    meta = _meta(db, symbols)
    now = datetime.now(timezone.utc)
    to_fetch = []
    for s in symbols:
        m = meta.get(s)
        fresh = m and m["fetched_at"] and (now - datetime.fromisoformat(m["fetched_at"])).total_seconds() < max_age_hours * 3600
        covers = m and m["first_date"] and m["first_date"] <= (start + timedelta(days=7)).isoformat()
        if not (fresh and covers):
            fetch_from = start if not covers else date.fromisoformat(m["last_date"]) - timedelta(days=7)
            to_fetch.append((s, min(fetch_from, start) if not covers else fetch_from))

    def one(item):
        sym, frm = item
        try:
            return sym, frm, _fetch_history(sym, frm)
        except Exception as e:  # noqa: BLE001
            print(f"[history] {sym}: {e}")
            return sym, frm, None

    if to_fetch:
        with ThreadPoolExecutor(max_workers=min(len(to_fetch), 12)) as ex:
            results = list(ex.map(one, to_fetch))
        stmts = []
        stamp = now.strftime("%Y-%m-%dT%H:%M:%S+00:00")
        for sym, frm, rows in results:
            if rows is None:
                continue
            for i in range(0, len(rows), 200):
                part = rows[i:i + 200]
                stmts.append(("INSERT OR REPLACE INTO price_history (symbol, date, close) VALUES "
                              + ",".join(["(?,?,?)"] * len(part)), [v for dt, c in part for v in (sym, dt, c)]))
            old = meta.get(sym) or {}
            first = min([x for x in (old.get("first_date"), rows[0][0] if rows else None, frm.isoformat()) if x])
            last = max([x for x in (old.get("last_date"), rows[-1][0] if rows else None) if x] or [frm.isoformat()])
            stmts.append(("INSERT OR REPLACE INTO price_meta (symbol, fetched_at, first_date, last_date) VALUES (?,?,?,?)",
                          (sym, stamp, first, last)))
        if stmts:
            db.batch(stmts)
    return _stored(db, symbols, start)


# ── Symbol search ──

def market_of(symbol: str | None) -> str | None:
    """Where a Yahoo symbol trades: India (NSE, BSE), the US (no suffix), or None for anywhere else."""
    s = (symbol or "").upper()
    return None if not s else "India" if s.endswith((".NS", ".BO")) else None if "." in s or s.startswith("AMFI:") or "=" in s or s.startswith("^") else "USA"


def search_symbols(query: str, asset_class: str | None = None) -> list[dict]:
    q = query.strip()
    if len(q) < 2:
        return []
    results: list[dict] = []
    if asset_class in (None, "mutual_fund"):
        try:
            for m in _get_json(f"https://api.mfapi.in/mf/search?q={requests.utils.quote(q)}")[:15]:
                results.append({"symbol": f"AMFI:{m['schemeCode']}", "name": m["schemeName"],
                                "exchange": "AMFI", "type": "Mutual fund", "source": "amfi"})
        except Exception as e:  # noqa: BLE001
            print(f"[search] amfi: {e}")
    if asset_class != "mutual_fund" or not results:
        try:
            j = _get_json(f"https://query1.finance.yahoo.com/v1/finance/search?q={requests.utils.quote(q)}"
                          f"&quotesCount=12&newsCount=0")
            for m in j.get("quotes", []):
                if not m.get("symbol"):
                    continue
                if not market_of(m["symbol"]):
                    continue      # an exchange the app has no currency for
                results.append({"symbol": m["symbol"], "market": market_of(m["symbol"]), "name": m.get("longname") or m.get("shortname") or m["symbol"],
                                "exchange": m.get("exchDisp") or m.get("exchange"), "type": m.get("typeDisp"),
                                "source": "yahoo"})
        except Exception as e:  # noqa: BLE001
            print(f"[search] yahoo: {e}")
    return results
