import math
from datetime import date

from flask import Blueprint, current_app, g, jsonify, request

from .. import domain as d
from ..analytics import assumptions as A
from ..analytics import tax as tax_mod
from ..ledger import GLOBAL_OWNER, NotFound, ValidationError
from ..security import write_required

bp = Blueprint("analytics", __name__)

# R8: `assumptions` (R4) and `planScenarios` (R5) are the P2 keys; `seenNotices` is never one (D15: seen lives in
# action_log only)
SETTING_KEYS = {"targetAllocation", "taxSlabRate", "lastReviewDate", "reviewSnapshot", "dismissedInsights",
                "autoCapitalFlows", "baseCurrencyDisplay", "dashboardLayout", "riskProfile", "marketAlerts", "retirementPlan",
                "emergencyFund", "assumptions", "groupTargets", "advancedFeatures", "annualIncome", "expectedSkipped",
                "p2pDefaultRecovery"}
RISK_PROFILES = ("conservative", "balanced", "growth", "aggressive")
# §7.7 / H10: the emergencyFund bounds
EF_MONTHS = (3, 24)
EF_DEFAULT_MONTHS = 6
EF_MAX_EXPENSES = 1e7
EF_MAX_CASH = 1e8


def L():
    return current_app.extensions["ledger"]


def S():
    return current_app.extensions["services"]


def body() -> dict:
    return request.get_json(silent=True) or {}


@bp.get("/portfolio")
def portfolio():
    port, _ = S().portfolio(g.scope, S().settings())
    # The portfolio is memoised and shared (tax reads realized_lots from it): send a copy, never pop
    return jsonify({k: v for k, v in port.items() if k != "realized_lots"})


@bp.get("/performance")
def performance():
    rng = request.args.get("range", "ALL").upper()
    segment = request.args.get("segment") or None
    if segment and segment not in d.SEGMENTS:
        raise ValidationError("Unknown segment")
    benchmark = (request.args.get("benchmark") or "").upper() or None
    if benchmark and benchmark not in S().BENCHMARK_KEYS:
        raise ValidationError("benchmark must be one of " + ", ".join(S().BENCHMARK_KEYS))
    return jsonify(S().performance(g.scope, rng, segment, benchmark=benchmark))


@bp.get("/tax")
def tax():
    fy = request.args.get("fy")
    if fy and not (len(fy) == 9 and fy.startswith("FY")):
        raise ValidationError("fy must look like FY2026-27")
    return jsonify(S().tax(g.scope, S().settings(), fy))


def _arg_number(name: str, *, required: bool = False, positive: bool = True) -> float | None:
    raw = request.args.get(name)
    if raw in (None, ""):
        if required:
            raise ValidationError(f"{name} is required")
        return None
    try:
        v = float(raw)
    except ValueError:
        raise ValidationError(f"{name} must be a number")
    if not math.isfinite(v) or (positive and v <= 0):
        raise ValidationError(f"{name} must be a number above zero")
    return v


@bp.get("/tax/after-tax")
def tax_after_tax():
    """Phase 4 (contract C): each holding's return a year after tax and the whole book's (AfterTax)."""
    return jsonify(S().after_tax(g.scope, S().settings()))


@bp.get("/tax/rates")
def tax_rates():
    """Phase 4 (contract C): today's capital-gains rules by tax class (RateCard)."""
    return jsonify(tax_mod.rate_card(date.today()))


@bp.get("/tax/what-if")
def tax_what_if():
    """The tax on a hypothetical sale (§6.9, AMENDMENTS H8). `instrument_id` (int) and `qty` (> 0) are required;
    `price` (> 0) and `date` (YYYY-MM-DD) are optional. A bad parameter, and every tax.WhatIfError (no such
    holding, not tradable, more than you hold, ELSS still locked, no price, a date out of range), is a 400 with the
    engine's message. A read, so guests may call it."""
    raw = request.args.get("instrument_id")
    if raw in (None, ""):
        raise ValidationError("instrument_id is required")
    try:
        iid = int(raw)
    except ValueError:
        raise ValidationError("instrument_id must be a whole number")
    qty = _arg_number("qty", required=True)
    price = _arg_number("price")
    when = request.args.get("date") or None
    if when is not None:
        when = _iso(when, "date").isoformat()
    try:
        return jsonify(S().what_if(g.scope, S().settings(), iid, qty, price, when))
    except ValueError as e:   # tax.WhatIfError is a ValueError
        raise ValidationError(str(e))


@bp.get("/instruments/<int:iid>/history")
def instrument_history(iid):
    return jsonify(S().instrument_history(g.scope, iid))


# ── the Home brief and the action list (SPEC §7.2, AMENDMENTS E3–E10) ──


def _iso(value, name: str) -> date:
    if not isinstance(value, str) or len(value) != 10:
        raise ValidationError(f"{name} must be a date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError(f"{name} must be a date (YYYY-MM-DD)")


# ── goals ──

@bp.get("/goals")
def goals():
    return jsonify(S().goals(g.scope, S().settings()))


@bp.get("/goals/funding")
def goals_funding():
    """Where the portfolio's money is spoken for (Phase 3 Funding; design/upgrade/analysis/phase3/contract.md F)."""
    return jsonify(S().funding(g.scope, S().settings()))


@bp.get("/goals/<int:gid>/project")
def goal_project(gid):
    """One goal's Projection with the what-if overrides sip, step_up, return_pct and vol_pct (floats; absent = the
    goal's own; a non-number is a 400). Never memoised."""
    overrides = {"sip": _arg_float("sip"), "step_up_pct": _arg_float("step_up"), "return_pct": _arg_float("return_pct"),
                 "vol_pct": _arg_float("vol_pct")}
    return jsonify(S().goal_project(g.scope, S().settings(), gid, overrides))


def _arg_float(name: str) -> float | None:
    raw = request.args.get(name)
    if raw in (None, ""):
        return None
    try:
        v = float(raw)
    except ValueError:
        raise ValidationError(f"{name} must be a number")
    if not math.isfinite(v):
        raise ValidationError(f"{name} must be a number")
    return v


@bp.post("/goals")
@write_required
def add_goal():
    L().save_goal(g.owner, g.scope, body())
    return jsonify(S().goals(g.scope, S().settings())), 201


@bp.put("/goals/<int:gid>")
@write_required
def update_goal(gid):
    L().save_goal(g.owner, g.scope, body(), gid)
    return jsonify(S().goals(g.scope, S().settings()))


@bp.delete("/goals/<int:gid>")
@write_required
def delete_goal(gid):
    L().delete_goal(gid, g.scope)
    return jsonify({"message": "Goal deleted"})


# ── settings ──

@bp.get("/settings")
def get_settings():
    return jsonify(settings_view())


def settings_view() -> dict:
    """The settings of the view's settings owner (R11) plus read-only meta (§7.7, H10, R8):
    `emergencyFundSuggest` for the request's scope, `settings_owner` (the member's email or '__global__') and
    `inherited`, the setting keys whose value still comes from '__global__' because the owner has no row of its
    own (sorted; [] for '__global__' itself)."""
    who = S().settings_who()
    s = L().get_settings(*who)
    owner = L().settings_owner(*who)
    own = L().setting_keys(owner) if owner != GLOBAL_OWNER else set()
    inherited = sorted(k for k in L().setting_keys(GLOBAL_OWNER) & SETTING_KEYS if k not in own) \
        if owner != GLOBAL_OWNER else []
    out = {k: v for k, v in s.items() if k in SETTING_KEYS} | {"segments": list(d.SEGMENTS), "groups": list(d.GROUPS),
                                                               "settings_owner": owner, "inherited": inherited}
    try:
        out["emergencyFundSuggest"] = S().emergency_suggest(g.scope, s)
    except Exception as e:  # noqa: BLE001 — the settings page must still load
        print(f"[settings] cushion suggestion unavailable: {e!r}")
        out["emergencyFundSuggest"] = None
    return out


def _bounded(value, name: str, lo: float, hi: float) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{name} must be a number")
    if not math.isfinite(v) or not lo <= v <= hi:
        raise ValidationError(f"{name} must be between {lo:g} and {hi:g}")
    return v


def _emergency_fund(value) -> dict:
    """§7.7 / A25 / H10: {months_target int 3–24 (6), monthly_expenses 0–1e7 | null, instrument_ids [int] each in the
    caller's scope, cash_amount 0–1e8 (0)}. Unknown keys are dropped."""
    if not isinstance(value, dict):
        raise ValidationError("emergencyFund must be an object")
    raw = value.get("months_target")
    months = EF_DEFAULT_MONTHS if raw in (None, "") else _bounded(raw, "months_target", *EF_MONTHS)
    if months != int(months):
        raise ValidationError("months_target must be a whole number of months")
    raw = value.get("monthly_expenses")
    expenses = None if raw in (None, "") else _bounded(raw, "monthly_expenses", 0, EF_MAX_EXPENSES)
    raw = value.get("cash_amount")
    cash = 0.0 if raw in (None, "") else _bounded(raw, "cash_amount", 0, EF_MAX_CASH)
    ids = value.get("instrument_ids") or []
    if not isinstance(ids, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        raise ValidationError("instrument_ids must be a list of instrument ids")
    clean: list[int] = []
    for iid in ids:
        try:
            L().instrument(iid, g.scope)
        except NotFound:
            raise ValidationError(f"Instrument {iid} is not in this portfolio")
        if iid not in clean:
            clean.append(iid)
    return {"months_target": int(months), "monthly_expenses": expenses, "instrument_ids": clean, "cash_amount": cash}


def _market_alerts(value) -> dict:
    """marketAlerts (rebuilt whole on every PUT): {enabled, push, day 1–20, week 2–40, digest}. `digest` is the
    daily action digest flag (K19, R8): a bool, false when absent, so the client always sends the whole object."""
    if not isinstance(value, dict):
        raise ValidationError("marketAlerts must be an object")
    digest = value.get("digest", False)
    if not isinstance(digest, bool):
        raise ValidationError("digest must be true or false")
    out = {"enabled": bool(value.get("enabled", True)), "push": bool(value.get("push", True)),
           "day": float(value.get("day") or 5), "week": float(value.get("week") or 10), "digest": digest}
    if not (1 <= out["day"] <= 20 and 2 <= out["week"] <= 40):
        raise ValidationError("Alert thresholds: daily move 1–20%, weekly move 2–40%")
    return out


@bp.put("/settings/<key>")
@write_required
def put_setting(key):
    """Save one setting to the view's settings owner (R11): an admin viewing a member writes the member's row,
    the family view writes '__global__'. Each key is validated (400 otherwise); returns {key, value} as stored."""
    if key not in SETTING_KEYS:
        raise ValidationError(f"Unknown setting '{key}'")
    value = body().get("value")
    if key == "targetAllocation":
        if not isinstance(value, dict):
            raise ValidationError("targetAllocation must be an object of segment → percent")
        value = {k: float(v) for k, v in value.items() if k in d.SEGMENTS and v not in (None, "")}
        if abs(sum(value.values()) - 100) > 0.5:
            raise ValidationError(f"Targets add up to {sum(value.values()):g}%, they must total 100%")
    if key == "groupTargets":
        if not isinstance(value, dict):
            raise ValidationError("groupTargets must be an object of group → percent")
        clean = {}
        for k, v in value.items():
            if k not in d.GROUPS:
                raise ValidationError(f"Unknown group '{k}'")
            if v in (None, ""):
                continue
            clean[k] = _bounded(v, d.GROUP_LABELS[k], 0, 100)
        if abs(sum(clean.values()) - 100) > 0.5:
            raise ValidationError(f"Targets add up to {sum(clean.values()):g}%, they must total 100%")
        value = clean
    if key == "advancedFeatures":
        if not isinstance(value, bool):
            raise ValidationError("advancedFeatures must be true or false")
    if key == "p2pDefaultRecovery":
        value = _bounded(value, "Recovery on defaulted P2P loans", 0, 100)
    if key == "marketAlerts":
        value = _market_alerts(value)
    if key == "annualIncome":
        value = None if value in (None, "") else _bounded(value, "Yearly income", 0, 1e10)
    if key == "taxSlabRate":
        try:
            v = float(value)
        except (TypeError, ValueError):
            raise ValidationError("Slab rate must be a number")
        if not math.isfinite(v) or not 0 <= v <= 45:
            raise ValidationError("Slab rate must be between 0 and 45%")
    if key == "riskProfile":
        value = str(value or "balanced").lower()
        if value not in RISK_PROFILES:
            raise ValidationError("riskProfile must be one of " + ", ".join(RISK_PROFILES))
    if key == "retirementPlan":
        if not isinstance(value, dict):
            raise ValidationError("retirementPlan must be an object")
        clean = {}
        for k in ("current_age", "retire_age", "life_expectancy", "monthly_expenses", "inflation_pct", "post_return_pct",
                  "monthly_sip", "step_up_pct", "return_pct", "other_income_monthly"):
            if value.get(k) not in (None, ""):
                try:
                    clean[k] = float(value[k])
                except (TypeError, ValueError):
                    raise ValidationError(f"{k} must be a number")
        for k in ("current_age", "retire_age", "life_expectancy"):
            if k in clean and not 15 <= clean[k] <= 110:
                raise ValidationError(f"{k} must be between 15 and 110")
        value = clean
    if key == "emergencyFund":
        value = _emergency_fund(value)
    if key == "assumptions":
        try:
            value = A.validate_overrides(value)
        except ValueError as e:
            raise ValidationError(str(e))
        value = value or {}   # null or {} clears the overrides
    L().set_setting(*S().settings_who(), key, value)
    return jsonify({"key": key, "value": value})
