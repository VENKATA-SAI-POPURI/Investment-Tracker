import base64
import re
from collections import defaultdict
from datetime import date

from flask import Blueprint, current_app, g, jsonify, request

from .. import domain as d
from .. import prices as px
from .. import smart
from ..analytics.portfolio import EPF_DEFAULT_RATE, run_fifo
from ..importers import cas_import, csv_import, epf_passbook, lenden, tradebook
from ..ledger import TXN_FIELDS, ValidationError, _clean, _num
from ..migrations import now_iso
from ..security import write_required

bp = Blueprint("ledger", __name__)


def L():
    return current_app.extensions["ledger"]


def S():
    return current_app.extensions["services"]


def body() -> dict:
    if "body" in g:          # another endpoint is calling this one with its own body (smart_api)
        return g.body
    return request.get_json(silent=True) or {}


# ── instruments ──

@bp.get("/instruments")
def list_instruments():
    rows = L().load(g.scope)["instruments"]
    ac = request.args.get("asset_class")
    return jsonify([r for r in rows if not ac or r["asset_class"] == ac])


@bp.post("/instruments")
@write_required
def create_instrument():
    return jsonify(L().create_instrument(g.owner, body())), 201


@bp.put("/instruments/<int:iid>")
@write_required
def update_instrument(iid):
    return jsonify(L().update_instrument(iid, g.scope, body()))


@bp.delete("/instruments/<int:iid>")
@write_required
def delete_instrument(iid):
    L().delete_instrument(iid, g.scope)
    return jsonify({"message": "Deleted with all its transactions"})


# ── transactions ──

@bp.get("/transactions")
def list_transactions():
    """The transaction list. With ?page= it is one page (Ledger.transactions_page: rows, total, page, size, pages,
    sums, months; also takes size, q and sort); without it, the unchanged full list, newest first. Both take the
    asset_class, instrument_id, type, from and to filters. A bad page, size or sort is a 400."""
    a = request.args
    filters = {k: a.get(k) for k in ("asset_class", "instrument_id", "type", "from", "to")}
    if "page" in a:
        return jsonify(L().transactions_page(g.scope, a.get("page") or None, a.get("size") or None, a.get("q"),
                                             a.get("sort") or "-date", filters=filters))
    return jsonify(L().transaction_rows(g.scope, filters))


@bp.post("/transactions")
@write_required
def add_transaction():
    data = body()
    iid = data.get("instrument_id")
    if not iid:
        spec = data.get("instrument") or {}
        if not spec.get("name") or spec.get("asset_class") not in d.TRADABLE + (d.CASH, d.EPF, d.NPS):
            raise ValidationError("Choose an existing holding or give the new holding's name and type")
        iid = L().find_or_create_instrument(g.owner, spec["asset_class"], spec["name"], spec)["id"]
    return jsonify(L().add_transaction(g.owner, g.scope, int(iid), data)), 201


@bp.put("/transactions/<int:tid>")
@write_required
def update_transaction(tid):
    return jsonify(L().update_transaction(tid, g.scope, body()))


@bp.delete("/transactions/<int:tid>")
@write_required
def delete_transaction(tid):
    link = L().transaction(tid, g.scope).get("link")
    if link and g.role == "user" and L().db.one("SELECT 1 AS x FROM transactions WHERE link = ? AND owner != ?", (link, g.scope)):
        raise ValidationError("This moved between two people, so undoing it changes both. Ask an admin")
    L().delete_transaction(tid, g.scope)
    return jsonify({"message": "Transaction deleted"})


@bp.post("/transactions/import/preview")
@write_required
def import_preview():
    text = body().get("csv") or ""
    try:
        parsed = csv_import.parse(text)
    except ValueError as e:
        raise ValidationError(str(e))
    data = L().load(g.scope)
    existing = {(i["asset_class"], i["name"].lower()): i for i in data["instruments"]}
    seen = {(t["instrument_id"], t["date"], t["type"], round(t["quantity"] or 0, 4), round(t["amount"] or 0, 2))
            for t in data["transactions"]}
    for r in parsed["rows"]:
        inst = existing.get((r["asset_class"], r["name"].lower()))
        r["instrument_id"] = inst["id"] if inst else None
        r["new_instrument"] = inst is None
        r["duplicate"] = bool(inst) and (inst["id"], r["date"], r["type"], round(r["quantity"] or 0, 4),
                                         round(r["amount"] or 0, 2)) in seen
        r["selected"] = not r["duplicate"]
    return jsonify(parsed)


def _nothing_imported(results: list[dict]):
    """The all-or-nothing refusal (K5): 400, nothing written, every row's outcome so the user can fix the file."""
    bad = sum(1 for r in results if not r["ok"])
    return jsonify({"error": f"Nothing was imported: {bad} row(s) need fixing", "results": results}), 400


def _fifo_rows(txns: list[dict], start_id: int = 10**9) -> list[dict]:
    """Planned transactions in the shape run_fifo reads, with ids after every stored one."""
    return [{"id": start_id + n, "date": t["date"], "type": t["type"], "quantity": t.get("quantity"),
             "amount": t.get("amount"), "amount_fc": t.get("amount_fc")} for n, t in enumerate(txns)]


def _first_overdrawn_sale(iid: int, existing: list[dict], planned: list[dict]) -> int | None:
    """Index (into `planned`) of the first new sale that leaves units sold without a matching buy, or None.
    Existing data that is already short does not block an import that makes it no worse."""
    base = run_fifo(iid, existing)[2]
    fifo = _fifo_rows(planned)
    if run_fifo(iid, existing + fifo)[2] <= base + 1e-6:
        return None
    order = sorted(range(len(planned)), key=lambda n: (planned[n]["date"], 0 if planned[n]["type"] == d.BUY else 1, n))
    for k in range(1, len(order) + 1):
        if run_fifo(iid, existing + [fifo[n] for n in order[:k]])[2] > base + 1e-6:
            return order[k - 1]
    return order[-1]


CSV_INSTRUMENT_FIELDS = ("symbol", "market", "sector", "market_cap", "category")


@bp.post("/transactions/import/commit")
@write_required
def import_commit():
    """Commit reviewed CSV rows all-or-nothing (K5): resolve each row to a holding (existing, or one planned new
    holding per class and name), validate every row, check each holding's end state with FIFO, then write
    everything in one bulk_add. Any failure writes nothing: 400 {error, results}."""
    rows = sorted(body().get("rows") or [], key=lambda r: (str(r.get("date") or ""), 0 if r.get("type") == d.BUY else 1))
    data = L().load(g.scope)
    existing = {(i["asset_class"], i["name"].strip().lower()): i for i in data["instruments"] if i["owner"] == g.owner}
    stored = defaultdict(list)
    for t in data["transactions"]:
        stored[t["instrument_id"]].append(t)
    groups: dict[tuple, dict] = {}  # (asset_class, lower name) -> {instrument | new_instrument, txns, rows}
    results = []
    for n, r in enumerate(rows):
        res = {"name": r.get("name"), "date": r.get("date"), "ok": True}
        results.append(res)
        try:
            ac, name = r.get("asset_class"), str(r.get("name") or "").strip()
            if ac not in d.ASSET_CLASSES:
                raise ValidationError("asset_class must be one of " + ", ".join(d.ASSET_CLASSES))
            if not name:
                raise ValidationError("name is required")
            key = (ac, name.lower())
            grp = groups.get(key)
            if grp is None:
                inst = existing.get(key)
                spec = {k: r.get(k) for k in CSV_INSTRUMENT_FIELDS if r.get(k) not in (None, "")}
                grp = groups[key] = {"instrument": inst, "new_instrument": None if inst else {**spec, "asset_class": ac, "name": name},
                                     "txns": [], "rows": []}
            inst = grp["instrument"] or {**grp["new_instrument"], "id": -1, "owner": g.owner}
            t = _clean(r, TXN_FIELDS)
            t["type"] = str(t.get("type") or "").upper()
            if t["type"] == d.REPAYMENT and t.get("principal") is None and r.get("interest") not in (None, ""):
                t["principal"] = (t.get("amount") or 0) - _num(r["interest"])
            L()._validate_txn(inst, t, check_holdings=False)
            grp["txns"].append(t)
            grp["rows"].append(n)
        except (ValidationError, KeyError, TypeError) as e:
            res.update(ok=False, error=str(e))
    for grp in groups.values():
        if not grp["txns"]:
            continue
        iid = grp["instrument"]["id"] if grp["instrument"] else -1
        bad = _first_overdrawn_sale(iid, stored.get(iid, []) if grp["instrument"] else [], grp["txns"])
        if bad is not None:
            t = grp["txns"][bad]
            results[grp["rows"][bad]].update(ok=False, error=f"selling {t.get('quantity') or 0:g} units here leaves more units "
                                                                  "sold than bought; add the missing buy first")
    if any(not r["ok"] for r in results):
        return _nothing_imported(results)
    entries = [{**({"instrument": grp["instrument"]} if grp["instrument"] else {"new_instrument": grp["new_instrument"]}),
                "txns": grp["txns"], "source": "import:csv"} for grp in groups.values() if grp["txns"]]
    before = (L().db.one("SELECT MAX(id) AS m FROM transactions") or {}).get("m") or 0
    L().bulk_add(g.owner, entries, check_holdings=False)
    # Transaction ids come back in statement order (entries, then their txns); report them when that is unambiguous
    order = [n for grp in groups.values() for n in grp["rows"]]
    ids = [x["id"] for x in L().db.query("SELECT id FROM transactions WHERE id > ? AND owner = ? AND source = 'import:csv' "
                                         "ORDER BY id", (before, g.owner))]
    if len(ids) == len(order):
        for n, tid in zip(order, ids):
            results[n]["id"] = tid
    return jsonify({"results": results, "imported": len(results)})


# ── broker tradebook (Zerodha Kite / Console) ──

@bp.post("/import/tradebook/preview")
@write_required
def tradebook_preview():
    files = body().get("files") or []
    if not files:
        raise ValidationError("No file uploaded")
    books = []
    for f in files:
        name = f.get("name") or "tradebook"
        try:
            books.append(tradebook.parse(_decode(f.get("file_data")), name))
        except ValidationError:
            raise
        except ValueError as e:
            raise ValidationError(f"{name}: {e}")
        except Exception as e:  # noqa: BLE001
            raise ValidationError(f"{name}: could not read the file ({e})")
    data = L().load(g.scope)
    return jsonify(tradebook.reconcile(books, data["instruments"], data["transactions"]))


def _kite_txn(r: dict, kind: str) -> dict:
    fills = int(r.get("fills") or 1)
    where = ", ".join(r.get("exchanges") or []) or "NSE"
    return {"type": r["type"], "date": r["date"], "quantity": float(r["quantity"]), "amount": round(float(r["amount"]), 2),
            "notes": f"Kite tradebook · {fills} fill{'s' if fills > 1 else ''} on {where}" + (f" · {kind}" if kind else "")}


@bp.post("/import/tradebook/commit")
@write_required
def tradebook_commit():
    data = L().load(g.scope)
    insts = {i["id"]: i for i in data["instruments"]}
    by_inst = defaultdict(list)
    for t in data["transactions"]:
        by_inst[t["instrument_id"]].append(t)
    entries, removals, updates, results = [], [], [], []
    for s in body().get("stocks") or []:
        sym = s.get("symbol") or "?"
        inst = insts.get(int(s.get("instrument_id") or 0))
        spec = s.get("new_instrument")
        if not inst and not spec:
            results.append({"symbol": sym, "ok": False, "error": "holding not found"})
            continue
        own = {t["id"]: t for t in by_inst.get(inst["id"], [])} if inst else {}
        drop = [int(x["id"]) for blk in (s.get("split") or []) + (s.get("review") or []) for x in blk.get("remove") or []]
        adds = [_kite_txn(r, "") for r in s.get("add") or []]
        adds += [_kite_txn(r, "replaces a combined entry") for blk in s.get("split") or [] for r in blk.get("add") or []]
        adds += [_kite_txn(r, "replaces differing entries") for blk in s.get("review") or [] for r in blk.get("add") or []]
        fixes = [(int(c["txn_id"]), round(float(c["kite_amount"]), 2)) for c in s.get("corrections") or []]
        if any(tid not in own for tid in drop + [tid for tid, _ in fixes]):
            results.append({"symbol": sym, "ok": False, "error": "the app's entries changed since the preview; read the file again"})
            continue
        # The end state must hold together: never more units sold than held on any day
        after = [({**t, "amount": dict(fixes).get(t["id"], t["amount"])}) for t in own.values() if t["id"] not in drop]
        after += [{**t, "id": 10**9 + n, "amount_fc": None} for n, t in enumerate(adds)]
        _, _, unmatched = run_fifo(inst["id"] if inst else -1, after)
        if unmatched > 1e-6:
            results.append({"symbol": sym, "ok": False, "error": f"would leave {unmatched:g} units sold without a matching buy"})
            continue
        if adds:
            if inst:
                entries.append({"instrument": inst, "txns": adds, "source": "import:kite"})
            else:
                entries.append({"new_instrument": {**spec, "ref": f"kite:{sym}", "price_source": "yahoo"},
                                "txns": adds, "source": "import:kite"})
        removals += drop
        updates += [(tid, {"amount": amt}) for tid, amt in fixes]
        results.append({"symbol": sym, "ok": True, "added": len(adds), "removed": len(drop), "corrected": len(fixes)})
    L().bulk_add(g.owner, entries, check_holdings=False, remove_txns=removals, txn_updates=updates)
    ok = [r for r in results if r["ok"]]
    return jsonify({"results": results, "added": sum(r["added"] for r in ok), "removed": sum(r["removed"] for r in ok),
                    "corrected": sum(r["corrected"] for r in ok)})


# ── EPF passbook import ──

def _epf_account(insts: list[dict], uan: str | None) -> dict | None:
    """The EPF holding for this UAN, or the only EPF holding when it has no UAN yet. A PPF account is never it."""
    epf = [i for i in insts if i["asset_class"] == d.EPF and (i.get("category") or "").lower() != d.CAT_PPF]
    return next((i for i in epf if uan and i.get("ref2") == uan), None) or (epf[0] if len(epf) == 1 and not epf[0].get("ref2") else None)


def _epf_plan() -> tuple[dict, dict | None]:
    files = body().get("files") or []
    if not files:
        raise ValidationError("No file uploaded")
    statements = []
    for f in files:
        name = f.get("name") or "passbook.pdf"
        try:
            statements.append(epf_passbook.parse(epf_passbook.pdf_text(_decode(f.get("file_data")), f.get("password"))))
        except ValidationError:
            raise
        except ValueError as e:
            raise ValidationError(f"{name}: {e}")
        except Exception as e:  # noqa: BLE001
            raise ValidationError(f"{name}: could not read the PDF ({e})")
    data = L().load(g.scope)
    uan = next((s["uan"] for s in statements if s["uan"]), None)
    inst = _epf_account(data["instruments"], uan)
    held = [t for t in data["transactions"] if inst and t["instrument_id"] == inst["id"]]
    # months confirmed from the reminders give way to the real entry
    guesses = smart.covered_guesses([dict(t, asset_class=d.EPF) for t in held],
                                    [dict(e, type=d.BUY) for s in statements for e in s["entries"] if e["kind"] == "contribution"])
    try:
        plan = epf_passbook.plan(statements, [t for t in held if t["id"] not in guesses])
    except ValueError as e:
        raise ValidationError(str(e))
    gone = {t["id"]: t for t in held}
    plan["remove"] = sorted({*plan["remove"], *guesses})
    plan["removed"] = [{k: gone[i].get(k) for k in ("id", "date", "type", "amount", "notes", "source")} for i in plan["remove"]]
    return plan, inst


@bp.post("/import/epf/preview")
@write_required
def epf_preview():
    plan, inst = _epf_plan()
    plan["account"] = {"id": inst["id"], "name": inst["name"]} if inst else None
    plan["new_count"] = sum(1 for t in plan["transactions"] if not t["duplicate"])
    return jsonify(plan)


@bp.post("/import/epf/commit")
@write_required
def epf_commit():
    plan, inst = _epf_plan()  # re-read the files rather than trust amounts sent back
    fresh = [t for t in plan["transactions"] if not t["duplicate"]]
    txns = [{"type": t["type"], "date": t["date"], "amount": t["amount"], "notes": t["notes"]} for t in fresh]
    if txns or plan["remove"]:
        if inst:
            entry = {"instrument": inst, "txns": txns, "source": "import:epf"}
        else:
            entry = {"new_instrument": {"asset_class": d.EPF, "name": "EPF", "platform": "EPFO", "rate": EPF_DEFAULT_RATE,
                                        "ref": f"epf:{plan['uan'] or 'account'}", "ref2": plan["uan"],
                                        "notes": f"UAN {plan['uan']}" if plan["uan"] else None},
                     "txns": txns, "source": "import:epf"}
        L().bulk_add(g.owner, [entry] if txns else [], check_holdings=False, remove_txns=plan["remove"])
    return jsonify({"imported": len(txns), "skipped": len(plan["transactions"]) - len(txns), "replaced": len(plan["remove"]),
                    "balance": plan["closing_balance"]})


# ── CAS (consolidated account statement) import ──

def _cas_key(t: dict) -> tuple:
    return (str(t["date"])[:10], t["type"], round(float(t.get("quantity") or 0), 3))


def _match_fund(f: dict, funds: list[dict]) -> dict | None:
    if f.get("amfi"):
        hit = next((i for i in funds if (i.get("symbol") or "").upper() == f"AMFI:{f['amfi']}"), None)
        if hit:
            return hit
    n = cas_import.norm_name(f["name"])
    return next((i for i in funds if cas_import.norm_name(i["name"]) == n), None)


@bp.post("/import/cas/preview")
@write_required
def cas_preview():
    data = body()
    try:
        pdf = base64.b64decode((data.get("file") or "").split(",")[-1])
        parsed = cas_import.parse(pdf, (data.get("password") or "").strip())
    except cas_import.CasError as e:
        raise ValidationError(str(e))
    ledger = L().load(g.scope)
    by_inst = defaultdict(list)
    for t in ledger["transactions"]:
        by_inst[t["instrument_id"]].append(t)
    funds = [i for i in ledger["instruments"] if i["asset_class"] == d.MUTUAL_FUND]
    for f in parsed["funds"]:
        inst = _match_fund(f, funds)
        have = {_cas_key(t) for t in by_inst.get(inst["id"], [])} if inst else set()
        for t in f["transactions"]:
            t["duplicate"] = _cas_key(t) in have
        f["matched_id"], f["matched_name"] = (inst["id"], inst["name"]) if inst else (None, None)
        f["new_count"] = sum(1 for t in f["transactions"] if not t["duplicate"])
        f["duplicate_count"] = len(f["transactions"]) - f["new_count"]
        f["selected"] = f["new_count"] > 0
    nps = [i for i in ledger["instruments"] if i["asset_class"] == d.NPS]
    for n in parsed["nps"]:
        hit = next((i for i in nps if cas_import.norm_name(i["name"]) == cas_import.norm_name(n["name"])), None)
        n["matched_id"], n["action"] = (hit["id"], "update_nav") if hit else (None, "create")
        n["selected"] = True
    port, _ = S().portfolio(g.scope, S().settings())
    held = [p for p in port["positions"] if p["asset_class"] in d.UNITISED and p.get("is_open")]
    for h in parsed["demat"]:
        sym = (h.get("symbol") or "").upper()
        hit = next((p for p in held if sym and (p.get("symbol") or "").upper().split(".")[0] == sym), None) or             next((p for p in held if cas_import.norm_name(p["name"]) == cas_import.norm_name(h["name"] or "")), None)
        h["app_units"] = hit["quantity"] if hit else None
        h["app_name"] = hit["name"] if hit else None
        h["status"] = "missing" if not hit else ("match" if abs((hit["quantity"] or 0) - h["units"]) < 1e-3 else "differs")
    return jsonify(parsed)


@bp.post("/import/cas/commit")
@write_required
def cas_commit():
    """Commit a reviewed CAS all-or-nothing (K5): every fund's new transactions, NPS NAV updates and new NPS
    schemes (with their opening balance) are checked first and then written in one bulk_add. Any failure
    writes nothing: 400 {error, results}. Success: {imported, results}."""
    data = body()
    ledger = L().load(g.scope)
    mine = {(i["asset_class"], i["name"].strip().lower()): i for i in ledger["instruments"] if i["owner"] == g.owner}
    stored = defaultdict(list)
    for t in ledger["transactions"]:
        stored[t["instrument_id"]].append(t)
    plans: dict[tuple, dict] = {}  # one per holding: {instrument | new_instrument, txns}
    field_updates, results = [], []
    for f in data.get("funds") or []:
        try:
            name = str(f.get("name") or "").strip()
            if not name:
                raise ValidationError("fund name is missing")
            if f.get("matched_id"):
                inst = L().instrument(int(f["matched_id"]), g.scope)
            else:
                inst = mine.get((d.MUTUAL_FUND, name.lower()))
            key = ("id", inst["id"]) if inst else (d.MUTUAL_FUND, name.lower())
            plan = plans.get(key)
            if plan is None:
                spec = {"symbol": f"AMFI:{f['amfi']}" if f.get("amfi") else None, "category": f.get("category"),
                        "platform": f.get("amc"), "notes": f"Folio {f.get('folio')}" if f.get("folio") else None}
                plan = {"instrument": inst, "txns": [],
                        "new_instrument": None if inst else {**{k: v for k, v in spec.items() if v},
                                                             "asset_class": d.MUTUAL_FUND, "name": name}}
            existing = stored.get(inst["id"], []) if inst else []
            have = {_cas_key(t) for t in existing + plan["txns"]}
            new = []
            for raw in f.get("transactions") or []:
                if _cas_key(raw) in have:
                    continue
                t = _clean({k: raw.get(k) for k in ("date", "type", "quantity", "amount", "notes")}, TXN_FIELDS)
                t["type"] = str(t.get("type") or "").upper()
                L()._validate_txn(inst or {**plan["new_instrument"], "id": -1, "owner": g.owner}, t, check_holdings=False)
                new.append(t)
                have.add(_cas_key(t))
            if new:
                # units must never go negative, counting what this import already plans for the same holding
                unmatched = run_fifo(inst["id"] if inst else -1, existing + _fifo_rows(plan["txns"] + new))[2]
                if unmatched > 1e-6:
                    raise ValidationError(f"redemptions exceed purchases by {unmatched:g} units; import the full-history (detailed) CAS")
                plan["txns"] += new
                plans[key] = plan
            results.append({"name": name, "ok": True, "imported": len(new)})
        except (ValidationError, KeyError, LookupError, TypeError, ValueError) as e:
            results.append({"name": f.get("name"), "ok": False, "error": str(e)})
    new_nps = []
    for n in data.get("nps") or []:
        try:
            name = str(n.get("name") or "").strip()
            if not name:
                raise ValidationError("scheme name is missing")
            nav = _num(n.get("nav"))
            if n.get("matched_id"):
                inst = L().instrument(int(n["matched_id"]), g.scope)
                if nav is None:
                    results.append({"name": name, "ok": True, "imported": 0})
                    continue
                fields = {"last_price": nav}
                if not inst.get("symbol"):  # a NAV typed in from the statement, as update_instrument stamps it
                    fields.update(price_source="manual", last_price_at=now_iso())
                field_updates.append((inst["id"], fields))
                results.append({"name": name, "ok": True, "imported": 0, "updated": "NAV"})
                continue
            spec = {"asset_class": d.NPS, "name": name, "platform": n.get("fund_manager"), "ref": n.get("pran"),
                    "category": n.get("tier")}
            if nav:
                spec.update(last_price=nav, price_source="manual", last_price_at=now_iso())
            txns = []
            if n.get("units"):
                t = _clean({"date": data.get("as_of") or date.today().isoformat(), "type": d.BUY, "quantity": n["units"],
                            "amount": n.get("value") or 0,
                            "notes": "Opening balance from NSDL CAS at market value; replace with your contributions for accurate returns"},
                           TXN_FIELDS)
                L()._validate_txn({**spec, "id": -1, "owner": g.owner}, t, check_holdings=False)
                txns.append(t)
            new_nps.append({"new_instrument": spec, "txns": txns, "source": "import:cas"})
            results.append({"name": name, "ok": True, "imported": 1})
        except (ValidationError, KeyError, LookupError, TypeError, ValueError) as e:
            results.append({"name": n.get("name"), "ok": False, "error": str(e)})
    if any(not r["ok"] for r in results):
        return _nothing_imported(results)
    entries = [{**({"instrument": p["instrument"]} if p["instrument"] else {"new_instrument": p["new_instrument"]}),
                "txns": p["txns"], "source": "import:cas"} for p in plans.values()]
    # Each new NPS scheme is inserted straight before its opening BUY, so a PRAN shared by Tier I and Tier II
    # still resolves to the right scheme (bulk_add looks a ref up newest first)
    L().bulk_add(g.owner, entries + new_nps, check_holdings=False, field_updates=field_updates)
    return jsonify({"results": results, "imported": sum(r.get("imported", 0) for r in results if r["ok"])})


# ── cash movements (capital flows & P2P escrow) ──

@bp.get("/cash")
def list_cash():
    rows = L().load(g.scope)["cash_movements"]
    acct = request.args.get("account")
    return jsonify(sorted([r for r in rows if not acct or r["account"] == acct], key=lambda r: (r["date"], r["id"]), reverse=True))


@bp.post("/cash")
@write_required
def add_cash():
    return jsonify(L().add_cash(g.owner, body())), 201


@bp.put("/cash/<int:cid>")
@write_required
def update_cash(cid):
    return jsonify(L().update_cash(cid, g.scope, body()))


@bp.delete("/cash/<int:cid>")
@write_required
def delete_cash(cid):
    L().delete_cash(cid, g.scope)
    return jsonify({"message": "Deleted"})


# ── P2P ──

def _next_lending_number(instruments) -> int:
    nums = [int(m.group(1)) for i in instruments if i["asset_class"] == d.P2P
            for m in [re.match(r"P2P-(\d+)", i.get("ref") or "")] if m]
    return max(nums, default=0)


@bp.post("/p2p/loans")
@write_required
def add_loan():
    data = body()
    insts = L().load(g.scope)["instruments"]
    ref = (data.get("ref") or "").strip() or f"P2P-{str(_next_lending_number(insts) + 1).zfill(3)}"
    loan_id = (data.get("ref2") or "").strip().upper() or None
    if loan_id and any(i.get("ref2") == loan_id and i["asset_class"] == d.P2P for i in insts):
        raise ValidationError(f"Loan {loan_id} already exists")
    maturity = data.get("maturity_date") or lenden.maturity_from(data.get("date"), int(float(data.get("tenure_months") or 0)))
    inst = L().create_instrument(g.owner, {
        "asset_class": d.P2P, "name": data.get("name") or loan_id or ref, "platform": data.get("platform") or "LenDen",
        "ref": ref, "ref2": loan_id, "rate": data.get("rate"), "tenure_months": data.get("tenure_months"),
        "maturity_date": maturity, "status": data.get("status") or "active", "notes": data.get("notes"),
        "tax_class": d.TAX_INCOME})
    try:
        L().add_transaction(g.owner, g.scope, inst["id"], {"type": d.BUY, "date": data.get("date"), "amount": data.get("amount")})
    except ValidationError:
        L().delete_instrument(inst["id"], g.scope)
        raise
    return jsonify(inst), 201


def _decode(raw) -> bytes:
    if not raw:
        raise ValidationError("No file uploaded")
    try:
        return base64.b64decode(raw)
    except (ValueError, TypeError):
        raise ValidationError("Invalid file data")


def _lenden_reports() -> list[dict]:
    payload = body()
    files = payload.get("files") or [{"name": payload.get("name"), "file_data": payload.get("file_data")}]
    reports = []
    for f in files:
        name = f.get("name") or "file"
        try:
            reports.append({**lenden.parse(_decode(f.get("file_data"))), "name": name})
        except ValidationError:
            raise
        except ValueError as e:
            raise ValidationError(f"{name}: {e}")
        except Exception as e:  # noqa: BLE001
            raise ValidationError(f"{name}: could not read the Excel file ({e})")
    return reports


def _p2p_state(scope):
    """LOAN_ID -> instrument, and per-instrument totals of what is already recorded. EMIs the owner only confirmed as
    expected don't count: the report has the real figures and replaces them."""
    data = L().load(scope)
    loans = {(i.get("ref2") or "").upper(): i for i in data["instruments"] if i["asset_class"] == d.P2P and i.get("ref2")}
    ids = {i["id"] for i in loans.values()}
    posted = defaultdict(lambda: {"amount": 0.0, "principal": 0.0, "fees": 0.0, "lent": 0.0, "last": None})
    for t in data["transactions"]:
        if t["instrument_id"] not in ids or t["source"] == "expected":
            continue
        x = posted[t["instrument_id"]]
        if t["type"] == d.BUY:
            x["lent"] += float(t["amount"] or 0)
        elif t["type"] == d.REPAYMENT:
            x["amount"] += float(t["amount"] or 0)
            x["principal"] += float(t["principal"] if t["principal"] is not None else t["amount"] or 0)
            x["fees"] += float(t["fees"] or 0)
            x["last"] = max(x["last"] or "", t["date"])
    return data["instruments"], loans, posted


@bp.post("/p2p/import/preview")
@write_required
def p2p_import_preview():
    """Read any mix of LenDen order reports and investment reports and show what would change."""
    reports = _lenden_reports()
    insts, loans, posted = _p2p_state(g.scope)
    plan = lenden.reconcile(reports, loans, posted)
    number = _next_lending_number(insts)
    for n in plan["new_loans"]:
        number += 1
        n["ref"] = f"P2P-{str(number).zfill(3)}"
    files = []
    for rep in reports:
        held = [posted.get(loans[l["loan_id"]]["id"], {}) for l in rep["loans"] if l["loan_id"] in loans]
        app = {"loans": len(held), "invested": round(sum(x.get("lent", 0) for x in held), 2),
               "principal": round(sum(x.get("principal", 0) for x in held), 2),
               "net": round(sum(x.get("amount", 0) for x in held), 2), "fee": round(sum(x.get("fees", 0) for x in held), 2)}
        files.append({"name": rep["name"], "kind": rep["kind"], "from_date": rep["from_date"], "to_date": rep["to_date"],
                      "loans": len(rep["loans"]), "skipped": rep["skipped"], "summary": rep["summary"], "app": app,
                      "lending_types": sorted({l["lending_type"] for l in rep["loans"] if l.get("lending_type")})})
    return jsonify({"files": files, **plan})


def _repayment_txn(r: dict, note: str) -> dict:
    amount, principal = round(float(r.get("amount") or 0), 2), round(float(r.get("principal") or 0), 2)
    fees = round(max(float(r.get("fees") or 0), 0), 2)
    if amount <= 0 or principal < 0 or principal > amount + fees + 0.011:
        raise ValidationError("amounts don't add up")
    return {"type": d.REPAYMENT, "date": r.get("date"), "amount": amount, "principal": principal, "fees": fees, "notes": note}


@bp.post("/p2p/import/commit")
@write_required
def p2p_import_commit():
    payload = body()
    insts, loans, _ = _p2p_state(g.scope)
    by_id = {i["id"]: i for i in loans.values()}
    used_refs = {i.get("ref") for i in insts if i["asset_class"] == d.P2P}
    number = _next_lending_number(insts)
    entries, errors, added, paid = [], [], 0, 0

    for n in payload.get("new_loans") or []:
        loan_id = (n.get("loan_id") or "").strip().upper()
        if not loan_id or loan_id in loans:
            errors.append({"loan_id": loan_id, "error": "already in the app" if loan_id else "missing loan id"})
            continue
        ref = n.get("ref")
        if not ref or ref in used_refs:
            number += 1
            ref = f"P2P-{str(number).zfill(3)}"
        used_refs.add(ref)
        rp = n.get("repayment")
        txns = [{"type": d.BUY, "date": n.get("date"), "amount": n.get("amount")}]
        try:
            if rp:
                txns.append(_repayment_txn(rp, f"LenDen investment report as on {rp.get('date')}"))
        except ValidationError as e:
            errors.append({"loan_id": loan_id, "error": str(e)})
            continue
        entries.append({"new_instrument": {
            "asset_class": d.P2P, "name": loan_id, "platform": "LenDen", "ref": ref, "ref2": loan_id,
            "rate": n.get("rate"), "tenure_months": n.get("tenure") or None, "maturity_date": n.get("maturity_date"),
            "category": n.get("lending_type"), "sub_category": n.get("order_id"),
            "status": n.get("status") if rp else "active", "notes": n.get("notes") or None, "tax_class": d.TAX_INCOME},
            "txns": txns, "source": "import:lenden"})
        loans[loan_id] = {}
        added += 1

    for r in payload.get("repayments") or []:
        inst = by_id.get(int(r.get("instrument_id") or 0))
        if not inst:
            errors.append({"loan_id": r.get("loan_id"), "error": "loan not found"})
            continue
        try:
            entries.append({"instrument": inst, "source": "import:lenden",
                            "txn": _repayment_txn(r, f"LenDen investment report as on {r.get('date')}")})
            paid += 1
        except ValidationError as e:
            errors.append({"loan_id": r.get("loan_id"), "error": str(e)})

    status_updates = [(int(u["instrument_id"]), u["new_status"]) for u in payload.get("status_changes") or []
                      if int(u.get("instrument_id") or 0) in by_id and u.get("new_status") in ("active", "closed", "defaulted")]
    field_updates = []
    for u in payload.get("details") or []:
        inst = by_id.get(int(u.get("instrument_id") or 0))
        fields = {k: v for k, v in (u.get("fields") or {}).items()
                  if k in lenden.FILLABLE and inst and inst.get(k) in (None, "")}  # fill gaps only, never overwrite
        if fields:
            field_updates.append((inst["id"], fields))
    real = {e["instrument"]["id"] for e in entries if e.get("instrument")}
    guessed = [t["id"] for t in L().load(g.scope)["transactions"] if t["source"] == "expected" and t["instrument_id"] in real]
    L().bulk_add(g.owner, entries, status_updates, field_updates=field_updates, remove_txns=guessed)
    return jsonify({"loans_added": added, "repayments": paid, "status_updated": len(status_updates),
                    "details_filled": len(field_updates), "errors": errors})


# ── fixed deposits ──

@bp.post("/fixed-deposits")
@write_required
def add_fd():
    data = body()
    inst = L().create_instrument(g.owner, {
        "asset_class": d.FIXED_DEPOSIT, "name": data.get("name") or data.get("bank"), "platform": data.get("platform"),
        "rate": data.get("rate"), "maturity_date": data.get("maturity_date"), "ref2": data.get("ref2"),
        "notes": data.get("notes"), "tax_class": d.TAX_INCOME})
    try:
        L().add_transaction(g.owner, g.scope, inst["id"], {"type": d.BUY, "date": data.get("date"), "amount": data.get("amount")})
    except ValidationError:
        L().delete_instrument(inst["id"], g.scope)
        raise
    return jsonify(inst), 201


@bp.post("/fixed-deposits/<int:iid>/mature")
@write_required
def mature_fd(iid):
    data = body()
    inst = L().instrument(iid, g.scope)
    principal = sum(float(t["amount"]) for t in L().load(g.scope)["transactions"]
                    if t["instrument_id"] == iid and t["type"] == d.BUY)
    L().add_transaction(g.owner, g.scope, inst["id"], {"type": d.MATURITY, "date": data.get("date") or inst.get("maturity_date"),
                                                        "amount": data.get("amount"), "principal": principal})
    return jsonify({"message": "FD closed"})


# ── forex wallet ──

@bp.post("/forex")
@write_required
def add_forex():
    data = body()
    wallet = L().find_or_create_instrument(g.owner, d.CASH, "USD Wallet",
                                           {"market": "USA", "currency": "USD", "tax_class": d.TAX_INCOME})
    typ = d.FX_OUT if (data.get("type") or "").upper() in ("FX_OUT", "WITHDRAWAL") else d.FX_IN
    return jsonify(L().add_transaction(g.owner, g.scope, wallet["id"], {**data, "type": typ})), 201


# ── market data ──

@bp.post("/prices/refresh")
def refresh_prices():
    return jsonify(S().refresh_prices(g.scope, force=bool(body().get("force"))))


@bp.get("/symbols/search")
def symbol_search():
    return jsonify(px.search_symbols(request.args.get("q", ""), request.args.get("asset_class")))
