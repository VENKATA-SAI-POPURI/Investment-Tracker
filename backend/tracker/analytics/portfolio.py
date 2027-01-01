"""Portfolio engine: FIFO lots, positions, valuation, returns and allocation.

Pure functions over instrument + transaction rows so they are easy to test and reuse
(dashboard, tax, insights, AI context and history all start from `compute_portfolio`).
"""
from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass, asdict
from datetime import date, timedelta

from .. import domain as d, rates
from .xirr import xirr

EPS = 1e-9
ELSS_LOCK_YEARS = 3


def to_date(s: str) -> date:
    return date.fromisoformat(str(s)[:10])


def elss_unlock(buy_date) -> date:
    """ELSS units unlock three years after purchase; a 29 February purchase unlocks on 1 March."""
    b = to_date(buy_date)
    try:
        return b.replace(year=b.year + ELSS_LOCK_YEARS)
    except ValueError:
        return date(b.year + ELSS_LOCK_YEARS, 3, 1)


def _f(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def r2(v: float | None) -> float | None:
    return None if v is None else round(v + 0.0, 2)


@dataclass
class Lot:
    date: str
    qty: float
    cost: float
    cost_fc: float
    txn_id: int
    entered: str = ""    # when the units arrived here; differs from `date` for units moved in with their history


@dataclass
class RealizedLot:
    instrument_id: int
    buy_date: str
    sell_date: str
    qty: float
    cost: float
    proceeds: float
    cost_fc: float
    proceeds_fc: float
    intraday: bool
    sell_txn_id: int = 0
    kind: str = ""

    @property
    def gain(self) -> float:
        return self.proceeds - self.cost

    @property
    def holding_days(self) -> int:
        return (to_date(self.sell_date) - to_date(self.buy_date)).days


_ORDER = {d.SPLIT: -1, d.BUY: 0, d.BONUS: 0, d.SELL: 1}
EPF_DEFAULT_RATE = rates.EPF[max(rates.EPF)]  # % a year, the latest declared


def run_fifo(instrument_id: int, txns: list[dict]) -> tuple[list[Lot], list[RealizedLot], float]:
    """FIFO matching. Same-day sells are matched against same-day buys first (intraday),
    then against the oldest open lots. Returns (open lots, realized lots, unmatched sell qty)."""
    lots: list[Lot] = []
    realized: list[RealizedLot] = []
    unmatched = 0.0
    for t in sorted(txns, key=lambda x: (str(x["date"])[:10], _ORDER.get(x["type"], 2), x.get("id") or 0)):
        if t["type"] == d.BUY:
            q = _f(t["quantity"])
            if q > EPS:
                day = str(t["date"])[:10]
                lots.append(Lot(str(t.get("acquired_on") or day)[:10], q, _f(t["amount"]), _f(t["amount_fc"]), t.get("id") or 0, day))
        elif t["type"] == d.BONUS:
            # Bonus shares: a new lot at zero cost, held from the allotment date (Indian tax treatment)
            q = _f(t["quantity"])
            if q > EPS:
                lots.append(Lot(str(t["date"])[:10], q, 0.0, 0.0, t.get("id") or 0))
        elif t["type"] == d.SPLIT:
            # Split: every open lot keeps its cost and date; only the unit count changes
            ratio = _f(t["quantity"])
            if ratio > EPS:
                for lot in lots:
                    lot.qty *= ratio
        elif t["type"] == d.SELL:
            sell_qty = _f(t["quantity"])
            if t.get("kind") == d.KIND_DEMERGER:
                # part of every lot's cost moves to the new company's shares; units and dates stay
                held = sum(l.cost for l in lots)
                keep = max(1 - _f(t["amount"]) / held, 0.0) if held > EPS else 1.0
                for lot in lots:
                    lot.cost *= keep
                    lot.cost_fc *= keep
                continue
            if sell_qty <= EPS:
                continue
            sdate = str(t["date"])[:10]
            proceeds, proceeds_fc = _f(t["amount"]), _f(t["amount_fc"])
            remaining = sell_qty
            same_day = [l for l in lots if (l.entered or l.date) == sdate and l.date == sdate]
            older = [l for l in lots if l not in same_day]
            for lot in same_day + older:
                if remaining <= EPS:
                    break
                take = min(lot.qty, remaining)
                frac_lot = take / lot.qty
                frac_sell = take / sell_qty
                realized.append(RealizedLot(instrument_id, lot.date, sdate, take, lot.cost * frac_lot,
                                            proceeds * frac_sell, lot.cost_fc * frac_lot, proceeds_fc * frac_sell,
                                            intraday=lot.date == sdate, sell_txn_id=t.get("id") or 0,
                                            kind=t.get("kind") or ""))
                lot.cost -= lot.cost * frac_lot
                lot.cost_fc -= lot.cost_fc * frac_lot
                lot.qty -= take
                remaining -= take
            lots = [l for l in lots if l.qty > EPS]
            if remaining > 1e-6:
                unmatched += remaining
                frac = remaining / sell_qty
                realized.append(RealizedLot(instrument_id, sdate, sdate, remaining, 0.0, proceeds * frac, 0.0,
                                            proceeds_fc * frac, intraday=False, sell_txn_id=t.get("id") or 0, kind=t.get("kind") or ""))
    return lots, realized, unmatched


def usd_of(t: dict, rate: float | None) -> float:
    """A US transaction's dollars: its own USD amount, else its rupee amount at `rate`, the owner's weighted-average
    deposit rate (`deposit_rates`). Both engines use this, so the wallet balance agrees everywhere."""
    return _f(t.get("amount_fc")) or (_f(t["amount"]) / rate if rate else 0.0)


def deposit_rates(instruments: list[dict], txns: list[dict], fallback: float | None) -> dict[str, float | None]:
    """Each owner's weighted-average USD/INR over the rupees sent to the USD wallet (Σ ₹ ÷ Σ $ of FX_IN), the rate
    the wallet shows as "bought at". Rupee amounts on US entries were paid from those dollars, so this is the
    rate that turns them back into dollars. Owners with no deposits fall back to `fallback` (today's rate)."""
    wallet_owner = {i["id"]: i["owner"] for i in instruments if i["asset_class"] == d.CASH}
    inr: dict[str, float] = defaultdict(float)
    usd: dict[str, float] = defaultdict(float)
    for t in txns:
        owner = wallet_owner.get(t["instrument_id"])
        if owner and t["type"] == d.FX_IN and _f(t.get("amount_fc")) > 0:
            inr[owner] += _f(t["amount"])
            usd[owner] += _f(t["amount_fc"])
    owners = {i["owner"] for i in instruments}
    return {o: (inr[o] / usd[o] if usd.get(o) else fallback) for o in owners}


def latest_fx_from_txns(txns: list[dict]) -> float | None:
    fx = [t for t in txns if t["type"] in (d.FX_IN, d.FX_OUT) and _f(t["amount_fc"]) > 0]
    if not fx:
        return None
    t = max(fx, key=lambda x: (str(x["date"])[:10], x.get("id") or 0))
    return _f(t["amount"]) / _f(t["amount_fc"])


def compute_portfolio(instruments: list[dict], txns: list[dict], usd_inr: float | None,
                      targets: dict | None = None, today: date | None = None, p2p_recovery: float | None = None,
                      cash: list[dict] | None = None) -> dict:
    today = today or date.today()
    today_s = today.isoformat()
    by_inst: dict[int, list[dict]] = defaultdict(list)
    for t in txns:
        by_inst[t["instrument_id"]].append(t)
    fx = usd_inr or latest_fx_from_txns(txns) or 0.0

    positions: list[dict] = []
    realized_all: list[RealizedLot] = []
    us_fc_by_owner: dict[str, float] = defaultdict(float)  # net USD moved from wallet into US stocks
    us_inr_by_owner: dict[str, float] = defaultdict(float)  # the same moves in the rupees recorded on the entries
    wallets: list[tuple[dict, list[dict]]] = []
    has_wallet = {i["owner"] for i in instruments if i["asset_class"] == d.CASH}
    dep_rate = deposit_rates(instruments, txns, fx or None)

    for inst in instruments:
        ts = sorted(by_inst.get(inst["id"], []), key=lambda x: (str(x["date"])[:10], x.get("id") or 0))
        ac = inst["asset_class"]
        if ac in d.UNITISED:
            pos, realized = _tradable_position(inst, ts, fx, today)
            if ac in d.TRADABLE:  # NPS withdrawals are not capital gains
                realized_all += realized
            if inst.get("currency") == "USD":
                for t in ts:
                    if t["type"] in (d.BUY, d.SELL):
                        rate = dep_rate.get(inst["owner"])
                        us_fc_by_owner[inst["owner"]] += usd_of(t, rate) if t["type"] == d.BUY else -usd_of(t, rate)
                        us_inr_by_owner[inst["owner"]] += _f(t["amount"]) if t["type"] == d.BUY else -_f(t["amount"])
                    elif t["type"] in (d.DIVIDEND, d.INTEREST) and inst["owner"] in has_wallet:
                        # US dividends are paid into the USD wallet and stay in the US account
                        us_fc_by_owner[inst["owner"]] -= usd_of(t, dep_rate.get(inst["owner"]))
                        us_inr_by_owner[inst["owner"]] -= _f(t["amount"])
        elif ac == d.P2P:
            pos = _p2p_position(inst, ts, today, p2p_recovery)
        elif ac == d.FIXED_DEPOSIT:
            pos = _fd_position(inst, ts, today)
        elif ac == d.EPF:
            pos = _epf_position(inst, ts, today)
        elif ac == d.CASH:
            wallets.append((inst, ts))
            continue
        else:
            continue
        positions.append(pos)

    for inst, ts in wallets:
        positions.append(_wallet_position(inst, ts, us_fc_by_owner.get(inst["owner"], 0.0), fx, us_inr_by_owner.get(inst["owner"], 0.0)))

    _p2p_schedules(positions, today)
    positions += _wallet_positions(p2p_wallets(instruments, txns, cash, today))

    total_value = sum(p["value"] for p in positions)
    for p in positions:
        p["weight"] = round(p["value"] / total_value * 100, 2) if total_value > 0 else 0.0

    segments = _segments(positions, by_inst, instruments, today, targets or {})
    totals = _totals(positions, segments, today)
    return {
        "as_of": today_s,
        "usd_inr": round(fx, 4) if fx else None,
        "p2p_recovery": p2p_recovery,
        "totals": totals,
        "segments": segments,
        "positions": positions,
        "realized_lots": [dict(asdict(r), gain=r.gain, holding_days=r.holding_days) for r in realized_all
                          if r.kind not in d.MOVES],   # a move is neither a sale nor a gain
    }


def _base(inst: dict) -> dict:
    return {
        "id": inst["id"], "owner": inst["owner"], "name": inst["name"], "asset_class": inst["asset_class"],
        "segment": d.segment_of(inst), "group": d.group_of(inst), "market": inst.get("market"), "currency": inst.get("currency") or "INR",
        "sector": inst.get("sector"), "market_cap": inst.get("market_cap"), "category": inst.get("category"),
        "sub_category": inst.get("sub_category"), "tax_class": inst.get("tax_class"), "symbol": inst.get("symbol"),
        "price_source": inst.get("price_source"), "platform": inst.get("platform"), "status": inst.get("status"),
        "ref": inst.get("ref"), "ref2": inst.get("ref2"), "rate": inst.get("rate"),
        "tenure_months": inst.get("tenure_months"), "maturity_date": inst.get("maturity_date"),
        "notes": inst.get("notes"), "fmv_2018": inst.get("fmv_2018"), "equity_pct": inst.get("equity_pct"),
    }


def _tradable_position(inst: dict, ts: list[dict], fx: float, today: date) -> tuple[dict, list[RealizedLot]]:
    lots, realized, unmatched = run_fifo(inst["id"], ts)
    qty = sum(l.qty for l in lots)
    cost = sum(l.cost for l in lots)
    cost_fc = sum(l.cost_fc for l in lots)
    usd = inst.get("currency") == "USD"
    mult = fx if usd else 1.0
    price = inst.get("last_price")
    has_price = bool(price) and (not usd or fx > 0) and qty > EPS
    value = qty * price * mult if has_price else cost
    prev = inst.get("prev_close")
    day_change = qty * (price - prev) * mult if has_price and prev else 0.0

    invested = sum(_f(t["amount"]) for t in ts if t["type"] == d.BUY)
    proceeds = sum(_f(t["amount"]) for t in ts if t["type"] == d.SELL)
    income = sum(_f(t["amount"]) for t in ts if t["type"] in (d.DIVIDEND, d.INTEREST))
    realized_gain = sum(r.gain for r in realized)
    unrealized = value - cost if has_price else 0.0

    flows = [(to_date(t["date"]), -_f(t["amount"]) if t["type"] == d.BUY else _f(t["amount"]))
             for t in ts if t["type"] in (d.BUY, d.SELL, d.DIVIDEND, d.INTEREST)]
    if value > EPS:
        flows.append((today, value))
    first = ts[0]["date"] if ts else None

    pos = _base(inst)
    pos.update({
        "quantity": round(qty, 6), "avg_cost": r2(cost / qty) if qty > EPS else None,
        "avg_cost_fc": round(cost_fc / qty, 4) if usd and qty > EPS and cost_fc else None,
        "cost": r2(cost), "cost_fc": r2(cost_fc) if usd else None,
        "price": price, "prev_close": prev, "price_at": inst.get("last_price_at"), "has_price": has_price,
        "value": r2(value), "day_change": r2(day_change),
        "unrealized": r2(unrealized), "unrealized_pct": r2(unrealized / cost * 100) if cost > EPS and has_price else None,
        "invested": r2(invested), "proceeds": r2(proceeds), "income": r2(income), "realized": r2(realized_gain),
        "total_return": r2(realized_gain + income + unrealized),
        "xirr": _pct(xirr(flows)), "first_date": first, "last_date": ts[-1]["date"] if ts else None,
        "is_open": qty > EPS, "unmatched_sell_qty": round(unmatched, 6) or None,
        "open_lots": [{"date": l.date, "qty": round(l.qty, 6), "cost": r2(l.cost),
                       "age_days": (today - to_date(l.date)).days} for l in lots],
        "txn_count": len(ts),
    })
    if usd and has_price and cost_fc:
        # Split unrealized P&L into the stock move (in USD) and the rupee move on the cost basis
        pos["fx_gain"] = r2(cost_fc * fx - cost)
        pos["stock_gain"] = r2((qty * price - cost_fc) * fx)
    if (inst.get("category") or "").upper() == "ELSS" and lots:
        unlock = lambda l: elss_unlock(l.date)
        free = [l for l in lots if unlock(l) <= today]
        locked = [l for l in lots if unlock(l) > today]
        pos["elss"] = {
            "unlocked_qty": round(sum(l.qty for l in free), 6),
            "locked_qty": round(sum(l.qty for l in locked), 6),
            "unlocked_value": r2(sum(l.qty for l in free) * price * mult) if has_price else None,
            "next_unlock": min(unlock(l) for l in locked).isoformat() if locked else None,
        }
    return pos, realized


def p2p_repaid(inst: dict, ts: list[dict], until: str | None = None) -> dict:
    """Lent, principal back, interest and fees of one P2P loan up to `until` (ISO date, inclusive). A repayment
    saved without a principal split is taken as an equal-instalment share of the loan. The portfolio and the
    value history both use this, so they agree."""
    lent = sum(_f(t["amount"]) for t in ts if t["type"] == d.BUY and (until is None or str(t["date"])[:10] <= until))
    tenure = _f(inst.get("tenure_months"))
    principal_back = interest = fees = 0.0
    last_repayment = None
    for t in ts:
        if t["type"] != d.REPAYMENT or (until is not None and str(t["date"])[:10] > until):
            continue
        amt = _f(t["amount"])
        if t.get("principal") is not None:
            p = _f(t["principal"])
        else:  # legacy rows without a split: assume an equal-instalment principal share
            per = lent / tenure if tenure else amt
            p = min(amt, per, max(lent - principal_back, 0))
        principal_back += p
        interest += amt - p
        fees += _f(t.get("fees"))
        last_repayment = t["date"]
    principal_back = min(principal_back, lent)
    return {"lent": lent, "principal_back": principal_back, "outstanding": max(lent - principal_back, 0.0),
            "interest": interest, "fees": fees, "last_repayment": last_repayment}


def with_principal(instruments: list[dict], txns: list[dict]) -> list[dict]:
    """The transactions with every P2P repayment and FD maturity carrying the principal in it, so interest
    (amount − principal) is the same figure in tax, reports and income as on the holding. A repayment saved
    without a split gets the same equal-instalment share `p2p_repaid` uses; a maturity gets the deposit."""
    inst = {i["id"]: i for i in instruments}
    missing = {t["instrument_id"] for t in txns if t["type"] in (d.REPAYMENT, d.MATURITY) and t.get("principal") is None}
    if not missing:
        return txns
    filled: dict[int, float] = {}
    for iid in missing:
        ts = sorted((t for t in txns if t["instrument_id"] == iid), key=lambda x: (str(x["date"])[:10], x.get("id") or 0))
        lent = sum(_f(t["amount"]) for t in ts if t["type"] == d.BUY)
        tenure, back = _f((inst.get(iid) or {}).get("tenure_months")), 0.0
        for t in ts:
            if t["type"] not in (d.REPAYMENT, d.MATURITY):
                continue
            if t.get("principal") is not None:
                back += _f(t["principal"])
                continue
            amt, left = _f(t["amount"]), max(lent - back, 0.0)
            share = left if t["type"] == d.MATURITY or not tenure else min(lent / tenure, left)
            filled[id(t)] = min(amt, share)
            back += filled[id(t)]
    return [dict(t, principal=filled[id(t)]) if id(t) in filled else t for t in txns]


def p2p_write_down_from(inst: dict, today: date) -> date:
    """A defaulted loan is written down from its due date (or today if it isn't due yet)."""
    mat = inst.get("maturity_date")
    return min(to_date(mat), today) if mat else today


def _p2p_position(inst: dict, ts: list[dict], today: date, recovery: float | None = None) -> dict:
    r = p2p_repaid(inst, ts)
    lent, principal_back, outstanding = r["lent"], r["principal_back"], r["outstanding"]
    interest, fees, last_repayment = r["interest"], r["fees"], r["last_repayment"]
    status = (inst.get("status") or "active").lower()
    loss = outstanding if status == "closed" else 0.0
    value = 0.0 if status == "closed" else outstanding
    # a defaulted loan counts at the share expected back (setting p2pDefaultRecovery, default 0%)
    written_down = outstanding * (1 - (100.0 if recovery is None else recovery) / 100) if status == "defaulted" else 0.0
    value -= written_down
    mat = inst.get("maturity_date")
    overdue_days = (today - to_date(mat)).days if mat and status == "active" and outstanding > 1 else 0

    flows = [(to_date(t["date"]), -_f(t["amount"]) if t["type"] == d.BUY else _f(t["amount"])) for t in ts]
    if value > EPS:
        flows.append((today, value))
    pos = _base(inst)
    pos.update({
        "quantity": None, "cost": r2(outstanding if status != "closed" else 0.0), "value": r2(value),
        "invested": r2(lent), "principal_repaid": r2(principal_back), "outstanding": r2(outstanding),
        "interest": r2(interest), "fees": r2(fees), "income": r2(interest), "realized": r2(-loss),
        "principal_loss": r2(loss), "unrealized": r2(-written_down), "unrealized_pct": None, "has_price": False,
        "written_down": r2(written_down),
        "total_return": r2(interest - loss - written_down), "xirr": _pct(xirr(flows)), "day_change": 0.0,
        "first_date": ts[0]["date"] if ts else None, "last_date": ts[-1]["date"] if ts else None,
        "last_repayment": last_repayment, "overdue_days": max(overdue_days, 0),
        "at_risk": r2(outstanding) if status == "defaulted" else 0.0,
        "is_open": status != "closed" and outstanding > 0.01, "txn_count": len(ts),
    })
    return pos


def add_months(dt: date, n: int) -> date:
    y, m = divmod(dt.month - 1 + n, 12)
    year = dt.year + y
    return date(year, m + 1, min(dt.day, monthrange(year, m + 1)[1]))


def emi_principal_paid(lent: float, rate_pct: float, tenure: int) -> list[float]:
    """Principal repaid after each EMI of an equal-instalment loan (P2P loans on Indian platforms repay this way)."""
    r = (rate_pct or 0) / 1200
    out, bal = [], lent
    emi = lent * r / (1 - (1 + r) ** -tenure) if r > 0 else lent / tenure
    for _ in range(tenure):
        princ = emi - bal * r if r > 0 else emi
        bal = max(bal - princ, 0.0)
        out.append(lent - bal)
    return out


def _p2p_schedules(positions: list[dict], today: date) -> None:
    """Monthly EMI status for active P2P loans: EMIs fall due each month up to the maturity date (the last EMI),
    so the first is `tenure − 1` months before it. EMIs paid are read from the principal repaid against the loan's
    own repayment schedule. Status is measured on the date of the latest repayment recorded for that person
    (the statement date), so an old import doesn't make every loan look late. Sets next_due, emis_*, data_as_of
    and overdue_days (days since the first unpaid EMI fell due, 0 when up to date)."""
    by_owner: dict[str, list[dict]] = defaultdict(list)
    for p in positions:
        if p["asset_class"] == d.P2P:
            by_owner[p["owner"]].append(p)
    for owner, loans in by_owner.items():
        last = [to_date(p["last_repayment"]) for p in loans if p.get("last_repayment")]
        ref = min(max(last), today) if last else today
        for p in loans:
            p["data_as_of"] = ref.isoformat()
            tenure = int(_f(p.get("tenure_months")))
            if (p.get("status") or "active").lower() != "active" or (p.get("outstanding") or 0) <= 1 \
                    or not p.get("maturity_date") or tenure <= 0:
                continue
            last_emi = to_date(p["maturity_date"])
            dues = [add_months(last_emi, k - tenure + 1) for k in range(tenure)]
            cum = emi_principal_paid(_f(p.get("invested")), _f(p.get("rate")), tenure)
            tol = max(1.0, 0.02 * _f(p.get("invested")))
            paid = sum(1 for c in cum if c <= _f(p.get("principal_repaid")) + tol)
            due = sum(1 for x in dues if x <= ref)
            nxt = dues[paid] if paid < tenure else None
            p.update({"emis_total": tenure, "emis_paid": paid, "emis_behind": max(due - paid, 0),
                      "next_due": nxt.isoformat() if nxt else None,
                      "overdue_days": (ref - nxt).days if nxt and nxt < ref else 0})


def fd_accrued(principal: float, rate_pct: float, start: date, end: date) -> float:
    """Quarterly-compounded value (Indian bank convention for cumulative FDs)."""
    years = max((end - start).days, 0) / 365.0
    return principal * (1 + rate_pct / 400.0) ** (4 * years)


def fd_value(inst: dict, ts: list[dict], on: date) -> dict:
    """An FD's value at the end of `on`: each deposit compounds quarterly from its own date up to the maturity
    date (never past it). An interest payout clears the interest earned so far (the bank pays out what has
    accrued, sometimes less tax), so a payout FD goes back to its principal; zero once a maturity entry exists.
    `balance` at `anchor` is what compounds from the last entry on. Shared by the portfolio and the history."""
    iso = on.isoformat()
    upto = [t for t in ts if str(t["date"])[:10] <= iso]
    principal = sum(_f(t["amount"]) for t in upto if t["type"] == d.BUY)
    payouts = sum(_f(t["amount"]) for t in upto if t["type"] == d.INTEREST)
    matured = [t for t in upto if t["type"] == d.MATURITY]
    rate = _f(inst.get("rate"))
    mat = to_date(inst["maturity_date"]) if inst.get("maturity_date") else None
    if matured or not principal:
        return {"principal": principal, "payouts": payouts, "accrued": 0.0, "value": 0.0, "matured": bool(matured),
                "anchor": on, "balance": 0.0}
    cap = lambda day: min(day, mat) if mat else day
    deposited = balance = 0.0
    anchor = cap(to_date(upto[0]["date"]))
    for t in upto:
        day = cap(to_date(t["date"]))
        balance, anchor = fd_accrued(balance, rate, anchor, day), day
        if t["type"] == d.BUY:
            deposited += _f(t["amount"])
            balance += _f(t["amount"])
        elif t["type"] == d.INTEREST:
            balance = deposited
    value = fd_accrued(balance, rate, anchor, cap(on))
    return {"principal": principal, "payouts": payouts, "accrued": value - principal, "value": value, "matured": False,
            "anchor": anchor, "balance": balance}


def _fd_position(inst: dict, ts: list[dict], today: date) -> dict:
    principal = sum(_f(t["amount"]) for t in ts if t["type"] == d.BUY)
    payouts = sum(_f(t["amount"]) for t in ts if t["type"] == d.INTEREST)
    matured = [t for t in ts if t["type"] == d.MATURITY]
    rate = _f(inst.get("rate"))
    mat = to_date(inst["maturity_date"]) if inst.get("maturity_date") else None
    if matured:
        received = sum(_f(t["amount"]) for t in matured)
        value, accrued, realized = 0.0, 0.0, received - principal
    else:
        fv = fd_value(inst, ts, today)
        accrued, value, realized = fv["accrued"], fv["value"], 0.0
    flows = [(to_date(t["date"]), -_f(t["amount"]) if t["type"] == d.BUY else _f(t["amount"])) for t in ts]
    if value > EPS:
        flows.append((today, value))
    pos = _base(inst)
    pos.update({
        "quantity": None, "cost": r2(0.0 if matured else principal), "value": r2(value), "invested": r2(principal),
        "accrued_interest": r2(accrued), "income": r2(payouts), "realized": r2(realized),
        "unrealized": r2(accrued), "unrealized_pct": r2(accrued / principal * 100) if principal and not matured else None,
        "has_price": False, "total_return": r2(realized + payouts + accrued), "xirr": _pct(xirr(flows)), "day_change": 0.0,
        "first_date": ts[0]["date"] if ts else None, "last_date": ts[-1]["date"] if ts else None,
        "days_to_maturity": (mat - today).days if mat and not matured else None,
        # an FD that pays its interest out returns just the deposit at the end
        "maturity_value": (r2(principal if payouts > EPS else fd_value(inst, ts, max(mat, today))["value"])
                           if mat and rate and not matured else None),
        "is_open": not matured and principal > 0, "txn_count": len(ts),
    })
    return pos


def epf_balance(ts: list[dict], until: str | None = None) -> float:
    """Contributions plus interest credited, less withdrawals, up to a date."""
    bal = 0.0
    for t in ts:
        if until and str(t["date"])[:10] > until:
            break
        amt = _f(t["amount"])
        bal += amt if t["type"] in (d.BUY, d.CREDIT) else -amt if t["type"] == d.SELL else 0.0
    return bal


def epf_year_end(day: date) -> date:
    """The 31 March that interest credited on `day` runs up to: that month's end when it is posted in March (the year
    is closing), otherwise the last one gone by."""
    return date(day.year if day.month >= 3 else day.year - 1, 3, 31)


def fund_effective(t: dict, ppf: bool) -> date:
    """The day a contribution starts, or a withdrawal stops, earning. EPF pays each month on the balance it opened
    with, so a contribution earns from the next month. PPF pays on the lowest balance after the 5th, so a deposit
    by the 5th earns for that month. Money withdrawn earns nothing in the month it leaves. A balance brought in on
    1 April is what the year opened with, so it earns from April."""
    day = to_date(t["date"])
    first = day.replace(day=1)
    opened = day == first and str(t.get("notes") or "").startswith("Opening balance")
    if t["type"] == d.SELL or opened or (ppf and day.day <= 5):
        return first
    return date(first.year + first.month // 12, first.month % 12 + 1, 1)


def is_ppf(inst: dict) -> bool:
    return (inst.get("category") or "").lower() == d.CAT_PPF


def epf_accrued(ts: list[dict], rate_pct: float | None, today: date, ppf: bool = False) -> float:
    """Interest earned but not yet credited, worked out as EPFO and the PPF banks do (only PPF is valued with it;
    EPF counts the interest its passbook lists): each month earns a twelfth of
    that year's rate on that month's balance (`fund_effective` says which month money starts in), and a year's
    interest joins the balance on 31 March. The month in progress counts for the days gone by. EPFO often posts
    interest months late, so a credit settles everything up to the 31 March on or before its date."""
    if not ts:
        return 0.0
    credits = [t for t in ts if t["type"] == d.CREDIT]
    month = min(fund_effective(t, ppf) for t in ts if t["type"] != d.CREDIT) if len(credits) < len(ts) else epf_year_end(to_date(ts[0]["date"]))
    bal = sum(_f(t["amount"]) for t in credits)
    if credits:
        month = max(epf_year_end(to_date(credits[-1]["date"])) + timedelta(days=1), month)
    month = month.replace(day=1)
    moves = sorted((fund_effective(t, ppf), _f(t["amount"]) if t["type"] == d.BUY else -_f(t["amount"]))
                   for t in ts if t["type"] in (d.BUY, d.SELL))
    i, accrued, pending = 0, 0.0, 0.0      # pending: this year's interest, not earning yet
    while month <= today:
        while i < len(moves) and moves[i][0] <= month:
            bal += moves[i][1]
            i += 1
        nxt = date(month.year + month.month // 12, month.month % 12 + 1, 1)
        days = (nxt - month).days
        gone = min((today - month).days + 1, days) / days
        pending += max(bal + accrued, 0.0) * rates.fund_rate(month, ppf, rate_pct) / 1200 * gone
        if nxt.month == 4 and nxt <= today + timedelta(days=1):
            accrued, pending = accrued + pending, 0.0
        month = nxt
    return max(accrued + pending, 0.0)


def _epf_position(inst: dict, ts: list[dict], today: date) -> dict:
    contributed = sum(_f(t["amount"]) for t in ts if t["type"] == d.BUY)
    credited = sum(_f(t["amount"]) for t in ts if t["type"] == d.CREDIT)
    withdrawn = sum(_f(t["amount"]) for t in ts if t["type"] == d.SELL)
    ppf = is_ppf(inst)
    rate = rates.fund_rate(today, ppf, _f(inst.get("rate")) or None)
    balance = contributed + credited - withdrawn
    # EPF is what the passbook says: interest counts once it is credited there, never worked out from the rate
    accrued = epf_accrued(ts, _f(inst.get("rate")) or None, today, ppf) if ppf and balance > EPS else 0.0
    value = max(balance + accrued, 0.0)
    net_in = max(contributed - withdrawn, 0.0)
    flows = [(to_date(t["date"]), -_f(t["amount"]) if t["type"] == d.BUY else _f(t["amount"]))
             for t in ts if t["type"] in (d.BUY, d.SELL)]
    if value > EPS:
        flows.append((today, value))
    gain = value + withdrawn - contributed    # not value − net_in: more can come out than ever went in
    pos = _base(inst)
    pos.update({
        "quantity": None, "cost": r2(net_in), "value": r2(value), "invested": r2(contributed), "proceeds": r2(withdrawn),
        "interest_credited": r2(credited), "accrued_interest": r2(accrued), "rate": rate,
        "income": 0.0, "realized": 0.0, "unrealized": r2(gain), "unrealized_pct": r2(gain / net_in * 100) if net_in > EPS else None,
        "has_price": False, "total_return": r2(gain), "xirr": _pct(xirr(flows)), "day_change": 0.0,
        "first_date": ts[0]["date"] if ts else None, "last_date": ts[-1]["date"] if ts else None,
        "is_open": value > EPS, "txn_count": len(ts),
    })
    return pos


def _wallet_position(inst: dict, ts: list[dict], net_to_stocks_fc: float, fx: float, net_to_stocks_inr: float = 0.0) -> dict:
    """The USD wallet at the owner's average deposit rate. Dollars moved into US stocks (`net_to_stocks_fc`, buys
    less sales and dividends) were recorded there at `net_to_stocks_inr` rupees; the difference from what those
    dollars cost is a currency gain realised here, so wallet + stocks add up to value − rupees put in."""
    in_fc = sum(_f(t["amount_fc"]) for t in ts if t["type"] == d.FX_IN)
    in_inr = sum(_f(t["amount"]) for t in ts if t["type"] == d.FX_IN)
    out_fc = sum(_f(t["amount_fc"]) for t in ts if t["type"] == d.FX_OUT)
    out_inr = sum(_f(t["amount"]) for t in ts if t["type"] == d.FX_OUT)
    avg_rate = in_inr / in_fc if in_fc else 0.0
    balance_fc = in_fc - out_fc - net_to_stocks_fc
    cost = balance_fc * avg_rate
    value = balance_fc * fx if fx else cost
    fx_realized = (out_inr - out_fc * avg_rate + net_to_stocks_inr - net_to_stocks_fc * avg_rate) if avg_rate else 0.0
    pos = _base(inst)
    pos.update({
        "quantity": round(balance_fc, 4), "balance_usd": round(balance_fc, 2), "cost": r2(cost), "value": r2(value),
        "invested": r2(in_inr), "proceeds": r2(out_inr), "deposited_usd": round(in_fc, 2),
        "withdrawn_usd": round(out_fc, 2), "avg_rate": round(avg_rate, 4) if avg_rate else None,
        "current_rate": round(fx, 4) if fx else None, "unrealized": r2(value - cost),
        "unrealized_pct": r2((value - cost) / cost * 100) if cost > EPS else None, "realized": r2(fx_realized),
        "income": 0.0, "total_return": r2(fx_realized + value - cost), "has_price": bool(fx), "xirr": None,
        "day_change": 0.0, "first_date": ts[0]["date"] if ts else None, "last_date": ts[-1]["date"] if ts else None,
        "is_open": abs(balance_fc) > 0.01, "txn_count": len(ts),
    })
    return pos


def _pct(v: float | None) -> float | None:
    return None if v is None else round(v * 100, 2)


def position_flows(pos: dict, ts: list[dict], today: date) -> list[tuple[date, float]]:
    """External cash flows of one position from the investor's point of view."""
    flows = []
    for t in ts:
        typ, amt = t["type"], _f(t["amount"])
        if typ == d.BUY:
            flows.append((to_date(t["date"]), -amt))
        elif typ in (d.SELL, d.DIVIDEND, d.INTEREST, d.REPAYMENT, d.MATURITY):
            flows.append((to_date(t["date"]), amt))
    return flows


AUTO_ESCROW_NOTES = ("Auto:", "LenDen repayment", "Loan funded")   # rows the app (or the old app) generated


def is_wallet_cash(c: dict) -> bool:
    """A P2P wallet top-up or withdrawal the user recorded: an unlinked Deposit / Withdrawal on the escrow account.
    Generated rows (loans funded, the old app's automatic lending and repayment rows) are not."""
    return (c.get("account") == "p2p_escrow" and not c.get("transaction_id") and c.get("kind") in ("Deposit", "Withdrawal")
            and not str(c.get("notes") or "").startswith(AUTO_ESCROW_NOTES))


def p2p_wallets(instruments: list[dict], txns: list[dict], cash: list[dict] | None, today: date) -> dict[str, dict]:
    """Each owner's P2P wallet (LenDenClub and similar): money added from the bank, loans funded from it, money
    withdrawn back to the bank. Repayments go straight to the bank and never touch it.

    Walked in date order: a loan larger than the balance counts the shortfall as a top-up on the loan's date (so a
    missing top-up never makes the balance negative, and with no top-ups recorded every loan is its own top-up,
    exactly as before). Returns {owner: {balance, added, topups, withdrawn, lent, flows [(iso, amount)],
    points [(iso, balance)]}}; flows use the investor's sign (money added is negative)."""
    p2p_ids = {i["id"]: i["owner"] for i in instruments if i["asset_class"] == d.P2P}
    events: dict[str, list[tuple[str, int, float]]] = defaultdict(list)
    for t in txns:
        owner = p2p_ids.get(t["instrument_id"])
        if owner and t["type"] == d.BUY and _f(t["amount"]) > 0:
            events[owner].append((str(t["date"])[:10], 1, _f(t["amount"])))
    for c in cash or []:
        if is_wallet_cash(c) and _f(c.get("amount")) > 0:
            events[c["owner"]].append((str(c["date"])[:10], 0 if c["kind"] == "Deposit" else 2, _f(c["amount"])))
    out = {}
    for owner, evs in events.items():
        bal = added = topups = withdrawn = lent = 0.0
        flows, points = [], []
        for day, kind, amt in sorted(evs):
            if day > today.isoformat():
                continue
            if kind == 0:
                bal += amt; added += amt; flows.append((day, -amt))
            elif kind == 1:
                lent += amt
                if amt > bal + EPS:
                    short = amt - bal
                    topups += short; flows.append((day, -short)); bal = 0.0
                else:
                    bal -= amt
            else:
                withdrawn += amt; flows.append((day, amt)); bal = max(bal - amt, 0.0)
            points.append((day, round(bal, 2)))
        out[owner] = {"balance": round(bal, 2), "added": round(added, 2), "topups": round(topups, 2),
                      "withdrawn": round(withdrawn, 2), "lent": round(lent, 2), "flows": flows, "points": points}
    return out


def _wallet_positions(wallets: dict[str, dict]) -> list[dict]:
    out = []
    for n, (owner, w) in enumerate(sorted(wallets.items())):
        out.append({
            "id": -(n + 1), "owner": owner, "name": "P2P wallet", "asset_class": d.P2P, "segment": d.SEG_P2P, "group": d.GRP_P2P,
            "market": None, "currency": "INR", "sector": None, "market_cap": None, "category": None, "sub_category": None,
            "tax_class": d.TAX_INCOME, "symbol": None, "price_source": None, "platform": None, "status": "wallet", "ref": None,
            "ref2": None, "rate": None, "tenure_months": None, "maturity_date": None, "notes": None,
            "quantity": None, "cost": w["balance"], "value": w["balance"], "invested": round(w["added"] + w["topups"], 2),
            "proceeds": w["withdrawn"], "income": 0.0, "realized": 0.0, "unrealized": 0.0, "unrealized_pct": None,
            "total_return": 0.0, "xirr": None, "day_change": 0.0, "has_price": False, "outstanding": 0.0, "interest": 0.0,
            "principal_repaid": 0.0, "overdue_days": 0, "at_risk": 0.0, "last_repayment": None,
            "wallet": {k: w[k] for k in ("balance", "added", "topups", "withdrawn", "lent")},
            "wallet_flows": [[dt, a] for dt, a in w["flows"]],
            "first_date": w["points"][0][0] if w["points"] else None, "last_date": w["points"][-1][0] if w["points"] else None,
            "is_open": w["balance"] > 0.01, "txn_count": 0,
        })
    return out


def wallet_owners(positions: list[dict]) -> set[str]:
    """Owners with a USD broker wallet: their US stock trades are internal to that account."""
    return {p["owner"] for p in positions if p["asset_class"] == d.CASH}


def external_flows(p: dict, ts: list[dict], owners_with_wallet: set[str], today: date) -> list[tuple[date, float]]:
    """The cash that crossed the portfolio's edge for one position (negative = money put in). One rule for
    segments, groups and benchmarks, so every return is measured on the same flows."""
    if p["asset_class"] == d.CASH:
        # bank <-> USD wallet transfers are the external flows of the US account
        return [(to_date(t["date"]), -_f(t["amount"]) if t["type"] == d.FX_IN else _f(t["amount"]))
                for t in ts if t["type"] in (d.FX_IN, d.FX_OUT)]
    if p["asset_class"] == d.P2P:
        if p.get("status") == "wallet":
            return [(to_date(dt), float(a)) for dt, a in p.get("wallet_flows") or []]
        # a loan is funded from the P2P wallet: only its repayments (straight to the bank) cross the edge
        return [(to_date(t["date"]), _f(t["amount"])) for t in ts if t["type"] in (d.REPAYMENT, d.INTEREST)]
    if p["segment"] == d.SEG_EQ_US and p["owner"] in owners_with_wallet:
        # buys, sales and dividends all happen inside the US account (dividends land in the USD wallet); only the
        # rupee transfers to and from that account cross the portfolio's edge
        return []
    return position_flows(p, ts, today)


def _segments(positions: list[dict], by_inst: dict, instruments: list[dict], today: date, targets: dict) -> list[dict]:
    inst_map = {i["id"]: i for i in instruments}
    owners_with_wallet = wallet_owners(positions)
    seg: dict[str, dict] = {}
    for p in positions:
        s = seg.setdefault(p["segment"], {"segment": p["segment"], "value": 0.0, "cost": 0.0, "invested": 0.0,
                                          "unrealized": 0.0, "realized": 0.0, "income": 0.0, "day_change": 0.0,
                                          "open_count": 0, "flows": []})
        for k in ("value", "cost", "invested", "unrealized", "realized", "income", "day_change"):
            if k == "invested" and p["asset_class"] == d.CASH:
                continue
            s[k] += _f(p.get(k))
        if p.get("is_open") and p["asset_class"] != d.CASH and p.get("status") != "wallet":
            s["open_count"] += 1
        s["flows"] += external_flows(p, by_inst.get(p["id"], []), owners_with_wallet, today)

    total_value = sum(s["value"] for s in seg.values())
    # Targets describe the mix of the classes they name; classes without one (often EPF / NPS, money that
    # isn't moved around) stay outside it, so a large EPF balance doesn't make everything else look short
    mix_value = sum(s["value"] for name, s in seg.items() if targets.get(name) is not None)
    out = []
    names = list(d.SEGMENTS) + [k for k in seg if k not in d.SEGMENTS]
    for name in names:
        if name not in seg and name not in targets:
            continue
        s = seg.get(name) or {"segment": name, "value": 0.0, "cost": 0.0, "invested": 0.0, "unrealized": 0.0,
                              "realized": 0.0, "income": 0.0, "day_change": 0.0, "open_count": 0, "flows": []}
        flows = list(s.pop("flows"))
        if s["value"] > EPS:
            flows.append((today, s["value"]))
        pct = s["value"] / total_value * 100 if total_value > 0 else 0.0
        target = targets.get(name)
        mix_pct = s["value"] / mix_value * 100 if target is not None and mix_value > 0 else None
        out.append({
            **{k: r2(v) if isinstance(v, float) else v for k, v in s.items()},
            "pct": round(pct, 2),
            "target": target,
            "mix_pct": round(mix_pct, 2) if mix_pct is not None else None,
            "drift": round(mix_pct - float(target), 2) if mix_pct is not None else None,
            "unrealized_pct": r2(s["unrealized"] / s["cost"] * 100) if s["cost"] > EPS else None,
            "total_return": r2(s["unrealized"] + s["realized"] + s["income"]),
            "xirr": _pct(xirr(flows)),
            "_flows": flows,
        })
    return out


def _totals(positions: list[dict], segments: list[dict], today: date) -> dict:
    value = sum(_f(p["value"]) for p in positions)
    cost = sum(_f(p["cost"]) for p in positions)
    unrealized = sum(_f(p.get("unrealized")) for p in positions)
    realized = sum(_f(p.get("realized")) for p in positions)
    income = sum(_f(p.get("income")) for p in positions)
    day_change = sum(_f(p.get("day_change")) for p in positions)
    flows = [f for s in segments for f in s.pop("_flows")]
    flows = [f for f in flows if f[0] < today] + [(today, sum(a for dt, a in flows if dt == today))]
    priced = [p for p in positions if p.get("is_open") and p["asset_class"] in d.TRADABLE]
    missing = [p["name"] for p in priced if not p.get("has_price")]
    return {
        "value": r2(value), "cost": r2(cost), "unrealized": r2(unrealized),
        "unrealized_pct": r2(unrealized / cost * 100) if cost > EPS else None,
        "realized": r2(realized), "income": r2(income), "total_gain": r2(unrealized + realized + income),
        "day_change": r2(day_change), "day_change_pct": r2(day_change / (value - day_change) * 100) if value - day_change > EPS else None,
        "xirr": _pct(xirr(flows)), "open_positions": sum(1 for p in positions if p.get("is_open") and p["asset_class"] != d.CASH
                                                         and p.get("status") != "wallet"),
        "missing_prices": missing,
    }
