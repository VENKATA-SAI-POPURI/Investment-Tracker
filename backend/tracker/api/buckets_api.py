"""Buckets (Phase 3): user-defined groups of holdings with an expected return, in the user's own order."""
from flask import Blueprint, current_app, g, jsonify, request

from ..security import write_required

bp = Blueprint("buckets", __name__)


def L():
    return current_app.extensions["ledger"]


def S():
    return current_app.extensions["services"]


def body() -> dict:
    return request.get_json(silent=True) or {}


@bp.get("/buckets")
def buckets():
    return jsonify(S().buckets_view(g.scope, S().settings()))


@bp.post("/buckets")
@write_required
def add_bucket():
    return jsonify(L().save_bucket(g.owner, g.scope, body())), 201


@bp.put("/buckets/order")
@write_required
def order_buckets():
    L().order_buckets(g.scope, body().get("ids"))
    return jsonify({"ok": True})


@bp.put("/buckets/<int:bid>")
@write_required
def update_bucket(bid):
    return jsonify(L().save_bucket(g.owner, g.scope, body(), bid))


@bp.delete("/buckets/<int:bid>")
@write_required
def delete_bucket(bid):
    L().delete_bucket(bid, g.scope)
    return jsonify({"message": "Bucket deleted"})
