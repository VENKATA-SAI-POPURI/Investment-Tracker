"""Forecasting and planning: portfolio projection, stress tests, retirement planner, cash-flow calendar,
portfolio risk, per-holding outlook, the allocation lab, SIP plans, and the P1 Plan hub and Assumption Book
(AMENDMENTS H6, H7, H9)."""
from __future__ import annotations


from flask import Blueprint, current_app, g, jsonify, request

from ..security import write_required

bp = Blueprint("forecast_api", __name__)


def L():
    return current_app.extensions["ledger"]


def S():
    return current_app.extensions["services"]


def body() -> dict:
    return request.get_json(silent=True) or {}


# ── the Plan hub and the Assumption Book (P1.1, P1.2) ──


COMPARE_MAX, COMPARE_MAX_GUEST = 4, 2


# ── SIP plans ──

@bp.get("/sips")
def sips():
    """The plans with their adherence (6 months, skips from the action log) and the money arriving to invest
    (AMENDMENTS H9): `arriving_total` equals brief.deploy.suggested."""
    return jsonify(S().sips_view(g.scope))


@bp.post("/sips")
@write_required
def add_sip():
    return jsonify(L().save_sip(g.owner, g.scope, body())), 201


@bp.put("/sips/<int:sid>")
@write_required
def update_sip(sid):
    return jsonify(L().save_sip(g.owner, g.scope, body(), sid))


@bp.delete("/sips/<int:sid>")
@write_required
def delete_sip(sid):
    L().delete_sip(sid, g.scope)
    return jsonify({"message": "SIP plan deleted"})
