"""Use-cases composed from the ledger, market data and analytics."""
from __future__ import annotations

import json
import math
import threading
from datetime import date, datetime, timezone

from . import domain as d
from . import due
from . import prices as px
from .analytics import assumptions as A
from .analytics import forecast
from .analytics import goals as goals_mod
from .analytics.cushion import cushion_state
from .analytics import answers as answers_mod
from .analytics import buckets as buckets_mod
from .analytics import drift as drift_mod
from .analytics import family as family_mod
from .analytics import health as health_mod
from .analytics import networth as networth_mod
from .analytics import overview as overview_mod
from .analytics import sips as sips_mod
from .analytics import trace as trace_mod
from .analytics import tax as tax_mod
from .analytics import after_tax as after_tax_mod
from .analytics.history import build_history
from .analytics.portfolio import compute_portfolio, to_date
from .analytics.tax import compute_tax, family_tax
from .ledger import Ledger, ValidationError

PRICE_TTL_MIN = 15
DEFAULT_SLAB = 0.30
P2P_DEFAULT_RECOVERY = 0.0                    # % of a defaulted P2P loan counted (setting p2pDefaultRecovery)
NIFTY = px.BENCHMARKS["NIFTY50"]["symbol"]  # ^NSEI
NIFTY_KEY = f"quote:{NIFTY}"                 # system value: {price, prev_close, date}
GLOBAL_OWNER = "__global__"                  # settings owner of an admin or a guest


class Services:
    def __init__(self, ledger: Ledger):
        self.ledger = ledger
        # (snapshot owner, date) pairs whose KPI snapshot this process has already written (E7): a warm /brief
        # makes no database write at all
        self._snap_written: set[tuple[str, str]] = set()
        self._snap_lock = threading.Lock()

    def warm(self) -> None:
        """Read and work out the family's figures as the server starts, so the first person in doesn't wait for it."""
        try:
            s = self.ledger.get_settings("", "admin")
            self.answers(None, s)
            self.performance(None)
        except Exception as e:  # noqa: BLE001 — only a head start; a request works it out itself
            print(f"[warm] skipped: {e!r}")

    # ── market data ──
    def usd_inr(self) -> float | None:
        raw = self.ledger.system_value("fx:USDINR")
        try:
            return float(json.loads(raw)["price"]) if raw else None
        except (ValueError, KeyError, TypeError):
            return None

    def prices_status(self) -> dict:
        raw = self.ledger.system_value("prices:last_refresh")
        return {"last_refresh": raw, "usd_inr": self.usd_inr()}

    def refresh_prices(self, scope: str | None, force: bool = False) -> dict:
        last = self.ledger.system_value("prices:last_refresh")
        if last and not force:
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(last)).total_seconds() / 60
            if age < PRICE_TTL_MIN:
                return {"refreshed": False, "last_refresh": last, "reason": "fresh"}
        data = self.ledger.load(scope)
        symbols = sorted({i["symbol"] for i in data["instruments"] if i.get("symbol") and i["asset_class"] in d.TRADABLE})
        version = self.ledger._version
        # The Nifty 50 quote rides in the same batch; it feeds the Home hero's "Nifty today"
        quotes = px.fetch_quotes(symbols + [px.USDINR, NIFTY])
        fx = quotes.pop(px.USDINR, None)
        nifty = quotes.get(NIFTY) if NIFTY in symbols else quotes.pop(NIFTY, None)
        self.ledger.store_quotes(quotes)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if fx:
            self.ledger.set_system_value("fx:USDINR", json.dumps({"price": fx["price"], "at": stamp}))
        if nifty:  # a failed fetch leaves the previous quote in place
            self.ledger.set_system_value(NIFTY_KEY, json.dumps({"price": nifty["price"], "prev_close": nifty.get("prev_close"),
                                                                "date": nifty.get("date") or date.today().isoformat()}))
        got = [s for s in symbols if quotes.get(s)]
        if got or not symbols:
            # An outage (every holding quote failed) leaves the previous stamp, so the TTL lets the next call retry.
            # The stamp is shared by all owners; the Home Data vital reads each holding's own price_at instead.
            self.ledger.set_system_value("prices:last_refresh", stamp)
        self.refresh_events()
        if self.ledger._version == version:
            # No holding price changed, but the USD rate and the refresh stamp did, and the memoised portfolio
            # carries both: a refresh always invalidates, as it did before the portfolio was memoised
            self.ledger._bump()
        failed = [s for s, q in quotes.items() if not q]
        return {"refreshed": True,
                "last_refresh": stamp if (got or not symbols) else self.ledger.system_value("prices:last_refresh"),
                "updated": len(symbols) - len(failed), "failed": failed, "usd_inr": fx["price"] if fx else None}

    def refresh_events(self) -> None:
        """The splits and dividends of every share ever bought, since its first entry (at most once a day each)."""
        data = self.ledger.load(None)
        symbol = {i["id"]: i["symbol"] for i in data["instruments"] if i.get("symbol") and i["asset_class"] in (d.EQUITY, d.COMMODITY)}
        starts: dict[str, date] = {}
        for t in data["transactions"]:
            sym = symbol.get(t["instrument_id"])
            if sym:
                starts[sym] = min(starts.get(sym, date.max), to_date(t["date"]))
        try:
            if px.refresh_events(self.ledger.db, starts):
                # a new split restates the past closes; read them now, since they also tell whether it is already counted
                split = [s for s, ev in px.stored_events(self.ledger.db, list(starts)).items() if any(e["kind"] == "split" for e in ev)]
                if split:
                    px.ensure_history(self.ledger.db, split, min(starts.values()))
        except Exception as e:  # noqa: BLE001 — prices matter more; the next refresh tries again
            print(f"[events] refresh failed: {e!r}")

    # ── analytics ──
    @staticmethod
    def settings_who() -> tuple[str, str]:
        """Whose settings the request reads (P2.6, §7.4, AMENDMENTS R11): (g.scope, 'user') when an admin or a guest
        has picked a member in the switcher, so the member's own rows apply over `__global__`; otherwise
        (g.email, g.role). An admin who picks themselves reads their own row, not the family plan."""
        from flask import g
        if getattr(g, "role", None) in ("admin", "guest") and getattr(g, "scope", None):
            return g.scope, "user"
        return g.email, g.role

    def settings(self) -> dict:
        """The request's settings (R11): `ledger.get_settings(*settings_who())`, a member's rows over `__global__`."""
        return self.ledger.get_settings(*self.settings_who())

    def owner(self) -> str:
        """The settings owner of the request (E3, R11): the user's email; the member picked in the switcher for an
        admin or a guest viewing one; '__global__' for the family view."""
        return self.ledger.settings_owner(*self.settings_who())

    @staticmethod
    def base_book(settings: dict) -> dict:
        """The base Book every engine reads (AMENDMENTS R4): `assumptions.effective_book(settings)`, which applies
        the saved overrides. Each engine rates it with the holdings itself, so payload hashes equal `book()`'s."""
        return A.effective_book(settings)


    def portfolio(self, scope: str | None, settings: dict) -> tuple[dict, dict]:
        """(port, data), memoised on ('portfolio', scope, targetAllocation, today).
        RETURNED OBJECTS ARE SHARED AND READ-ONLY. Callers build new dicts (GET /portfolio sends a copy)."""
        targets = settings.get("targetAllocation") or {}
        rec = self.p2p_recovery(settings)
        return self._memo("portfolio", scope, targets, rec, date.today(), fn=lambda: self._portfolio(scope, targets, rec))

    @staticmethod
    def p2p_recovery(settings: dict | None) -> float:
        """% of a defaulted P2P loan's principal expected back (setting p2pDefaultRecovery). Default 0: a loan
        the platform marks defaulted counts as nothing until money actually comes back."""
        try:
            v = (settings or {}).get("p2pDefaultRecovery")
            return min(max(float(v), 0.0), 100.0) if v not in (None, "") else P2P_DEFAULT_RECOVERY
        except (TypeError, ValueError):
            return P2P_DEFAULT_RECOVERY

    def _request_recovery(self) -> float:
        try:
            return self.p2p_recovery(self.settings())
        except Exception:  # noqa: BLE001 — outside a request (jobs, tests) the default applies
            return P2P_DEFAULT_RECOVERY

    def _portfolio(self, scope: str | None, targets: dict, rec: float = 0.0) -> tuple[dict, dict]:
        data = self.ledger.load(scope)
        port = compute_portfolio(data["instruments"], data["transactions"], self.usd_inr(), targets, p2p_recovery=rec,
                                 cash=data["cash_movements"])
        port["contributions"] = self._contributions(data["cash_movements"])
        # the P2P wallet's idle cash (money added, less loans funded and withdrawals)
        port["contributions"]["p2p_escrow_balance"] = round(sum(p["value"] for p in port["positions"] if p.get("status") == "wallet"), 2)
        port["prices"] = self.prices_status()
        return port, data

    def context(self, scope: str | None, settings: dict) -> dict:
        """The shared read model: {port, data, fy, tax (current FY at taxSlabRate), goals (each projected with the
        positions), sips, adherence}. Memoised on ('context', scope, settings, today), so insights, pulse,
        notifications, goals and tax build the portfolio once between writes.

        `adherence` is always None here (AMENDMENTS H2): SIP adherence reads the action log (a skipped instalment is
        a dismissed action), and a status POST bumps only actions_rev, which this memo is not keyed on. Use
        `Services.adherence(...)`; /brief hands build_brief a shallow copy {**ctx, 'adherence': ...}.

        RETURNED OBJECTS ARE SHARED AND READ-ONLY. Callers build new dicts; never pop or assign into them."""
        return self._memo("context", scope, settings, date.today(), fn=lambda: self._context(scope, settings))

    def _context(self, scope: str | None, settings: dict) -> dict:
        port, data = self.portfolio(scope, settings)
        fy = d.fy_of(date.today().isoformat())
        tax = self._year_tax(scope, settings, fy)
        sips = self.ledger.sips(scope)
        return {"port": port, "data": data, "fy": fy, "tax": tax,
                "goals": self._project_goals(scope, port, settings, sips, txns=data["transactions"]), "sips": sips, "adherence": None}

    def _year_tax(self, scope: str | None, settings: dict, fy: str) -> dict:
        """One year's tax. The family's is each person's own tax added up: a tax-free limit, a slab and a loss belong to
        one person and never touch another's."""
        port, data = self.portfolio(scope, settings)
        owners = sorted({i["owner"] for i in data["instruments"]})
        if scope is None and len(owners) > 1:
            return family_tax([(o, self._year_tax(o, self.ledger.get_settings(o, "user"), fy)) for o in owners])
        return compute_tax(port, data["transactions"], data["instruments"], fy, self._slab(settings), date.today(),
                           other_income=self._income(settings))

    @staticmethod
    def _income(settings: dict) -> float | None:
        """The owner's yearly income outside this app, for the surcharge; None when not given."""
        try:
            return float(settings.get("annualIncome") or 0) or None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _slab(settings: dict) -> float:
        return float(settings.get("taxSlabRate") or DEFAULT_SLAB * 100) / 100

    @staticmethod
    def _contributions(cash: list[dict]) -> dict:
        from .analytics.portfolio import is_wallet_cash
        cap = [c for c in cash if c["account"] == "capital" or is_wallet_cash(c)]
        dep = sum(float(c["amount"] or 0) for c in cap if c["direction"] == "in")
        wd = sum(float(c["amount"] or 0) for c in cap if c["direction"] == "out" and c.get("kind") != "Profit Withdrawal")
        profit = sum(float(c["amount"] or 0) for c in cap if c.get("kind") == "Profit Withdrawal")
        esc = [c for c in cash if c["account"] == "p2p_escrow"]
        escrow = sum(float(c["amount"] or 0) * (1 if c["direction"] == "in" else -1) for c in esc)
        return {"deposits": round(dep, 2), "withdrawals": round(wd, 2), "profit_withdrawals": round(profit, 2),
                "net": round(dep - wd - profit, 2), "p2p_escrow_balance": round(escrow, 2)}

    @staticmethod
    def _key(*key) -> tuple:
        return ("svc", *[json.dumps(k, sort_keys=True, default=str) for k in key])

    def _memo(self, *key, fn):
        """Heavy analytics, recomputed only after a write or a price refresh (both bump the ledger version)."""
        return self.ledger._cached(self._key(*key), fn)

    def _peek(self, *key):
        """The memo entry for `key` (same arguments as _memo) without building it; None if missing or stale.
        Lets a fast endpoint use an expensive result (e.g. performance) only when it is already warm."""
        return self.ledger._peek(self._key(*key))

    def performance(self, scope: str | None, rng: str = "ALL", segment: str | None = None, every_day: bool = False,
                    benchmark: str | None = None) -> dict:
        """`benchmark` (Phase 4): one of BENCHMARK_KEYS, the series beta, alpha and capture are measured against;
        None keeps the first of the window's benchmarks. The route rejects an unknown key before this is called."""
        rec = self._request_recovery()
        key = ("performance", scope, rng, segment, rec, *(["daily"] if every_day else []), *([benchmark] if benchmark else []))
        return self._memo(*key, fn=lambda: self._performance(scope, rng, segment, rec, every_day, benchmark))

    def peek_performance(self, scope: str | None, rng: str = "ALL") -> dict | None:
        """The whole-portfolio history for `rng` if it is already built (never builds it)."""
        return self._peek("performance", scope, rng, None, self._request_recovery())

    BENCHMARK_KEYS = ("NIFTY50", "NIFTY500", "SP500", "GOLD")

    def _performance(self, scope: str | None, rng: str, segment: str | None, rec: float = P2P_DEFAULT_RECOVERY,
                     every_day: bool = False, benchmark: str | None = None) -> dict:
        data = self.ledger.load(scope)
        insts, txns = data["instruments"], data["transactions"]
        if segment:
            insts = [i for i in insts if d.segment_of(i) == segment]
            ids = {i["id"] for i in insts}
            txns = [t for t in txns if t["instrument_id"] in ids]
        if not txns:
            return {"series": [], "metrics": {}, "benchmarks": [], "rolling": [], "monthly": [], "contributors": []}
        start = min(to_date(t["date"]) for t in txns)
        symbols = {i["symbol"] for i in insts if i.get("symbol") and i["asset_class"] in d.TRADABLE}
        bench_keys = list(self.BENCHMARK_KEYS)
        if segment == d.SEG_EQ_US:
            bench_keys = ["SP500", "NIFTY50"]
        elif segment == d.SEG_COMMODITY:
            bench_keys = ["GOLD", "NIFTY50"]
        if benchmark and benchmark not in bench_keys:
            bench_keys.append(benchmark)
        bench_syms = {px.BENCHMARKS[k]["symbol"] for k in bench_keys}
        # USD/INR is always needed: US holdings and the S&P 500 benchmark are valued in rupees
        hist = px.history_fast(self.ledger.db, sorted(symbols | bench_syms | {px.USDINR}), start,
                               on_refreshed=self.ledger._bump)
        bench_hist = {k: {**px.BENCHMARKS[k], "points": hist.get(px.BENCHMARKS[k]["symbol"], [])} for k in bench_keys}
        result = build_history(insts, txns, {s: hist.get(s, []) for s in symbols}, hist.get(px.USDINR, []), bench_hist,
                               rng=rng, usd_inr=self.usd_inr(), p2p_recovery=rec,
                               cash=data["cash_movements"] if segment in (None, d.SEG_P2P) else None, every_day=every_day,
                               benchmark=benchmark)
        result["segment"] = segment
        return result

    # ── the redesigned app: groups, market comparison, rebalancing, suggestions ──
    BENCH_KEYS = ("NIFTY500", "SP500", "GOLD")

    def bench_history(self, txns: list[dict]) -> tuple[dict, list]:
        """Benchmark closes (Nifty 500, S&P 500, gold) and USD/INR from the first transaction on. A failed fetch
        returns what is stored; comparisons that need a missing series come back empty, never wrong."""
        if not txns:
            return {}, []
        start = min(to_date(t["date"]) for t in txns)
        syms = [px.BENCHMARKS[k]["symbol"] for k in self.BENCH_KEYS] + [px.USDINR]
        try:
            hist = px.history_fast(self.ledger.db, syms, start, on_refreshed=self.ledger._bump)
        except Exception as e:  # noqa: BLE001 — the overview still loads without market comparison
            print(f"[overview] benchmark history unavailable: {e!r}")
            hist = {}
        bench = {k: {**px.BENCHMARKS[k], "points": hist.get(px.BENCHMARKS[k]["symbol"], [])} for k in self.BENCH_KEYS}
        return bench, hist.get(px.USDINR, [])

    def overview(self, scope: str | None, settings: dict) -> dict:
        """Totals, the seven groups (targets, market comparison) and up to five suggestions. Memoised like the
        portfolio. RETURNED OBJECTS ARE SHARED AND READ-ONLY."""
        def build() -> dict:
            ctx = self.context(scope, settings)
            port, data = ctx["port"], ctx["data"]
            bench, fx = self.bench_history(data["transactions"])
            view = overview_mod.group_view(port, data["transactions"], settings, bench, fx)
            view["suggestions"] = overview_mod.suggestions(view, port, ctx["tax"], date.today(), self._slab(settings))
            # Phase 3: the health score rides with the overview (contract D); the funding may fail on odd data, and
            # the overview must still load, so the score then sees None
            try:
                funding = self.funding(scope, settings)
            except Exception as e:  # noqa: BLE001
                print(f"[overview] funding unavailable: {e!r}")
                funding = None
            view["health"] = health_mod.score(port, view, funding, ctx["goals"], date.today())
            return view
        return self._memo("overview", scope, settings, date.today(), fn=build)

    def answers(self, scope: str | None, settings: dict) -> dict:
        """GET /answers: the questions on Home and Analysis, the to-do list and the goals, each answered from the
        overview, goals, tax and checks (`analytics.answers`). Memoised like the overview."""
        def build() -> dict:
            ctx = self.context(scope, settings)
            view = self.overview(scope, settings)
            checks = trace_mod.data_checks(ctx["port"], ctx["data"]["transactions"], ctx["data"]["instruments"],
                                           settings, date.today())
            retirement = None
            rp = settings.get("retirementPlan")
            if isinstance(rp, dict) and rp.get("retire_age") and rp.get("current_age"):
                try:
                    retirement = self.retirement(scope, settings, {}, build_history=False)
                except Exception as e:  # noqa: BLE001 — the goals still show without the retirement row
                    print(f"[answers] retirement unavailable: {e!r}")
            out = answers_mod.build(view, ctx["port"], ctx["tax"], checks, ctx["goals"], retirement, date.today(),
                                    self._slab(settings))
            return {**out, "todo": due.todo(self, scope, settings, ctx["tax"], out["todo"], date.today())}
        return self._memo("answers", scope, settings, date.today(), fn=build)

    def group_explain(self, scope: str | None, settings: dict, key: str) -> dict:
        """How a group's (or, with key 'all', the whole portfolio's) numbers are worked out, plus the data checks
        that touch its holdings (`issues`), so a doubt about a number and its fix sit together."""
        ctx = self.context(scope, settings)
        port, data = ctx["port"], ctx["data"]
        bench, fx = self.bench_history(data["transactions"])
        res = overview_mod.group_explain(port, data["transactions"], key, bench, fx)
        ids = {p["id"] for p in port["positions"] if key == "all" or p["group"] == key}
        issues = []
        for c in trace_mod.data_checks(port, data["transactions"], data["instruments"], settings, date.today()):
            hit = [i for i in c.get("items") or [] if i.get("instrument_id") in ids]
            if hit or (key == "all" and c.get("severity") in ("bad", "warn")):
                issues.append({"id": c["id"], "severity": c["severity"], "title": c["title"], "detail": c.get("detail"),
                               "items": hit[:5], "count": len(hit) or c.get("count"), "fix": c.get("fix"), "link": c.get("link")})
        res["issues"] = issues
        return res

    def group_rebalance(self, scope: str | None, settings: dict, new_money: float, allow_sell: bool,
                        target_set: str = "mine") -> dict:
        view = self.overview(scope, settings)
        t = view["targets"]
        targets = (t["mine"] if target_set == "mine" and t["mine"] else t["suggested"]["mix"])
        ctx = self.context(scope, settings)
        port, data = ctx["port"], ctx["data"]

        def plan(legs):
            return tax_mod.plan_sales(port, data["transactions"], data["instruments"], legs,
                                      slab_rate=self._slab(settings), today=date.today())
        res = overview_mod.rebalance(view["groups"], targets, new_money, allow_sell, plan_sales=plan)
        res["target_set"] = res["targets_source"] = "mine" if targets is t["mine"] else "suggested"
        # Phase 3 (contract D, F): the SIP money by group, how long each gap takes to close, the SIP plan, market
        # shocks and each goal's drift from its glide path
        today = date.today()
        sips = self.ledger.sips(scope)
        inst = {i["id"]: i for i in data["instruments"]}
        monthly = self.monthly_sip_total(sips)
        by_group: dict[str, float] = {}
        for s in sips:
            m = forecast.monthly_sip_total([s], today)
            key = sips_mod._group_of(s, inst.get(s.get("instrument_id"))) if m else None
            if key:
                by_group[key] = round(by_group.get(key, 0.0) + m, 2)
        for r in res["rows"]:
            r["sip_now"] = by_group.get(r["key"], 0.0)
            deficit = res["total"] * r["target_pct"] / 100 - r["current"]
            r["months_to_close"] = math.ceil(deficit / monthly) if deficit > 0.5 and monthly > 0 else None
        res["sip"] = drift_mod.sip_plan(res["rows"], monthly, by_group)
        res["shocks"] = drift_mod.shocks(res["rows"], port.get("positions"))
        res["goals"] = drift_mod.goal_drift(self.goals(scope, settings), port.get("positions"), today)
        return res

    # ── Activity: how an entry flows, data checks, the cash rules ──
    def trace(self, scope: str | None, settings: dict, tid: int) -> dict:
        t = self.ledger.transaction(tid, scope)
        ctx = self.context(scope, settings)
        port, data = ctx["port"], ctx["data"]
        inst = next(i for i in data["instruments"] if i["id"] == t["instrument_id"])
        inst_txns = [x for x in data["transactions"] if x["instrument_id"] == inst["id"]]
        linked = [c for c in data["cash_movements"] if c.get("transaction_id") == tid]
        rule = next((r for r in self.ledger.cash_rules() if r["asset_class"] == inst["asset_class"] and r["type"] == t["type"]), None)
        out = trace_mod.trace_txn(t, inst, inst_txns, port, linked, rule, self.ledger._auto_enabled(inst["owner"]), date.today())
        out["rule"] = rule
        return out

    def checks(self, scope: str | None, settings: dict) -> list[dict]:
        ctx = self.context(scope, settings)
        return trace_mod.data_checks(ctx["port"], ctx["data"]["transactions"], ctx["data"]["instruments"], settings, date.today())

    def tax(self, scope: str | None, settings: dict, fy: str | None = None) -> dict:
        """Tax for `fy` (default: the current FY, which is the context's computation) plus the list of years."""
        ctx = self.context(scope, settings)
        port, data = ctx["port"], ctx["data"]
        fy = fy or ctx["fy"]
        if fy == ctx["fy"]:
            base = ctx["tax"]
        else:
            base = self._memo("tax", scope, settings, fy, date.today(), fn=lambda: self._year_tax(scope, settings, fy))
        years = {d.fy_of(r["sell_date"]) for r in port["realized_lots"]}
        years |= {d.fy_of(str(t["date"])) for t in data["transactions"]
                  if t["type"] in (d.DIVIDEND, d.REPAYMENT, d.INTEREST, d.MATURITY)}
        years.add(ctx["fy"])
        return {**base, "years": sorted(years, reverse=True)}  # a new dict: the memoised tax stays untouched

    def goals(self, scope: str | None, settings: dict, port: dict | None = None) -> list[dict]:
        """Goals with their projections (GoalRow[]: the goal row with "holdings" and "projection"); read from the
        context unless a specific portfolio is passed."""
        if port is not None:
            return self._project_goals(scope, port, settings, txns=self.ledger.load(scope)["transactions"])
        return self.context(scope, settings)["goals"]

    def _project_goals(self, scope: str | None, port: dict, settings: dict | None = None,
                       sips: list[dict] | None = None, txns: list[dict] | None = None) -> list[dict]:
        """Each goal projected (K15, R3, R4): with the positions (G2/H14: a debt fund inside a goal's Mutual Funds
        share counts at MF_DEBT), the SIP plans linked to it (`goal_id`), the base Book and, for a goal mapped to
        holdings (Phase 3), the portfolio's transactions so its XIRR can pool their flows."""
        sips = self.ledger.sips(scope) if sips is None else sips
        book = self.base_book(settings or {})
        out = []
        for g in self.ledger.goals(scope):
            g = dict(g)
            g["allocation"] = goals_mod.parse_allocation(g.get("allocation"))
            linked = [s for s in sips if s.get("goal_id") is not None and s.get("goal_id") == g.get("id")]
            g["projection"] = goals_mod.project_goal(g, port["segments"], positions=port.get("positions"),
                                                     linked_sips=linked, book=book, txns=txns)
            out.append(g)
        return out

    GOAL_OVERRIDES = ("sip", "step_up_pct", "return_pct", "vol_pct")

    def goal_project(self, scope: str | None, settings: dict, gid: int, overrides: dict | None = None) -> dict:
        """GET /goals/<id>/project (Phase 3, contract D): one goal's Projection with the what-if `overrides`
        {sip, step_up_pct, return_pct, vol_pct} (floats or None; absent = the goal's own). Never memoised.
        ValidationError when the goal is not one of the scope's goals."""
        g = next((x for x in self.ledger.goals(scope) if x["id"] == gid), None)
        if not g:
            raise ValidationError("That goal isn't one of this portfolio's goals")
        ctx = self.context(scope, settings)
        port, data = ctx["port"], ctx["data"]
        g = dict(g)
        g["allocation"] = goals_mod.parse_allocation(g.get("allocation"))
        linked = [s for s in ctx["sips"] if s.get("goal_id") is not None and s.get("goal_id") == gid]
        ov = {k: (overrides or {}).get(k) for k in self.GOAL_OVERRIDES}
        return goals_mod.project_goal(g, port["segments"], positions=port.get("positions"), linked_sips=linked,
                                      book=self.base_book(settings), txns=data["transactions"], overrides=ov)

    def buckets_view(self, scope: str | None, settings: dict) -> dict:
        """GET /buckets and /start/more.buckets (Phase 3, contract D): `analytics.buckets.view` over the memoised
        portfolio, its transactions and the ledger's bucket rows. Memoised on ('buckets', scope, settings, today).
        RETURNED OBJECTS ARE SHARED AND READ-ONLY."""
        today = date.today()

        def build() -> dict:
            ctx = self.context(scope, settings)
            return buckets_mod.view(ctx["port"], ctx["data"]["transactions"], self.ledger.buckets(scope), today)
        return self._memo("buckets", scope, settings, today, fn=build)

    def family(self, scope: str | None, settings: dict, members: list[dict]) -> dict:
        """GET /family and /start/more.family (Phase 5, contract C): `analytics.family.view` over the memoised
        portfolio and its data for the people in `members` (members_view()['members'], passed in by the route so this
        stays flask-free). Memoised on ('family', scope, settings, today). RETURNED OBJECTS ARE SHARED AND READ-ONLY."""
        today = date.today()

        def build() -> dict:
            port, data = self.portfolio(scope, settings)
            return family_mod.view(members, data, port, port.get("usd_inr"), self.p2p_recovery(settings), today)
        return self._memo("family", scope, settings, [m.get("email") for m in members], today, fn=build)

    def networth_history(self, scope: str | None, settings: dict) -> dict:
        """GET /networth/history and /start.net.history (Phase 3, contract D): `analytics.networth.history` over the
        ALL-range performance series, the scope's asset rows and every figure ever saved for them. Memoised on
        ('networth', scope, settings, today). RETURNED OBJECTS ARE SHARED AND READ-ONLY."""
        today = date.today()

        def build() -> dict:
            series = self.performance(scope)["series"]
            return networth_mod.history(series, self.ledger._mine("assets", scope), self.ledger.asset_values(scope), today)
        return self._memo("networth", scope, settings, today, fn=build)

    def book(self, scope: str | None, settings: dict) -> dict:
        """The Assumption Book these numbers come from (AMENDMENTS H5): {book: rated_book(positions,
        effective_book(settings)), hash: book_hash(book)}. Memoised on ('book', scope, settings.assumptions, today).
        The hash goes into the forecast, retirement, stress, cash-flow, brief, plan and assumptions memo keys, and
        equals every forward payload's `assumptions.hash`. RETURNED OBJECTS ARE SHARED AND READ-ONLY."""
        def build() -> dict:
            port, _ = self.portfolio(scope, settings)
            b = A.rated_book(port.get("positions") or [], A.effective_book(settings))
            return {"book": b, "hash": A.book_hash(b)}
        return self._memo("book", scope, settings.get("assumptions"), date.today(), fn=build)

    def _hash(self, scope: str | None, settings: dict) -> str:
        return self.book(scope, settings)["hash"]


    # ── forecasting, risk and planning ──
    @staticmethod
    def monthly_sip_total(sips: list[dict]) -> float:
        """Monthly equivalent of the plans running today (SPEC §6.6 rule 8: a plan that starts later is left out).
        One definition for /sips, the forecast, stress, retirement and the cash-flow payload."""
        return forecast.monthly_sip_total(sips)

    def _perf_metrics(self, scope: str | None) -> dict | None:
        try:
            return self.performance(scope, "ALL").get("metrics")
        except Exception as e:  # noqa: BLE001 — market data outage must not block a projection
            print(f"[forecast] performance unavailable: {e}")
            return None


    def funding(self, scope: str | None, settings: dict) -> dict | None:
        """GET /goals/funding: `goals.funding_summary(goals, segments, positions, emergencyFund)`, the funding /plan
        shows (K21), so the Plan funding stack and the retirement corpus agree. Memoised on ('funding', scope,
        settings, today), so /plan and the retirement it shows compute it once. Raises what funding_summary raises.
        RETURNED OBJECTS ARE SHARED AND READ-ONLY."""
        def build() -> dict:
            ctx = self.context(scope, settings)
            ef = settings.get("emergencyFund") if isinstance(settings.get("emergencyFund"), dict) else None
            return goals_mod.funding_summary(ctx["goals"], ctx["port"]["segments"], ctx["port"].get("positions"), ef)
        return self._memo("funding", scope, settings, date.today(), fn=build)

    _funding = funding      # the name the retirement path used before Phase 3

    def retirement(self, scope: str | None, settings: dict, params: dict, *, build_history: bool = True) -> dict:
        """The retirement plan (K10, L5, R3): the saved retirementPlan overlaid with the planner's `params`.

        `monthly_sip` is never filled in here: with none named, the plans (`sips`) run on their own dates and classes;
        a typed SIP wins over them (L5). The money used is EPF + NPS + the goal-free share of the rest, from the same
        `funding_summary` /plan shows. With no inflation named, the base Book's applies (R4). One path serves
        /brief, /actions, /plan and GET /forecast/retirement, so they show one probability.

        With build_history=False (the /actions and /brief path, which never build history) the record-blended
        assumptions use the ALL-range performance only when it is already warm; whether it was is part of the
        memo key, so the two paths never serve each other a result computed on different inputs. The key also holds
        the emergencyFund (the funding) and the plans' monthly total."""
        saved = dict(settings.get("retirementPlan") or {})
        merged = {**saved, **{k: v for k, v in params.items() if v not in (None, "")}}
        if build_history:
            metrics = self._perf_metrics(scope)
        else:
            metrics = (self.peek_performance(scope) or {}).get("metrics")
        sips = self.ledger.sips(scope)
        ef = settings.get("emergencyFund") if isinstance(settings.get("emergencyFund"), dict) else None

        def build() -> dict:
            port, data = self.portfolio(scope, settings)
            try:
                funding = self._funding(scope, settings)
            except Exception as e:  # noqa: BLE001 — the whole portfolio is used, as before K10
                print(f"[retirement] funding unavailable: {e!r}")
                funding = None
            return forecast.retirement_plan(port, metrics, merged, funding=funding, txns=data["transactions"],
                                            instruments=data["instruments"], sips=sips,
                                            book=self.base_book(settings))
        return self._memo("retirement", scope, merged, date.today(), metrics is not None, self._hash(scope, settings),
                          ef, self.monthly_sip_total(sips), fn=build)


    # ── actions and the Home brief (SPEC §7.2–§7.4, AMENDMENTS E3–E11) ──


    # ── P1 sources that read the action log or the stored closes (AMENDMENTS H2–H4) ──


    # ── P1 read models: /plan, /assumptions, /tax/what-if, /sips, the cushion suggestion (AMENDMENTS H6–H10) ──


    # ── scenarios: compare and sensitivities (§6.10, AMENDMENTS R5–R7) ──


    def what_if(self, scope: str | None, settings: dict, iid: int, qty: float, price: float | None = None,
                sell_date: str | None = None) -> dict:
        """GET /tax/what-if (§6.9, AMENDMENTS H8): tax.what_if_sale unchanged. Raises tax.WhatIfError (a
        ValueError), which the route turns into a 400. Memoised on ('whatif', scope, slab, iid, qty, price, date,
        today); an error is never memoised."""
        today = date.today()
        if scope is None:      # the sale is taxed with its owner's other gains, not the family's
            owner = next((i["owner"] for i in self.ledger.load(None)["instruments"] if i["id"] == iid), None)
            if owner:
                scope, settings = owner, self.ledger.get_settings(owner, "user")
        slab = self._slab(settings)

        def build() -> dict:
            ctx = self.context(scope, settings)
            data = ctx["data"]
            return tax_mod.what_if_sale(ctx["port"], data["transactions"], data["instruments"], iid, qty, price,
                                        sell_date, slab, today=today,
                                        shared=self._memo("whatif-base", scope, settings, slab, today, fn=dict))
        return self._memo("whatif", scope, slab, iid, qty, price, sell_date, today, fn=build)

    def sale(self, scope: str | None, settings: dict, p: dict) -> dict | None:
        """The tax if everything of holding `p` (a portfolio position) that can be sold were sold today: an ELSS sells
        only its unlocked units. None when nothing can be sold or what_if has nothing to say (a WhatIfError)."""
        qty = p["elss"]["unlocked_qty"] if p.get("elss") else p["quantity"]
        try:
            return self.what_if(scope, settings, p["id"], qty) if qty and qty > 0 else None
        except ValueError:      # nothing to say for this one, as when its own page asks
            return None

    def sales_by_id(self, scope: str | None, settings: dict, port: dict) -> dict[int, dict | None]:
        """/start/more's `sales` and after_tax's `sales_by_id`: {instrument_id: Sale | None} over every open tradable
        holding with a price (the same rows start_api.more lists)."""
        return {p["id"]: self.sale(scope, settings, p) for p in port["positions"]
                if p["id"] > 0 and p["is_open"] and p["asset_class"] in d.TRADABLE and p["has_price"]}

    def after_tax(self, scope: str | None, settings: dict) -> dict:
        """GET /tax/after-tax (Phase 4, contract C): after_tax.view over the context's portfolio, with each open
        holding's tax if sold today from what_if. Memoised on ('after_tax', scope, settings, today)."""
        today = date.today()

        def build() -> dict:
            ctx = self.context(scope, settings)
            port, data = ctx["port"], ctx["data"]
            surcharge = float(ctx["tax"]["estimate"].get("surcharge_rate") or 0.0) / 100
            return after_tax_mod.view(port, data["transactions"], data["instruments"], self._slab(settings), surcharge,
                                      today, self.sales_by_id(scope, settings, port))
        return self._memo("after_tax", scope, settings, today, fn=build)

    def sips_view(self, scope: str | None) -> dict:
        """GET /sips: every plan with its monthly cost, instalments paid, next due date and goal; the funds bought
        every month without a plan; the lump sums of the last three months; totals by goal and by category
        (analytics.sips.view). Memoised on ('sips', scope, today); /start/more carries the same plan rows."""
        today = date.today()

        def build() -> dict:
            data = self.ledger.load(scope)
            return sips_mod.view(self.ledger.sips(scope), data["instruments"], data["transactions"],
                                 self.ledger.goals(scope), today)
        return self._memo("sips", scope, today, fn=build)


    def emergency_suggest(self, scope: str | None, settings: dict) -> dict:
        """GET /settings `emergencyFundSuggest` (§7.7, AMENDMENTS H10), read-only and for the request's scope:
        the cushion candidates (wallet, liquid then other debt funds, FDs within a year) and a monthly-expenses hint
        from the saved retirement plan."""
        port, _ = self.portfolio(scope, settings)
        c = cushion_state(port, settings, date.today())
        rp = settings.get("retirementPlan") if isinstance(settings.get("retirementPlan"), dict) else {}
        hint = rp.get("monthly_expenses")
        try:
            hint = float(hint) if hint not in (None, "") else None
        except (TypeError, ValueError):
            hint = None
        return {"candidates": c["candidates"], "candidates_amount": c["candidates_amount"],
                "monthly_expenses_hint": hint}

    # ── action status (E10, E11) ──


    def instrument_history(self, scope: str | None, iid: int) -> dict:
        from datetime import timedelta
        inst = self.ledger.instrument(iid, scope)
        txns = [t for t in self.ledger.load(scope)["transactions"] if t["instrument_id"] == iid]
        if not inst.get("symbol") or not txns:
            return {"symbol": inst.get("symbol"), "currency": inst.get("currency"), "points": [], "trades": []}
        start = min(to_date(t["date"]) for t in txns) - timedelta(days=30)
        pts = px.history_fast(self.ledger.db, [inst["symbol"]], start, on_refreshed=self.ledger._bump).get(inst["symbol"], [])
        trades = [{"date": t["date"], "type": t["type"], "quantity": t["quantity"], "amount": t["amount"],
                   "price": (float(t["amount_fc"] or t["amount"]) / float(t["quantity"])) if t["quantity"] else None}
                  for t in txns if t["type"] in (d.BUY, d.SELL)]
        return {"symbol": inst["symbol"], "currency": inst.get("currency"), "points": pts, "trades": trades}
