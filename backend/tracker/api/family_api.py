"""Net worth beyond investments (other assets and loans), moves of shares, and backups."""
import base64
import binascii
import threading
from datetime import date

from flask import Blueprint, Response, current_app, g, jsonify

from .. import assets, backups, moves
from ..ledger import NotFound, ValidationError
from ..migrations import now_iso
from ..security import admin_required, write_required
from .ledger_api import L, S, body

bp = Blueprint("family", __name__)
_checked: dict[int, str] = {}      # database -> the day its backup was last looked at


@bp.before_app_request
def daily_backup():
    """The day's first request takes the day's backup in the background, so nobody has to remember."""
    app = current_app._get_current_object()
    if app.testing or _checked.get(id(app)) == now_iso()[:10]:
        return
    _checked[id(app)] = now_iso()[:10]
    db = app.extensions["ledger"].db

    def run():
        try:
            backups.daily(db)
        except Exception as e:  # noqa: BLE001 — a failed backup must not break the app; tomorrow tries again
            print(f"[backup] failed: {e!r}")
    threading.Thread(target=run, daemon=True).start()


# ── net worth, other assets, loans ──
@bp.get("/networth")
def networth():
    return jsonify(networth_view())


def networth_view() -> dict:
    s = S().settings()
    t = S().overview(g.scope, s)["totals"]
    a = assets.listing(L(), g.scope, date.today())
    h = S().networth_history(g.scope, s)
    return {**a, "investments": t["value"], "total": round(t["value"] + a["owned"] - a["owed"], 2),
            "history": h["points"], "net_note": h["note"]}


@bp.get("/networth/history")
def networth_history():
    """Net worth month by month (Phase 3 NetHistory; design/upgrade/analysis/phase3/contract.md F)."""
    return jsonify(S().networth_history(g.scope, S().settings()))


@bp.post("/assets")
@write_required
def add_asset():
    return jsonify(assets.save(L(), g.owner, g.scope, body())), 201


@bp.put("/assets/<int:aid>")
@write_required
def edit_asset(aid):
    return jsonify(assets.save(L(), g.owner, g.scope, body(), aid))


@bp.delete("/assets/<int:aid>")
@write_required
def remove_asset(aid):
    assets.delete(L(), aid, g.scope)
    return jsonify({"deleted": aid})


# ── demerger, merger, transfer ──
def _allowed(data: dict) -> dict:
    # a transfer writes to someone else's portfolio, which only the family's admin may do
    if data.get("action") == "transfer" and g.role == "user":
        raise ValidationError("Ask an admin to move units to another family member")
    return data


@bp.post("/instruments/<int:iid>/move/preview")
@write_required
def move_preview(iid):
    return jsonify(moves.plan(L(), g.scope, iid, _allowed(body()))["preview"])


@bp.post("/instruments/<int:iid>/move")
@write_required
def move(iid):
    return jsonify(moves.record(L(), g.scope, iid, _allowed(body()))), 201


# ── backups (admins) ──
@bp.get("/backups")
@admin_required
def list_backups():
    return jsonify(backups.listing(L().db))


@bp.post("/backups")
@admin_required
def take_backup():
    backups.take(L().db)
    return jsonify(backups.listing(L().db)), 201


@bp.get("/backups/<bid>/file")
@admin_required
def download(bid):
    blob = backups.dump(L().db)[0] if bid == "now" else backups.load(L().db, int(bid)) if bid.isdigit() else None
    if blob is None:
        raise NotFound("Backup not found")
    return Response(blob, mimetype="application/gzip",
                    headers={"Content-Disposition": f'attachment; filename="investments-{now_iso()[:10]}.json.gz"'})


@bp.post("/backups/restore")
@admin_required
def restore():
    """{id} of a kept backup, or {file}: a downloaded one, base64."""
    data = body()
    try:
        blob = base64.b64decode(data["file"], validate=True) if data.get("file") else backups.load(L().db, int(data.get("id") or 0))
    except (binascii.Error, ValueError, TypeError):
        blob = b""
    if blob is None:
        raise NotFound("Backup not found")
    try:
        out = backups.restore(L().db, blob)
    except backups.BadBackup as e:
        raise ValidationError(str(e))
    L()._bump()
    return jsonify(out)
