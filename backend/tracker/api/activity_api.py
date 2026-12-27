"""Activity: how one entry flows through the app, data checks and the cash-entry rules."""
from flask import Blueprint, current_app, g, jsonify, request

bp = Blueprint("activity", __name__)


def S():
    return current_app.extensions["services"]


@bp.get("/trace/txn/<int:tid>")
def trace_txn(tid):
    return jsonify(S().trace(g.scope, S().settings(), tid))


@bp.get("/trace/txns")
def trace_txns():
    """?ids=1,2,3: the steps of up to 60 entries, so a list on screen can open any of them without waiting."""
    s = S().settings()
    mine = {t["id"] for t in current_app.extensions["ledger"].load(g.scope)["transactions"]}
    ids = [int(x) for x in (request.args.get("ids") or "").split(",") if x.isdigit()][:60]
    return jsonify({i: S().trace(g.scope, s, i)["steps"] for i in ids if i in mine})


@bp.get("/checks")
def checks():
    return jsonify(S().checks(g.scope, S().settings()))
