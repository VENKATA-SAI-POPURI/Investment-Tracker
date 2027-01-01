"""The Add screen's three shortcuts, so recording money takes as little typing as possible.

1. `detect`: which kind of statement a file is, from its contents.
2. `expected`: what should have happened by now (SIPs, EPF, loan EMIs, FD interest and maturities), worked out from
   plans and from what repeats; the owner confirms the lot in one tap. Entries made this way have the source
   'expected', and a statement imported later replaces them with what really happened.
3. `parse`: one typed sentence ("bought 10 infosys at 1500 yesterday") into an entry to confirm.
"""
from __future__ import annotations

import calendar
import re
from collections import defaultdict
from datetime import date, datetime, timedelta

from . import domain as d
from .analytics import plans
from .analytics.portfolio import add_months, emi_principal_paid, to_date, _f

SOURCE = "expected"
BACK_DAYS, AHEAD_DAYS = 100, 31
STAMP_DUTY = 0.00005      # taken from every mutual fund purchase before units are bought


# ── 1 · which statement is it? ──

def detect(name: str, data: bytes, password: str | None) -> str:
    """'cas', 'epf', 'kite', 'lenden', 'csv' or 'locked' (a PDF that needs its password)."""
    from .importers import epf_passbook, lenden, tradebook
    if data[:5] == b"%PDF-" or name.lower().endswith(".pdf"):
        try:
            text = epf_passbook.pdf_text(data, password).lower()
        except epf_passbook.PassbookError as e:
            if "password" in str(e).lower():
                return "locked"
            raise ValueError(f"{name}: this PDF can't be opened")
        epf = "passbook" in text and ("epf" in text or "provident fund" in text or "uan" in text)
        return "epf" if epf and "consolidated account statement" not in text else "cas"
    if data[:2] == b"PK":
        head = _first_row(data)
        if "asset_class" in head and "amount" in head:
            return "csv"      # the app's own template, saved as a workbook
        try:
            lenden.detect(lenden.read_sheets(data))
            return "lenden"
        except Exception:  # noqa: BLE001 — not a LenDen workbook: try Zerodha next
            pass
        tradebook.parse(data, name)
        return "kite"
    head = data[:4000].decode("utf-8-sig", "ignore").lower().replace(" ", "_")
    if "trade_type" in head and "symbol" in head:
        return "kite"
    if "asset_class" in head and "amount" in head:
        return "csv"
    raise ValueError(f"{name}: this isn't a statement the app knows. It reads mutual fund CAS, Zerodha tradebooks, EPF passbooks and LenDen reports")


def _first_row(data: bytes) -> set[str]:
    """The header cells of a workbook's first sheet, lower-cased with spaces as underscores; empty when it won't open."""
    import io
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            row = next(wb.worksheets[0].iter_rows(min_row=1, max_row=1, values_only=True), ())
        finally:
            wb.close()
    except Exception:  # noqa: BLE001 — not a workbook openpyxl can read: let the other detectors say so
        return set()
    return {str(c).strip().lower().replace(" ", "_") for c in row if c not in (None, "")}


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def as_csv_text(data: bytes) -> str:
    """The first sheet of a workbook in the app's template as CSV text: dates as YYYY-MM-DD, numbers plain, blank rows
    left out."""
    import csv
    import io
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    try:
        for row in wb.worksheets[0].iter_rows(values_only=True):
            if any(c not in (None, "") for c in row):
                writer.writerow([_cell(c) for c in row])
    finally:
        wb.close()
    return out.getvalue()


# ── 2 · what should have happened ──

def _months_back(day: date, n: int) -> str:
    y, m = divmod(day.year * 12 + day.month - 1 - n, 12)
    return f"{y}-{m + 1:02d}"


def _in_month(year_month: str, dom: int) -> date:
    y, m = int(year_month[:4]), int(year_month[5:7])
    return date(y, m, min(dom, calendar.monthrange(y, m)[1]))


def _monthly_habit(ts: list[dict], today: date) -> tuple[float, int] | None:
    """(amount, day of month) when the last three months each have one similar purchase, else None."""
    by = defaultdict(list)
    for t in ts:
        if t["type"] == d.BUY and not t.get("kind") and not d.carried_money(t):
            by[str(t["date"])[:7]].append(t)
    for shift in (0, 1, 2):          # this month's may not be in yet; statements can lag a month more
        rows = [by.get(_months_back(today, k + shift)) for k in range(3)]
        if all(r and len(r) == 1 for r in rows):
            amounts = [_f(r[0]["amount"]) for r in rows]
            days = sorted(to_date(r[0]["date"]).day for r in rows)
            if min(amounts) > 0 and max(amounts) / min(amounts) < 1.25 and days[-1] - days[0] <= 10:
                return amounts[0], days[1]
    return None


def _payout_habit(ts: list[dict], start: date) -> tuple[float, int] | None:
    """(amount, months between) for a deposit or bond that pays interest regularly."""
    pays = sorted((t for t in ts if t["type"] == d.INTEREST), key=lambda t: t["date"])
    if len(pays) < 2:
        return None
    gap = round((to_date(pays[-1]["date"]) - to_date(pays[-2]["date"])).days / 30.44)
    return (_f(pays[-1]["amount"]), gap) if gap in (1, 3, 6, 12) else None


def expected(instruments: list[dict], txns: list[dict], sips: list[dict], positions: list[dict], today: date,
             skipped: set[str] = frozenset()) -> list[dict]:
    """Entries due in the last 100 days and still missing, plus those coming in the next 31, oldest first:
    {id, kind, owner, instrument_id, name, date, amount, due (True once its day has come), entry}."""
    lo, hi = today - timedelta(days=BACK_DAYS), today + timedelta(days=AHEAD_DAYS)
    by = defaultdict(list)
    for t in txns:
        by[t["instrument_id"]].append(t)
    inst = {i["id"]: i for i in instruments}
    out: list[dict] = []

    def add(kind: str, i: dict, day: date, amount: float, entry: dict):
        key = f"{kind}:{i['id']}:{day.isoformat()}"
        if lo <= day <= hi and amount > 0 and key not in skipped:
            out.append({"id": key, "kind": kind, "owner": i["owner"], "instrument_id": i["id"], "name": i["name"],
                        "asset_class": i["asset_class"], "date": day.isoformat(), "amount": round(amount, 2), "due": day <= today,
                        "entry": {"date": day.isoformat(), "amount": round(amount, 2), **entry}})

    def recorded(i: dict, day: date, before: int, after: int) -> bool:
        return any(t["type"] == d.BUY and -before <= (to_date(t["date"]) - day).days <= after for t in by[i["id"]])

    planned = set()
    for s in sips:
        i = inst.get(s.get("instrument_id"))
        if not i or not s.get("active", 1) or i["asset_class"] not in (d.MUTUAL_FUND, d.EPF, d.NPS):
            continue
        planned.add(i["id"])
        gap = {"weekly": 3}.get(s.get("frequency"), 12)
        for day in plans.due_dates(s, lo, hi):
            if not recorded(i, day, min(gap, 5), gap):
                add("sip", i, day, plans.planned_amount(s, day), {"type": d.BUY})

    for i in instruments:
        ts = by[i["id"]]
        if not ts or (i.get("status") or "active") != "active":
            continue
        ac = i["asset_class"]
        if ac in (d.MUTUAL_FUND, d.EPF) and i["id"] not in planned:
            habit = _monthly_habit(ts, today)
            if habit:
                last = max(str(t["date"])[:7] for t in ts if t["type"] == d.BUY)
                for k in (1, 0, -1):
                    ym = _months_back(today, k)
                    if ym > last:
                        add("sip" if ac == d.MUTUAL_FUND else "epf", i, _in_month(ym, habit[1]), habit[0], {"type": d.BUY})
        if ac in (d.FIXED_DEPOSIT, d.COMMODITY) and not any(t["type"] == d.MATURITY for t in ts):
            mat = to_date(i["maturity_date"]) if i.get("maturity_date") else None
            habit = _payout_habit(ts, to_date(ts[0]["date"]))
            if habit:
                last = max(to_date(t["date"]) for t in ts if t["type"] == d.INTEREST)
                for k in range(1, 4):
                    day = add_months(last, habit[1] * k)
                    if day <= hi and (not mat or day < mat):
                        add("interest", i, day, habit[0], {"type": d.INTEREST})

    for p in positions:
        i = inst.get(p["id"])
        if not i or not p.get("is_open"):
            continue
        if p["asset_class"] == d.FIXED_DEPOSIT and p.get("maturity_date") and p.get("maturity_value"):
            principal = _f(p.get("invested"))
            add("maturity", i, to_date(p["maturity_date"]), _f(p["maturity_value"]), {"type": d.MATURITY, "principal": round(principal, 2)})
        if p["asset_class"] == d.P2P and p.get("emis_total") and (p.get("emis_paid") or 0) < p["emis_total"]:
            n, lent, rate = int(p["emis_total"]), _f(p.get("invested")), _f(p.get("rate"))
            cum, r = emi_principal_paid(lent, rate, n), rate / 1200
            emi = lent * r / (1 - (1 + r) ** -n) if r > 0 else lent / n
            net = _f(p.get("interest")) / (_f(p.get("interest")) + _f(p.get("fees"))) if _f(p.get("fees")) and _f(p.get("interest")) > 0 else 1.0
            for k in range(int(p["emis_paid"]), n):
                back = cum[k] - (cum[k - 1] if k else 0.0)
                add("emi", i, add_months(to_date(p["maturity_date"]), k - n + 1), back + (emi - back) * net,
                    {"type": d.REPAYMENT, "principal": round(back, 2)})
    out.sort(key=lambda e: (e["date"], e["name"], e["id"]))
    return out


def replaces(real: dict, guess: dict) -> bool:
    """Does an imported entry stand for the one confirmed from the expected list?"""
    window = {d.EPF: 45, d.MUTUAL_FUND: 8}.get(guess["asset_class"], 0)
    a, b = _f(real["amount"]), _f(guess["amount"])
    return (real["type"] == guess["type"] and abs((to_date(real["date"]) - to_date(guess["date"])).days) <= window
            and b > 0 and abs(a - b) / b <= 0.15)


def covered_guesses(held: list[dict], real: list[dict]) -> set[int]:
    """Ids of the entries confirmed from the expected list that the real ones stand for, each real one used once."""
    left, out = list(real), set()
    for t in (t for t in held if t.get("source") == SOURCE):
        hit = next((r for r in left if replaces(r, t)), None)
        if hit:
            left.remove(hit)
            out.add(t["id"])
    return out


# ── 3 · one typed sentence ──

_UNIT = {"k": 1e3, "thousand": 1e3, "l": 1e5, "lac": 1e5, "lakh": 1e5, "lakhs": 1e5, "lacs": 1e5, "cr": 1e7, "crore": 1e7, "crores": 1e7}
_NUM = r"(?:rs\.?|inr|₹|\$)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakhs?|lacs?|l|crores?|cr)?\b"
_MONTHS = {m.lower(): n for n, m in enumerate(calendar.month_abbr) if m}
_TYPES = (
    (d.DIVIDEND, r"\bdividends?\b"), (d.INTEREST, r"\binterest\b"),
    (d.SELL, r"\b(?:sold|sell|sale|redeemed|redeem|withdrew|withdraw|withdrawn)\b"),
    (d.BUY, r"\b(?:bought|buy|purchased|purchase|invested|invest|added|add|sip|deposited|deposit|contributed|paid|put|opened|open)\b"),
)
_STOP = set("a an the of in into on at for from to my rs inr shares share units unit grams gram g gm nos qty each per worth rate price "
            "amount with and new received got by is was stock fund mutual p a pa percent".split())


def _num(m: re.Match) -> float:
    return float(m.group(1).replace(",", "")) * _UNIT.get((m.group(2) or "").lower(), 1)


def _take_date(s: str, today: date) -> tuple[str, date]:
    for word, back in (("day before yesterday", 2), ("yesterday", 1), ("today", 0)):
        if word in s:
            return s.replace(word, " "), today - timedelta(days=back)
    names = "|".join(_MONTHS)
    for pat, order in ((r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", "ymd"), (r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\b", "dmy"),
                       (rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({names})[a-z]*\.?(?:,?\s+(\d{{4}}))?\b", "dmy"),
                       (rf"\b({names})[a-z]*\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", "mdy")):
        m = re.search(pat, s)
        if not m:
            continue
        part = dict(zip(order, m.groups()))
        month = _MONTHS.get(part["m"]) or int(part["m"])
        year = int(part["y"]) if part.get("y") else today.year
        year += 2000 if year < 100 else 0
        try:
            day = date(year, month, int(part["d"]))
        except ValueError:
            continue
        if not part.get("y") and day > today:
            day = day.replace(year=year - 1)
        return s[:m.start()] + " " + s[m.end():], day
    return s, today


def _match(words: list[str], instruments: list[dict]) -> list[dict]:
    """The holdings the words name, best first: every word must start some word of the name or the ticker."""
    hits = []
    for i in instruments:
        name = re.findall(r"[a-z0-9&]+", i["name"].lower()) + [(i.get("symbol") or "").lower().split(".")[0]]
        if words and all(any(n.startswith(w) for n in name if n) for w in words):
            hits.append((len(name), i))
    return [i for _, i in sorted(hits, key=lambda h: h[0])]


def parse(text: str, instruments: list[dict], today: date) -> dict:
    """{asset_class, type, instrument_id, name, date, quantity, price, amount, amount_fc, rate, maturity_date, choices,
    missing}: what the sentence says. `missing` lists what still has to be filled in before it can be saved."""
    raw = " ".join((text or "").split())
    s, day = _take_date(f" {raw.lower()} ", today)
    out: dict = {"text": raw, "date": day.isoformat(), "quantity": None, "price": None, "amount": None, "amount_fc": None,
                 "rate": None, "maturity_date": None, "instrument_id": None, "name": None, "choices": [], "missing": []}

    m = re.search(r"(?:at|@)?\s*(\d+(?:\.\d+)?)\s*(?:%|percent)(?:\s*p\.?a\.?)?", s)
    if m:
        out["rate"] = float(m.group(1))
        s = s[:m.start()] + " " + s[m.end():]
    m = re.search(r"\b(?:for\s+)?(\d+)\s*(years?|yrs?|months?|days?)\b", s)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        out["maturity_date"] = (day + timedelta(days=n) if unit.startswith("d") else add_months(day, n * (12 if unit.startswith("y") else 1))).isoformat()
        s = s[:m.start()] + " " + s[m.end():]
    m = re.search(r"\$\s*(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s*(?:usd|dollars?)\b", s)
    usd = float((m.group(1) or m.group(2)).replace(",", "")) if m else None
    if m:
        s = s[:m.start()] + " " + s[m.end():]

    typ = next((t for t, pat in _TYPES if re.search(pat, s)), None)
    for _, pat in _TYPES:
        s = re.sub(pat, " ", s)
    m = re.search(r"(?:\bat\b|@)\s*" + _NUM, s)
    if m:
        out["price"] = _num(m)
        s = s[:m.start()] + " " + s[m.end():]
    m = re.search(r"\b(?:for|worth|of|total)\s+" + _NUM + r"(?!\s*(?:shares?|units?|g\b|grams?))", s)
    if m:
        out["amount"] = _num(m)
        s = s[:m.start()] + " " + s[m.end():]
    m = re.search(_NUM + r"\s*(shares?|units?|grams?|gm|g|nos)?\b", s)
    if m:
        n, counted = _num(m), m.group(3) or out["price"] is not None or out["amount"] is not None
        out["quantity" if counted else "amount"] = n
        s = s[:m.start()] + " " + s[m.end():]

    words = [w for w in re.findall(r"[a-z0-9&]+", s) if w not in _STOP]
    kinds = {"epf": d.EPF, "pf": d.EPF, "ppf": d.EPF, "nps": d.NPS, "fd": d.FIXED_DEPOSIT}
    named = next((w for w in words if w in kinds), None)
    if named == "fd" or ("fixed" in words and "deposit" in raw.lower()):
        bank = " ".join(w for w in words if w not in ("fd", "fixed"))
        if typ == d.INTEREST:
            hits = _match(bank.split(), [i for i in instruments if i["asset_class"] == d.FIXED_DEPOSIT])
        else:
            hits = []
            out.update(asset_class=d.FIXED_DEPOSIT, type=d.BUY, name=f"{bank.upper() if len(bank) <= 5 else bank.title()} FD".strip())
    elif usd is not None and not [w for w in words if w not in ("account", "wallet", "us", "sent", "transferred", "transfer")]:
        hits = []
        out.update(asset_class=d.CASH, type=d.FX_OUT if typ == d.SELL else d.FX_IN, name="USD Wallet", amount_fc=usd)
    elif named:
        ppf = named == "ppf"
        hits = [i for i in instruments if i["asset_class"] == kinds[named] and ((i.get("category") or "").lower() == d.CAT_PPF) == ppf]
        out.update(asset_class=kinds[named], name=hits[0]["name"] if hits else named.upper(), category="PPF" if ppf else None)
    else:
        usable = [i for i in instruments if i["asset_class"] in d.TRADABLE + (d.NPS, d.FIXED_DEPOSIT)]
        hits = _match(words, usable)
        if not hits:
            out.update(name=" ".join(words).title() or None, asset_class=None)
    if hits:
        i = hits[0]
        out.update(instrument_id=i["id"], name=i["name"], asset_class=i["asset_class"])
        out["choices"] = [{"id": x["id"], "name": x["name"]} for x in hits[:5]] if len(hits) > 1 else []
    out["type"] = out.get("type") or typ or d.BUY
    if out["type"] == d.INTEREST and out.get("asset_class") == d.EPF:
        out["type"] = d.CREDIT
    ac = out.get("asset_class")
    if usd is not None and ac == d.EQUITY:
        out["amount_fc"] = usd
    if out["price"] and out["quantity"] and out["amount"] is None:
        out["amount"] = round(out["price"] * out["quantity"], 2)
    if out["price"] and out["amount"] and out["quantity"] is None:
        out["quantity"] = round(out["amount"] / out["price"], 4)

    need = out["missing"]
    if not out["name"]:
        need.append("name")
    if ac is None:
        need.append("asset_class")
    if out["amount"] is None:
        need.append("amount")
    if out["type"] in (d.BUY, d.SELL) and out["quantity"] is None and ac in (None, d.EQUITY, d.COMMODITY, d.NPS):
        need.append("quantity")
    if ac == d.FIXED_DEPOSIT and out["type"] == d.BUY:
        need += [k for k in ("rate", "maturity_date") if not out[k]]
    return out
