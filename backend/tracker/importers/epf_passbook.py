"""EPFO member passbook PDFs (one per member ID and financial year, from passbook.epfindia.gov.in).

Each statement lists the opening balance, monthly contributions, withdrawals ("Claim Against PARA …"),
transfers between member IDs of the same UAN, the interest credited on 31 March and the closing
balance, as employee / employer / pension shares. The app keeps one EPF holding per UAN:
contributions become BUY, withdrawals SELL, interest CREDIT (employee + employer shares; the pension
share is a separate scheme and is not part of the EPF balance). Transfers between the uploaded member
IDs cancel out, apart from any interest EPFO added on the way; a transfer from an account whose
statements weren't uploaded counts as money coming in. Passbooks can arrive one year at a time and in
any order: each one's opening balance is checked against what is already known, so it is never added twice.
"""
from __future__ import annotations

import io
import re
from collections import defaultdict
from datetime import date, datetime

from .. import domain as d
from ..analytics.portfolio import epf_accrued

ROW = re.compile(r"^([A-Z][a-z]{2}-\d{4}) (\d{2}-\d{2}-\d{4}) (CR|DR)\b ?(.*)$")
NUM = r"-?[\d,]+(?:\.\d+)?"
FIVE = re.compile(rf"({NUM}) ({NUM}) ({NUM}) ({NUM}) ({NUM})\s*$")


class PassbookError(ValueError):
    pass


def _n(v: str) -> float:
    return float(v.replace(",", ""))


def _d(v: str) -> str:
    return datetime.strptime(v.replace("/", "-"), "%d-%m-%Y").date().isoformat()


def pdf_text(file_bytes: bytes, password: str | None = None) -> str:
    import pypdfium2 as pdfium
    try:
        pdf = pdfium.PdfDocument(io.BytesIO(file_bytes), password=password or None)
    except pdfium.PdfiumError as e:
        raise PassbookError("Couldn't open the PDF" + (" (it may need a password)" if "password" in str(e).lower() else f" ({e})"))
    return "\n".join(pdf[i].get_textpage().get_text_range() for i in range(len(pdf)))


def parse(text: str) -> dict:
    lines = [l.strip() for l in text.splitlines()]
    joined = "\n".join(lines)
    member = re.search(r"Member ID/Name\s+(\S+)\s*/\s*(.+)", joined)
    if not member:
        raise PassbookError("This doesn't look like an EPFO member passbook (no Member ID found)")
    est = re.search(r"Establishment ID/Name\s+(\S+)\s*/\s*(.+)", joined)
    uan = re.search(r"UAN\s+(\d{12})", joined)
    fy = re.search(r"Financial Year - (\d{4})-(\d{4})", joined)

    def shares(pattern):
        m = re.search(pattern + rf"\s+({NUM}) ({NUM}) ({NUM})", joined)
        return (m.group(1), _n(m.group(2)), _n(m.group(3))) if m else None

    ob = re.search(rf"OB Int\. Updated upto (\d{{2}}/\d{{2}}/\d{{4}})\s+({NUM}) ({NUM}) ({NUM})", joined)
    closing = re.search(rf"Closing Balance as on (\d{{2}}/\d{{2}}/\d{{4}})\s+({NUM}) ({NUM}) ({NUM})", joined)
    interest = re.search(rf"^Int\. Updated upto (\d{{2}}/\d{{2}}/\d{{4}})\s+({NUM}) ({NUM}) ({NUM})", joined, re.M)

    # A row starts with "Mon-YYYY DD-MM-YYYY CR|DR"; its text and amounts can wrap onto the next lines
    rows, cur = [], None
    for line in lines:
        m = ROW.match(line)
        if m:
            if cur:
                rows.append(cur)
            cur = {"wage_month": m.group(1), "date": _d(m.group(2)), "dr": m.group(3) == "DR", "text": m.group(4)}
        elif cur is not None:
            if line.startswith(("Total ", "Int. Updated", "Closing Balance")):
                rows.append(cur)
                cur = None
            elif line:
                cur["text"] += " " + line
    if cur:
        rows.append(cur)

    entries = []
    for r in rows:
        m = FIVE.search(r["text"])
        if not m:
            raise PassbookError(f"Couldn't read the amounts on the {r['wage_month']} line dated {r['date']}")
        employee, employer, pension = _n(m.group(3)), _n(m.group(4)), _n(m.group(5))
        desc = re.sub(r"\s+", " ", r["text"][:m.start()]).strip()
        upper = desc.upper()
        transfer = "TRANSFER" in upper or "PARA 57" in upper
        old = re.search(r"Old Member\s*Id-?\s*:?\s*(\w+)", desc, re.I)
        kind = ("transfer_out" if r["dr"] else "transfer_in") if transfer else ("withdrawal" if r["dr"] else "contribution")
        entries.append({"date": r["date"], "wage_month": r["wage_month"], "kind": kind, "employee": employee, "employer": employer,
                        "pension": pension, "amount": round(employee + employer, 2), "note": desc,
                        "counterpart": old.group(1).upper() if old else None})

    stmt = {"member_id": member.group(1).upper(), "name": member.group(2).strip(),
            "establishment": est.group(2).strip() if est else None, "uan": uan.group(1) if uan else None,
            "fy": f"{fy.group(1)}-{fy.group(2)[2:]}" if fy else None,
            "opening": {"date": _d(ob.group(1)), "employee": _n(ob.group(2)), "employer": _n(ob.group(3))} if ob else None,
            "interest": ({"date": _d(interest.group(1)), "employee": _n(interest.group(2)), "employer": _n(interest.group(3))}
                         if interest else None),
            "closing": {"date": _d(closing.group(1)), "employee": _n(closing.group(2)), "employer": _n(closing.group(3))} if closing else None,
            "entries": entries}
    stmt["check"] = _check(stmt)
    return stmt


def _check(s: dict) -> dict:
    """Opening + credits − debits + interest should equal the closing balance, per share."""
    out = {}
    for side in ("employee", "employer"):
        bal = (s["opening"] or {}).get(side, 0.0)
        for e in s["entries"]:
            bal += -e[side] if e["kind"] in ("withdrawal", "transfer_out") else e[side]
        bal += (s["interest"] or {}).get(side, 0.0)
        want = (s["closing"] or {}).get(side)
        out[side] = {"computed": round(bal, 2), "statement": want, "ok": want is None or abs(bal - want) < 1.5}
    out["ok"] = out["employee"]["ok"] and out["employer"]["ok"]
    return out


# ── joining passbooks to each other and to what the app already has ──
OPENED = re.compile(r"^Opening balance, FY (\d{4})-\d{2} \((\w+)\)")
CARRIED = re.compile(r"^Carried into FY (\d{4})-\d{2} \((\w+)\), which opened at ₹([\d,]+(?:\.\d+)?)")
MOVED = re.compile(r"^Moved into (\w+) on (\d{4}-\d\d-\d\d), ₹([\d,]+(?:\.\d+)?)")
SAME_MONEY = (0.8, 1.25)     # an unseen account opening within this much of the balance already held is that money, moved


def _key(t: dict) -> tuple:
    return (str(t["date"])[:10], t["type"], round(float(t["amount"] or 0)))


def _signed(t: dict) -> float:
    return float(t["amount"] or 0) * (-1 if t["type"] == d.SELL else 1)


def _total(rows: list[dict], until: str | None = None) -> float:
    return sum(_signed(t) for t in rows if until is None or str(t["date"])[:10] <= until)


def _shares(part: dict | None) -> float:
    return round((part or {}).get("employee", 0.0) + (part or {}).get("employer", 0.0), 2)


def _start(s: dict) -> int | None:
    """The year a statement's financial year starts in."""
    return int(s["fy"][:4]) if s["fy"] else None


def _fy(year: int) -> str:
    return f"{year}-{(year + 1) % 100:02d}"


def _account(t: dict) -> str | None:
    """Which account an entry already in the app came from: a member ID or an establishment; None when typed by hand."""
    notes = str(t.get("notes") or "")
    m = OPENED.match(notes) or CARRIED.match(notes)
    if m:
        return m.group(2)
    return notes.rsplit(" · ", 1)[1].strip() if t.get("source") == "import:epf" and " · " in notes else None


def _brought(t: dict) -> bool:
    """An entry an import made for an opening balance, which a later passbook can replace."""
    text = str(t.get("notes") or "")
    return bool(OPENED.match(text) or CARRIED.match(text))


def _fill(rows: list[dict], gap: float, day: str) -> list[tuple[str, float]]:
    """Money a passbook shows that `rows` don't explain, always the passbooks' own difference and never a worked-out
    amount. EPFO's rate only tells which it is: no more than a year's interest could be is interest posted late,
    anything bigger has contributions in it and counts as paid in until the missing passbook is uploaded."""
    if gap <= 1:
        return []
    ts = sorted((t for t in rows if str(t["date"])[:10] <= day), key=lambda t: str(t["date"])[:10])
    due = round(epf_accrued(ts, None, date.fromisoformat(day)), 2)
    if gap <= due * 1.03 + 5:
        return [(d.CREDIT, round(gap, 2))]
    return [(d.BUY, round(gap, 2))]


def _own_rows(s: dict) -> list[dict]:
    """One statement as plain rows, transfers included: enough to work out the interest due on it."""
    ob = s["opening"]
    rows = [{"date": ob["date"], "type": d.BUY, "amount": _shares(ob), "notes": "Opening balance"}] if ob else []
    rows += [{"date": e["date"], "type": d.SELL if e["kind"] in ("withdrawal", "transfer_out") else d.BUY, "amount": e["amount"]} for e in s["entries"]]
    return rows + ([{"date": s["interest"]["date"], "type": d.CREDIT, "amount": _shares(s["interest"])}] if _shares(s["interest"]) > 0 else [])


def _transfers(stmts: list[dict], held: list[dict], notes: list[str]) -> tuple[list[dict], set[int], set[str]]:
    """Money moving between member IDs of this UAN is not new money: (entries to record, ids of entries in the app that
    recorded one side of such a move, member IDs emptied by one). A new account can receive more than the old one
    showed, because EPFO adds the interest up to the day of the move."""
    members = {s["member_id"] for s in stmts}
    outs = [(s, e) for s in stmts for e in s["entries"] if e["kind"] == "transfer_out" and e["amount"] > 0]
    ins = [(s, e) for s in stmts for e in s["entries"] if e["kind"] == "transfer_in" and e["amount"] > 0]
    txns, remove, emptied = [], set(), set()
    text = lambda t: str(t.get("notes") or "")
    had = {_key(t) for t in held}

    def row(s, e, typ, amount, kind):
        txns.append({"date": e["date"], "type": typ, "amount": round(amount, 2), "kind": kind, "member_id": s["member_id"],
                     "notes": f"{e['note']} · {s['establishment'] or s['member_id']}"[:300]})

    def settle(mid, day, amount, parts):
        """The new money in a move, said in a way a later passbook can recognise and replace. What is there already goes."""
        was = [t for t in held if (m := MOVED.match(text(t))) and (m.group(1), m.group(2)) == (mid, day)]
        if sorted(_key(t) for t in was) != sorted((day, typ, round(amt)) for typ, amt in parts):
            remove.update(t["id"] for t in was)
        for typ, amt in parts:
            txns.append({"date": day, "type": typ, "amount": round(amt, 2), "kind": {d.CREDIT: "interest", d.SELL: "withdrawal"}.get(typ, "transfer_in"),
                         "member_id": mid, "notes": f"Moved into {mid} on {day}, ₹{amount:,.2f}: "
                         + ("interest added on the way" if typ == d.CREDIT else "taken out before the move" if typ == d.SELL else "paid in before the move, but not in the passbooks uploaded")})

    def gap(rows, before, got, day):
        return [(d.SELL, before - got)] if before - got > 1 else _fill(rows, got - before, day)

    def sides(typ):
        """Halves of a move that earlier imports recorded as money in or out."""
        return [t for t in held if t["id"] not in remove and t["type"] == typ and not _brought(t) and not MOVED.match(text(t))
                and ("TRANSFER" in text(t).upper() or "PARA 57" in text(t).upper())]

    def forget(day, typ, amount):
        hit = next((t["id"] for t in sides(typ) if _key(t) == (day, typ, round(amount))), None)
        if hit is not None:
            remove.add(hit)

    def unrecord(parts):
        for _, x in parts:
            forget(x["date"], d.BUY, x["amount"])

    def nearest(options, day, sent=None, got=None):
        """The other half: (date, amount, …) within 200 days, the new account getting no less than the old one sent."""
        fits = [o for o in options if (0.8 * got <= o[1] <= 1.02 * got if got else 0.98 * sent <= o[1] <= 1.25 * sent)
                and abs((date.fromisoformat(o[0]) - date.fromisoformat(day)).days) <= 200]
        return min(fits, key=lambda o: abs(o[1] - (got or sent)), default=None)

    def half(t):
        return (str(t["date"])[:10], float(t["amount"]), [t])

    def together(items, who, day_of):
        """Money sent once can arrive in parts (the balance, then "INTEREST AMOUNT ONLY"): parts from one old account
        into one new account within 200 days of the first. Each group is a list, in date order."""
        groups: list[list] = []
        for x in sorted(items, key=day_of):
            g = next((g for g in groups if who(x)[1] and who(g[0]) == who(x)
                      and (date.fromisoformat(day_of(x)) - date.fromisoformat(day_of(g[0]))).days <= 200), None)
            groups.append([x]) if g is None else g.append(x)
        return groups

    def old_id(t):
        m = re.search(r"Old Member\s*Id-?\s*:?\s*(\w+)", text(t), re.I)
        return m.group(1).upper() if m else None

    def arrived():
        """Moves into an account that earlier imports recorded as money in, the parts of one move together."""
        return together(sides(d.BUY), lambda t: (_account(t), old_id(t)), lambda t: str(t["date"])[:10])

    moves = []
    for g in together(ins, lambda x: (x[0]["member_id"], x[1]["counterpart"]), lambda x: x[1]["date"]):
        sent_as = sum(o[0]["member_id"] == g[0][1]["counterpart"] for o in outs) or len(sides(d.SELL))
        moves += [g] if sent_as < len(g) else [[x] for x in g]      # as many out as in: each part has its own other half

    for parts in moves:
        s, e = parts[0]
        mid, day, got = s["member_id"], e["date"], round(sum(x["amount"] for _, x in parts), 2)
        out = nearest([(o[1]["date"], o[1]["amount"], o) for o in outs if o[0]["member_id"] != mid
                       and (o[0]["member_id"] == e["counterpart"] if e["counterpart"] in members else not e["counterpart"])], day, got=got)
        sent = None if out else nearest([half(t) for t in sides(d.SELL)], day, got=got)
        if out or sent:
            if out:
                outs.remove(out[2])
                forget(out[0], d.SELL, out[1])
            else:
                remove.update(t["id"] for t in sent[2])
            unrecord(parts)
            extra = got - (out or sent)[1]
            settle(mid, day, got, [(d.CREDIT, extra)] if extra > 1 else [])
            continue
        before = [x for x in stmts if x["member_id"] == e["counterpart"] and x["closing"] and _shares(x["closing"]) > 0.5]
        if before:      # the old account's passbook for the year of the move wasn't uploaded
            unrecord(parts)
            emptied.add(e["counterpart"])
            settle(mid, day, got, gap(_own_rows(before[-1]), _shares(before[-1]["closing"]), got, day))
            continue
        was = [t for t in held if (m := MOVED.match(text(t))) and (m.group(1), m.group(2)) == (mid, day)]
        if was:         # settled by an earlier import, and nothing here says otherwise
            settle(mid, day, got, [(t["type"], float(t["amount"])) for t in was])
            continue
        mine, year_end = {mid, s["establishment"]}, f"{int(day[:4]) + (day[5:7] > '03')}-03-31"
        # The old account's interest for the year of the move is posted on 31 March, after the money has left
        late = [t for t in held if t["type"] == d.CREDIT and _account(t) and _account(t) not in mine and day <= str(t["date"])[:10] <= year_end]
        prior = [t for t in held if str(t["date"])[:10] < day and _account(t) not in mine] + late
        have = _total(prior)
        alive = any(_account(t) and _account(t) not in mine and t not in late for t in held if str(t["date"])[:10] > day)
        if not any((x["date"], d.BUY, round(x["amount"])) in had for _, x in parts) and not alive and have > 0.5 and SAME_MONEY[0] * have <= got <= SAME_MONEY[1] * have:
            notes.append(f"₹{got:,.0f} moved into {s['establishment'] or mid} on {day} is the balance the app already has, so it isn't added again")
            settle(mid, day, got, gap(prior, have, got, day))
            continue
        for who, x in parts:
            row(who, x, d.BUY, x["amount"], "transfer_in")
    gone = {e["member_id"] for e, _ in outs}
    for g in arrived():         # a move into an account already in the app, from one whose passbook is only now here
        t, old = g[0], old_id(g[0])
        last = [x for x in stmts if old and x["member_id"] == old and x["closing"] and _shares(x["closing"]) > 0.5]
        if last and last[-1]["member_id"] not in gone:
            remove.update(x["id"] for x in g)
            emptied.add(last[-1]["member_id"])
            day, got = str(t["date"])[:10], round(_total(g), 2)
            settle((_account(t) or "account").split()[0], day, got, gap(_own_rows(last[-1]), _shares(last[-1]["closing"]), got, day))
    for s, e in outs:
        day, sent = e["date"], e["amount"]
        settled = {(m.group(1), m.group(2), _n(m.group(3))) for t in held if t["id"] not in remove and (m := MOVED.match(text(t)))}
        got = nearest([half(t) for t in sides(d.BUY)] + [(str(g[0]["date"])[:10], round(_total(g), 2), g) for g in arrived() if len(g) > 1] + [(x[1], x[2], x[0]) for x in settled if x[0] != s["member_id"]], day, sent=sent)
        if got:
            forget(day, d.SELL, sent)
            mid = got[2] if isinstance(got[2], str) else str(_account(got[2][0]) or "account").split()[0]
            if not isinstance(got[2], str):
                remove.update(t["id"] for t in got[2])
            settle(mid, got[0], got[1], [(d.CREDIT, got[1] - sent)] if got[1] - sent > 1 else [])
            continue
        mine = {s["member_id"], s["establishment"]}
        others = [t for t in held if _account(t) and _account(t) not in mine]
        if any(str(t["date"])[:10] > day for t in others) and not any(OPENED.match(text(t)) for t in others) and not sides(d.SELL):
            continue    # the new account is in the app with no opening balance of its own, so its money is this money
        if (day, d.SELL, round(sent)) not in had and any(_key(x) in had for x in _own_rows(s) if x["type"] != d.SELL):
            continue    # this passbook is already in the app, with the move settled against the other account
        row(s, e, d.SELL, sent, "transfer_out")
        notes.append(f"₹{sent:,.0f} left {s['establishment'] or s['member_id']} for another account on {day}. Upload that account's passbook too, or it stays out of your balance")
    return txns, remove, emptied

def _openings(stmts: list[dict], held: list[dict], rows: list[dict], notes: list[str]) -> tuple[list[dict], set[int]]:
    """What to record for the balance each passbook opens with: all of it when nothing earlier is known, only what is
    missing (usually interest posted after the last passbook was downloaded) when the app or an earlier passbook already
    has the money. Opening balances recorded by earlier imports are checked the same way, so one that was counted
    twice, or whose earlier passbook has now arrived, is corrected. Returns (entries, ids in the app they replace)."""
    by = {(s["member_id"], _start(s)): s for s in stmts}
    names = {s["member_id"]: s["establishment"] for s in stmts}
    old: dict[tuple, list[dict]] = {}
    points: dict[tuple, tuple[float, str]] = {}
    for t in held:
        text = str(t.get("notes") or "")
        m = OPENED.match(text) or CARRIED.match(text)
        if m:
            k = (m.group(2), int(m.group(1)))
            old.setdefault(k, []).append(t)
            points[k] = (float(t["amount"]) if len(m.groups()) == 2 else _n(m.group(3)), str(t["date"])[:10])
    for k, s in by.items():
        if k[1] is not None and s["opening"]:
            points[k] = (_shares(s["opening"]), s["opening"]["date"])
    opening_ids = {t["id"] for ts in old.values() for t in ts}
    book = [t for t in held if t["id"] not in opening_ids] + rows
    entries, remove = [], set()
    for (mid, year), (amount, day) in sorted(points.items(), key=lambda p: (p[0][1], p[0][0])):
        cut, mine = f"{year}-03-31", {mid, names.get(mid)} - {None}
        want: list[dict] = []

        def add(typ, amt, text):
            want.append({"date": cut, "type": typ, "amount": amt, "kind": "interest" if typ == d.CREDIT else "opening", "member_id": mid,
                         "notes": f"Carried into FY {_fy(year)} ({mid}), which opened at ₹{amount:,.2f}: {text}"})

        def missing(known, gap):
            for typ, amt in _fill(known, gap, cut):
                add(typ, amt, "interest not in the earlier passbook" if typ == d.CREDIT else "paid in, but not in the passbooks uploaded")

        last = by.get((mid, year - 1))
        if amount <= 0.5:
            pass
        elif last and last["closing"]:
            missing(_own_rows(last), amount - _shares(last["closing"]))
        else:
            # what was there before this year: a balance brought into this same year belongs to another account
            prior = [t for t in book if str(t["date"])[:10] <= cut and not (_brought(t) and f", FY {_fy(year)} (" in str(t["notes"]))]
            tags = {_account(t) or t.get("member_id") for t in prior} - {None}
            beside = sum(a for (m2, y2), (a, _) in points.items() if y2 == year and m2 != mid and {m2, names.get(m2)} & tags)
            have = _total(prior) - beside
            known = bool(prior) and (not tags or bool(tags & mine))
            alive = any((_account(t) or t.get("member_id") or mid) not in mine for t in book if str(t["date"])[:10] > cut)
            moved = not known and not alive and SAME_MONEY[0] * have <= amount <= SAME_MONEY[1] * have
            if have > 0.5 and (known or moved):
                missing(prior, amount - have)
                if amount - have < -1 and tags <= mine:
                    notes.append(f"{mid}: the app has ₹{have - amount:,.0f} more than the ₹{amount:,.0f} FY {_fy(year)} opened with. Look for a contribution entered twice")
            else:
                if have > 0.5 and (mid, year) in by:
                    notes.append(f"{mid}: counted as a separate account from the ₹{have:,.0f} the app already has. If that money was moved into it, upload the passbook for the year of the move")
                want.append({"date": day, "type": d.BUY, "amount": amount, "kind": "opening", "member_id": mid,
                             "notes": f"Opening balance, FY {_fy(year)} ({mid})"})
                if (mid, year) in by:
                    notes.append(f"{mid}: statements before FY {_fy(year)} weren't uploaded, so its ₹{amount:,.0f} opening balance counts as one contribution")
        was = old.get((mid, year), [])
        if sorted((t["type"], round(float(t["amount"]))) for t in was) == sorted((t["type"], round(t["amount"])) for t in want):
            book += want
            if (mid, year) in by:
                entries += [dict(t, duplicate=True) for t in want] if was else want
            continue
        remove |= {t["id"] for t in was}
        entries += want
        book += want
    return entries, remove


def plan(statements: list[dict], held: list[dict] = ()) -> dict:
    """Merge statements (any order, possibly several member IDs of one UAN) into ledger transactions. `held` is what the
    app already has on this EPF holding ({id, date, type, amount, notes, source}): passbooks arrive a year at a time, so
    the balance one opens with is usually money already there. `remove` lists entries the new ones replace."""
    uans = {s["uan"] for s in statements if s["uan"]}
    if len(uans) > 1:
        raise PassbookError("These passbooks belong to different UANs; import one UAN at a time")
    stmts = sorted(statements, key=lambda s: (s["opening"] or {}).get("date") or "")
    seen_years = {(s["member_id"], s["fy"]) for s in stmts}
    if len(seen_years) != len(stmts):
        raise PassbookError("The same member ID and financial year was uploaded twice")
    held, notes = [dict(t) for t in held], []
    txns, remove, emptied = _transfers(stmts, held, notes)
    for s in stmts:
        who = s["establishment"] or s["member_id"]
        for e in s["entries"]:
            if e["amount"] <= 0 or e["kind"] in ("transfer_in", "transfer_out"):
                continue
            if e["kind"] == "contribution":
                txns.append({"date": e["date"], "type": d.BUY, "amount": e["amount"], "kind": "contribution", "member_id": s["member_id"],
                             "notes": f"{e['wage_month']} contribution: employee ₹{e['employee']:,.0f} + employer ₹{e['employer']:,.0f} · {who}"})
            else:
                txns.append({"date": e["date"], "type": d.SELL, "amount": e["amount"], "kind": "withdrawal", "member_id": s["member_id"],
                             "notes": f"Withdrawal: {e['note']} · {who}"[:300]})
        i, amt = s["interest"], _shares(s["interest"])
        if amt > 0:
            txns.append({"date": i["date"], "type": d.CREDIT, "amount": amt, "kind": "interest", "member_id": s["member_id"],
                         "notes": f"Interest for FY {s['fy']}: employee ₹{i['employee']:,.0f} + employer ₹{i['employer']:,.0f} · {who}"})
    held = [t for t in held if t["id"] not in remove]
    names = {s["member_id"]: s["establishment"] for s in stmts}
    had: dict[tuple, list] = defaultdict(list)
    for t in held:
        if not _brought(t):
            had[_key(t)].append(t)
    for t in txns:      # two employers can pay in the same amount on the same day: only the same account's row is a repeat
        same = next((h for h in had[_key(t)] if MOVED.match(str(h.get("notes") or "")) or _account(h) in (None, t["member_id"], names.get(t["member_id"]))), None)
        t["duplicate"] = same is not None
        if same:
            had[_key(t)].remove(same)
    fresh = [t for t in txns if not t["duplicate"]]
    opened, replaced = _openings(stmts, held, fresh, notes)
    for t in opened:
        t.setdefault("duplicate", False)
    txns += opened
    remove |= replaced
    order = {"opening": 0, "transfer_in": 1, "contribution": 2, "interest": 3, "withdrawal": 4, "transfer_out": 5}
    txns.sort(key=lambda t: (t["date"], order[t["kind"]]))
    # Where the money stands: latest closing balance of each member ID still open
    latest = {s["member_id"]: s for s in stmts}
    closings = {m: s["closing"] for m, s in latest.items() if s["closing"] and m not in emptied}
    balance = sum(_shares(c) for c in closings.values())
    after = [t for t in held if t["id"] not in remove] + [t for t in txns if not t["duplicate"]]
    day = max((c["date"] for c in closings.values()), default=None)
    mine = {x for m in names for x in (m, names[m])}
    if day and all(c["date"] == day for c in closings.values()) and not {_account(t) for t in after} - {None} - mine:
        off = _total(after, day) - balance
        if abs(off) > 5:
            notes.append(f"After this the app will have ₹{balance + off:,.0f} where the passbook has ₹{balance:,.0f}: "
                         + ("look for an entry made twice" if off > 0 else "look for a missing entry"))
    # The pension (EPS) share of each contribution goes to a separate scheme: reported, never added to the balance
    pension = sum(e["pension"] for s in stmts for e in s["entries"] if e["kind"] == "contribution")
    return {"uan": next(iter(uans), None), "name": stmts[0]["name"] if stmts else None, "transactions": txns, "notes": notes,
            "remove": sorted(remove), "closing_balance": round(balance, 2), "pension_total": round(pension, 2),
            "statements": [{"member_id": s["member_id"], "establishment": s["establishment"], "fy": s["fy"],
                            "entries": len(s["entries"]), "check": s["check"], "closing": _shares(s["closing"])} for s in stmts]}
