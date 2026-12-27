"""The Add screen: any statement, what is due, and one typed sentence (tracker/smart.py)."""
import base64
from datetime import date, timedelta

from flask import Blueprint, g, jsonify

from .. import domain as d
from .. import prices as px
from .. import smart
from ..ledger import ValidationError
from ..security import write_required
from . import ledger_api as led
from .ledger_api import L, S, body

bp = Blueprint("smart", __name__)
LABELS = {"cas": "Mutual fund statement (CAS)", "epf": "EPF passbook", "kite": "Zerodha tradebook", "lenden": "LenDen report", "csv": "App template"}


# ── statements ──
def _call(view, payload: dict) -> dict:
    """Run one of the statement endpoints with `payload` as its body."""
    g.body = payload
    try:
        res = view()
    finally:
        g.pop("body", None)
    if isinstance(res, tuple) and res[1] >= 400:
        err = res[0].get_json()
        failed = [f"{r.get('name') or r.get('symbol')}: {r['error']}" for r in err.get("results") or [] if r.get("error")]
        raise ValidationError(err.get("error", "The statement can't be saved") + (". " + "; ".join(failed[:3]) if failed else ""))
    return (res[0] if isinstance(res, tuple) else res).get_json()


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def _preview(kind: str, files: list[dict], password: str) -> dict:
    """{raw: the endpoint's own preview, new: how many entries, lines: [what will be added], questions: [what the
    owner must decide], notes}."""
    lines, questions, notes = [], [], []
    if kind == "cas":
        raw = {"funds": [], "nps": [], "demat": [], "warnings": []}
        for f in files:
            p = _call(led.cas_preview, {"file": f["file_data"], "password": password})
            for k in raw:
                raw[k] += p.get(k) or []
            raw["period"] = p.get("period")
        for f in raw["funds"]:
            if f["new_count"]:
                lines.append({"text": f["name"], "value": _plural(f["new_count"], "new entry", "new entries"), "fresh": not f["matched_id"]})
        lines += [{"text": n["name"], "value": "NAV updated" if n["action"] == "update_nav" else "added", "fresh": n["action"] != "update_nav"} for n in raw["nps"]]
        new = sum(f["new_count"] for f in raw["funds"]) + len(raw["nps"])
        off = [h for h in raw["demat"] if h["status"] != "match"]
        notes = list(raw["warnings"]) + ([_plural(len(off), "share") + " in your demat account differ from the app: "
                                          + ", ".join(h["name"] for h in off[:4])] if off else [])
    elif kind == "epf":
        raw = _call(led.epf_preview, {"files": files})
        new = raw["new_count"]
        fresh = [t for t in raw["transactions"] if not t["duplicate"]]
        for typ, label in (("BUY", "Contributions"), ("CREDIT", "Interest credited"), ("SELL", "Withdrawals")):
            rows = [t for t in fresh if t["type"] == typ]
            if rows:
                lines.append({"text": label, "value": f"{len(rows)} · ₹{sum(t['amount'] for t in rows):,.0f}", "fresh": False})
        notes = [f"Balance in the passbook: ₹{raw['closing_balance']:,.0f}", *raw.get("notes", [])]
        notes += [f"{s['establishment']} {s['fy']}: the rows don't add up to the closing balance" for s in raw["statements"] if not s["check"]["ok"]]
    elif kind == "kite":
        raw = _call(led.tradebook_preview, {"files": files})
        new = 0
        for s in raw["stocks"]:
            n = len(s["add"]) + len(s["split"])
            new += n
            if n:
                lines.append({"text": s["name"], "value": _plural(n, "new trade"), "fresh": not s["instrument_id"]})
            for k, c in enumerate(s["corrections"]):
                questions.append({"id": f"{s['symbol']}:c:{k}", "text": f"{s['name']} on {c['date']}: you have ₹{c['app_amount']:,.0f}, Zerodha has ₹{c['kite_amount']:,.0f}",
                                  "action": "Use Zerodha's amount"})
            for k, c in enumerate(s["review"]):
                questions.append({"id": f"{s['symbol']}:r:{k}", "text": f"{s['name']}: {c['message']}", "action": "Use Zerodha's trades"})
    elif kind == "lenden":
        raw = _call(led.p2p_import_preview, {"files": files})
        new = len(raw["new_loans"]) + len(raw["repayments"]) + len(raw["status_changes"])
        for rows, label in ((raw["new_loans"], "New loans"), (raw["repayments"], "Repayments received"), (raw["status_changes"], "Loans closed or defaulted")):
            if rows:
                total = sum(float(r.get("amount") or 0) for r in rows)
                lines.append({"text": label, "value": str(len(rows)) + (f" · ₹{total:,.0f}" if total else ""), "fresh": False})
        notes = [f"{r.get('ref') or r['loan_id']}: {r['message']}" for r in raw["review"]]
    else:
        text = base64.b64decode(files[0]["file_data"].split(",")[-1]).decode("utf-8-sig", "replace")
        raw = _call(led.import_preview, {"csv": text})
        new = sum(1 for r in raw["rows"] if r["selected"])
        lines = [{"text": r["name"], "value": f"{r['type'].title()} · ₹{r['amount'] or 0:,.0f}", "fresh": r["new_instrument"]} for r in raw["rows"] if r["selected"]]
        notes = [f"Line {e['line']}: {e['error']}" for e in raw["errors"]]
    return {"raw": raw, "new": new, "lines": lines, "questions": questions, "notes": notes}


def _files() -> tuple[list[dict], str, str]:
    data = body()
    files, password = data.get("files") or [], (data.get("password") or "").strip()
    if not files:
        raise ValidationError("Choose a file")
    kinds = set()
    for f in files:
        try:
            kinds.add(smart.detect(f.get("name") or "file", led._decode(f.get("file_data")), password))
        except ValidationError:
            raise
        except ValueError as e:
            raise ValidationError(str(e))
        if password:
            f["password"] = password
    if len(kinds - {"locked"}) > 1:
        raise ValidationError("These are different kinds of statement; add one kind at a time")
    return files, password, "locked" if "locked" in kinds else kinds.pop()


@bp.post("/smart/statement")
@write_required
def read_statement():
    files, password, kind = _files()
    if kind == "locked":
        return jsonify({"locked": True, "wrong": bool(password)})
    p = _preview(kind, files, password)
    return jsonify({"kind": kind, "label": LABELS[kind], **{k: p[k] for k in ("new", "lines", "questions", "notes")}})


@bp.post("/smart/statement/save")
@write_required
def save_statement():
    """Reads the files again (nothing is kept between the two calls) and saves them; `accept` holds the ids of the
    questions the owner said yes to."""
    accept = set(body().get("accept") or [])
    files, password, kind = _files()
    if kind == "locked":
        raise ValidationError("This PDF needs its password")
    raw = _preview(kind, files, password)["raw"]
    last = max((t["id"] for t in L().load(g.scope)["transactions"]), default=0)
    if kind == "cas":
        funds = [{**f, "transactions": [t for t in f["transactions"] if not t["duplicate"]]} for f in raw["funds"] if f["new_count"]]
        out = _call(led.cas_commit, {"funds": funds, "nps": raw["nps"], "as_of": (raw.get("period") or {}).get("to")})["imported"]
    elif kind == "epf":
        out = _call(led.epf_commit, {"files": files})["imported"]
    elif kind == "kite":
        stocks = [{**{k: s[k] for k in ("symbol", "instrument_id", "new_instrument", "add", "split")},
                   "corrections": [c for k, c in enumerate(s["corrections"]) if f"{s['symbol']}:c:{k}" in accept],
                   "review": [c for k, c in enumerate(s["review"]) if f"{s['symbol']}:r:{k}" in accept]} for s in raw["stocks"]]
        r = _call(led.tradebook_commit, {"stocks": [s for s in stocks if s["add"] or s["split"] or s["corrections"] or s["review"]]})
        failed = [f"{x['symbol']}: {x['error']}" for x in r["results"] if not x["ok"]]
        if failed and not r["added"] + r["corrected"]:
            raise ValidationError("; ".join(failed[:3]))
        return jsonify({"saved": r["added"] + r["corrected"], "problems": failed})
    elif kind == "lenden":
        r = _call(led.p2p_import_commit, {k: raw[k] for k in ("new_loans", "repayments", "status_changes", "details")})
        return jsonify({"saved": r["loans_added"] + r["repayments"] + r["status_updated"], "problems": [f"{e['loan_id']}: {e['error']}" for e in r["errors"]]})
    else:
        out = _call(led.import_commit, {"rows": [r for r in raw["rows"] if r["selected"]]})["imported"]
    return jsonify({"saved": out, "replaced": _replace_expected(last), "problems": []})


def _replace_expected(last_id: int) -> int:
    """Remove entries confirmed from the expected list that the statement just imported now covers."""
    data = L().load(g.scope)
    classes = {i["id"]: i["asset_class"] for i in data["instruments"]}
    real = [t for t in data["transactions"] if t["id"] > last_id]
    drop = []
    for t in (t for t in data["transactions"] if t["source"] == smart.SOURCE and t["id"] <= last_id):
        hit = next((r for r in real if r["instrument_id"] == t["instrument_id"]
                    and smart.replaces(r, {**t, "asset_class": classes[t["instrument_id"]]})), None)
        if hit:
            real.remove(hit)
            drop.append(t["id"])
    if drop:
        L().bulk_add(g.owner, [], remove_txns=drop)
    return len(drop)


# ── due this month ──
def _skipped() -> set[str]:
    return set(S().settings().get("expectedSkipped") or [])


def _expected() -> list[dict]:
    port, data = S().portfolio(g.scope, S().settings())
    return smart.expected(data["instruments"], data["transactions"], L().sips(g.scope), port["positions"], date.today(), _skipped())


def _units(inst: dict, e: dict) -> dict:
    """A fund purchase needs units: the amount less stamp duty at the first NAV on or after its day."""
    if inst["asset_class"] not in (d.MUTUAL_FUND, d.NPS) or e["type"] not in (d.BUY, d.SELL) or e.get("quantity"):
        return e
    navs = []
    if inst.get("symbol"):
        day = date.fromisoformat(e["date"])
        hist = px.history_fast(L().db, [inst["symbol"]], day - timedelta(days=5)).get(inst["symbol"], [])
        navs = [(x, v) for x, v in hist if e["date"] <= x <= (day + timedelta(days=6)).isoformat() and v]
    if not navs:
        return {**e, "wait": "Waiting for the NAV of this day" if inst.get("symbol") else "Enter the units"}
    day, nav = navs[0]
    duty = 1 - smart.STAMP_DUTY if e["type"] == d.BUY and inst["asset_class"] == d.MUTUAL_FUND else 1
    return {**e, "date": day, "quantity": round(e["amount"] * duty / nav, 3), "nav": nav}


@bp.get("/smart/expected")
def list_expected():
    insts = {i["id"]: i for i in L().load(g.scope)["instruments"]}
    rows = []
    for e in _expected():
        entry = _units(insts[e["instrument_id"]], e["entry"]) if e["due"] else e["entry"]
        rows.append({**{k: v for k, v in e.items() if k != "entry"}, "wait": entry.get("wait"), "quantity": entry.get("quantity")})
    return jsonify({"due": [r for r in rows if r["due"]], "coming": [r for r in rows if not r["due"]]})


@bp.post("/smart/expected/confirm")
@write_required
def confirm_expected():
    """{ids, amounts?: {id: what it really was}}: save those entries. Worked out again here, never taken from the page."""
    data = body()
    ids, amounts = set(data.get("ids") or []), data.get("amounts") or {}
    insts = {i["id"]: i for i in L().load(g.scope)["instruments"]}
    entries, waiting = [], []
    for e in _expected():
        if e["id"] not in ids or not e["due"]:
            continue
        inst, entry = insts[e["instrument_id"]], dict(e["entry"])
        if amounts.get(e["id"]) not in (None, ""):
            entry["amount"] = led._num(amounts[e["id"]])
            if entry["type"] == d.REPAYMENT:
                entry["principal"] = min(entry["principal"], entry["amount"])
        entry = _units(inst, entry)
        if entry.get("wait"):
            waiting.append(e["name"])
            continue
        entry.pop("nav", None)
        entries.append({"instrument": inst, "txn": entry, "source": smart.SOURCE})
        if e["kind"] == "maturity":
            entries[-1]["close"] = inst["id"]
    L().bulk_add(g.owner, entries, status_updates=[(e["close"], "closed") for e in entries if e.get("close")])
    return jsonify({"saved": len(entries), "waiting": waiting})


@bp.post("/smart/expected/skip")
@write_required
def skip_expected():
    """This one didn't happen: don't ask again."""
    ids = [str(x) for x in body().get("ids") or []]
    recent = (date.today() - timedelta(days=120)).isoformat()
    keep = [x for x in _skipped() if x.rsplit(":", 1)[-1] >= recent]
    L().set_setting(g.email, g.role, "expectedSkipped", sorted(set(keep) | set(ids)))
    return jsonify({"skipped": len(ids)})


# ── typed entry ──
@bp.post("/smart/parse")
@write_required
def parse_text():
    text = str(body().get("text") or "")[:300]
    if not text.strip():
        raise ValidationError('Type what happened, like "bought 10 Infosys at 1500"')
    out = smart.parse(text, [i for i in L().load(g.scope)["instruments"] if i["owner"] == g.owner], date.today())
    inst = L().instrument(out["instrument_id"], g.scope) if out["instrument_id"] else None
    if inst and out["amount"] and not out["missing"]:
        out.update({k: v for k, v in _units(inst, {k: out[k] for k in ("type", "date", "amount", "quantity")}).items() if k in ("quantity", "date", "wait")})
        if out.get("wait"):
            out["missing"].append("quantity")
    if not inst and out["name"] and out.get("asset_class") is None:
        out["suggestions"] = px.search_symbols(out["name"])[:5]
    return jsonify(out)


# ── one entry ──
@bp.post("/smart/entry")
@write_required
def save_entry():
    """One entry for a holding you have (`instrument_id`) or a new one (`instrument`: name, asset_class, …). A new
    holding and its first entry are saved together or not at all; a fund's units come from the day's NAV when left out."""
    data = body()
    txn = {k: data.get(k) for k in ("type", "date", "quantity", "amount", "amount_fc", "principal", "fees", "notes", "kind")}
    txn["type"] = str(txn["type"] or d.BUY).upper()
    inst, new = None, None
    if data.get("instrument_id"):
        inst = L().instrument(int(data["instrument_id"]), g.scope)
    else:
        spec = data.get("instrument") or {}
        name, ac = str(spec.get("name") or "").strip(), spec.get("asset_class")
        if not name or ac not in d.TRADABLE + (d.EPF, d.NPS):
            raise ValidationError("Choose a holding, or give the new one's name and type")
        if ac == d.EQUITY:       # the ticker says which market it is, whatever was picked first
            spec = {**spec, "market": px.market_of(spec.get("symbol")) or spec.get("market") or ("USA" if txn["amount_fc"] else "India")}
        same = [i for i in L().load(g.scope)["instruments"] if i["owner"] == g.owner and i["asset_class"] == ac
                and (i["name"].lower() == name.lower() or (spec.get("symbol") and i.get("symbol") == spec["symbol"]))]
        inst = same[0] if same else None
        new = None if inst else {k: spec.get(k) for k in ("market", "category", "symbol", "tax_class") if spec.get(k)} | {"name": name, "asset_class": ac}
    if inst and inst["asset_class"] == d.P2P and txn["type"] == d.REPAYMENT and txn["principal"] in (None, ""):
        txn.pop("principal")
    txn["date"] = str(txn["date"] or date.today().isoformat())[:10]
    try:
        date.fromisoformat(txn["date"])
    except ValueError:
        raise ValidationError("Enter the date")
    kind = inst or new
    if kind["asset_class"] in (d.MUTUAL_FUND, d.NPS) and txn["type"] in (d.BUY, d.SELL) and txn["quantity"] in (None, "", 0):
        txn["amount"] = led._num(txn["amount"])
        if not txn["amount"]:
            raise ValidationError("Enter the amount")
        txn = _units(kind, {**txn, "quantity": None})
        if txn.pop("wait", None):
            raise ValidationError("The NAV for that day isn't out yet; enter the units, or add it in a day or two" if kind.get("symbol")
                                  else "Enter the units too; without a ticker the app can't look up the NAV")
        txn.pop("nav", None)
    if inst:
        return jsonify(L().add_transaction(g.owner, g.scope, inst["id"], txn)), 201
    L().bulk_add(g.owner, [{"instrument": None, "new_instrument": new, "txn": txn, "source": "manual"}])
    return jsonify({"saved": 1}), 201
