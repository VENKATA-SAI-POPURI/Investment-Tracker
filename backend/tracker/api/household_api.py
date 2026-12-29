"""The household (Phase 5, design/upgrade/analysis/phase5/contract.md): insurance policies, each person's share,
feedback to the admin, and the assumptions every projection reads."""
from __future__ import annotations

from datetime import date

from flask import Blueprint, current_app, g, jsonify

from .. import assets, push
from ..analytics import assumptions as A
from ..ledger import NotFound, ValidationError
from ..migrations import now_iso
from ..reports import SEGMENT_LABEL
from ..security import admin_required, write_required
from .auth_api import members_view
from .ledger_api import L, S, body

bp = Blueprint("household", __name__)


def _dir():
    return current_app.extensions["directory"]


# ── insurance (contract B) ──
@bp.get("/insurance")
def insurance():
    return jsonify(assets.insurance_view(L(), g.scope, date.today()))


@bp.post("/assets/<int:aid>/paid")
@write_required
def mark_paid(aid):
    return jsonify(assets.mark_paid(L(), aid, g.scope, date.today()))


# ── family (contract C) ──
@bp.get("/family")
def family():
    return jsonify(family_view())


def family_view() -> dict:
    return S().family(g.scope, S().settings(), members_view()["members"])


# ── feedback (contract E) ──
FEEDBACK_KINDS = ("bug", "idea", "question", "other")
MESSAGE_CHARS = (5, 4000)
PAGE_CHARS, UA_CHARS = 120, 300
SENT = "Sent. The admin will see it in Settings."


def _db():
    return current_app.extensions["db"]


def _names() -> dict[str, str]:
    """Lower-case email -> the name the directory knows, else the email's local part."""
    return {r["email"].lower(): r.get("name") or r["email"].split("@")[0] for r in _dir().list()}


def _text(v, limit: int) -> str | None:
    """An optional short text field: trimmed and cut to `limit`; None when empty or not text."""
    if not isinstance(v, str):
        return None
    v = v.strip()
    return v[:limit] if v else None


def clean_feedback(raw: dict) -> dict:
    """The stored fields of one piece of feedback (kind, message, page, ua); anything else in the body is dropped."""
    raw = raw if isinstance(raw, dict) else {}
    kind = raw.get("kind")
    if kind not in FEEDBACK_KINDS:
        raise ValidationError("Pick what this is: a bug, an idea, a question or something else")
    message = raw.get("message")
    message = message.strip() if isinstance(message, str) else ""
    lo, hi = MESSAGE_CHARS
    if len(message) < lo:
        raise ValidationError(f"Say a little more: at least {lo} characters")
    if len(message) > hi:
        raise ValidationError(f"Keep it under {hi:,} characters")
    return {"kind": kind, "message": message, "page": _text(raw.get("page"), PAGE_CHARS), "ua": _text(raw.get("ua"), UA_CHARS)}


def _tell_admins(sender: str, message: str) -> int:
    """A push to every admin's devices; nothing when push is off, and a failure never fails the feedback."""
    if not push.enabled():
        return 0
    name = _names().get(sender.lower()) or sender.split("@")[0]
    payload = {"title": f"Feedback from {name}", "body": message[:120], "url": "/settings", "tag": "feedback"}
    sent = 0
    for r in _dir().list():
        if r["role"] != "admin":
            continue
        try:
            sent += push.send(_db(), r["email"], payload) or 0
        except Exception as e:  # noqa: BLE001 — the feedback is already stored
            print(f"[feedback] push to {r['email']}: {e}")
    return sent


@bp.post("/feedback")
def feedback_post():
    """Anyone signed in, guests included: the feedback is stored under the real sender and the admins are told."""
    row = clean_feedback(body())
    res = _db().execute("INSERT INTO feedback (owner, kind, message, page, ua, created_at) VALUES (?,?,?,?,?,?)",
                        (g.real_email, row["kind"], row["message"], row["page"], row["ua"], now_iso()))
    _tell_admins(g.real_email, row["message"])
    return jsonify({"id": res.lastrowid, "message": SENT}), 201


@bp.get("/feedback")
@admin_required
def feedback_list():
    names = _names()
    rows = _db().query("SELECT id, owner, kind, message, page, ua, created_at, read_at FROM feedback ORDER BY id DESC")
    items = [{**r, "name": names.get((r["owner"] or "").lower()) or (r["owner"] or "").split("@")[0]} for r in rows]
    return jsonify({"items": items})


@bp.post("/feedback/<int:fid>/read")
@admin_required
def feedback_read(fid):
    row = _db().one("SELECT id, read_at FROM feedback WHERE id = ?", (fid,))
    if not row:
        raise NotFound("Feedback not found")
    read_at = row["read_at"] or now_iso()
    if not row["read_at"]:
        _db().execute("UPDATE feedback SET read_at = ? WHERE id = ?", (read_at, fid))
    return jsonify({"id": fid, "read_at": read_at})


@bp.get("/feedback/count")
@admin_required
def feedback_count():
    return jsonify({"unread": _db().one("SELECT COUNT(*) AS n FROM feedback WHERE read_at IS NULL")["n"]})


# ── assumptions (contract F) ──
LABELS = {**SEGMENT_LABEL, A.MF_DEBT: "Debt mutual funds"}
ASSUMPTIONS_NOTE = ("Used by every projection: goal paths, the extra SIP a goal needs, each bucket's expected return and the "
                    "ranges Goal analysis draws. FD, EPF and P2P returns come from the rates typed on the holdings when there "
                    "are any; the figure here applies only when there are none.")


@bp.get("/assumptions")
def assumptions():
    return jsonify(assumptions_view(S().settings()))


def assumptions_view(settings: dict) -> dict:
    """Assumptions (contract F): every segment's return and volatility, default and in use, and inflation.

    Defaults are the Book's `ASSUMPTIONS` (P2P net of `P2P_LOSS`); what is in use comes from `effective_book(settings)`,
    so a row reads 'override' exactly when settings.assumptions sets it. Percentages are numbers (12.0 not 0.12), 2 dp."""
    defaults = A.effective_book(None)
    used = A.effective_book(settings)
    segments = []
    for key in A.KEYS:
        d0, u = defaults["segments"][key], used["segments"].get(key) or defaults["segments"][key]
        segments.append({"key": key, "label": LABELS.get(key, key),
                         "default_return_pct": round(d0["return_pct"], 2), "default_vol_pct": round(d0["vol_pct"], 2),
                         "return_pct": round(u["return_pct"], 2), "vol_pct": round(u["vol_pct"], 2),
                         "source": "override" if u.get("source") == "override" else "default"})
    ov = settings.get("assumptions") if isinstance(settings, dict) else None
    infl_over = isinstance(ov, dict) and A._finite(ov.get("inflation_pct")) is not None
    inflation = {"default_pct": round(defaults["inflation_pct"], 2), "pct": round(used["inflation_pct"], 2),
                 "source": "override" if infl_over else "default"}
    return {"segments": segments, "inflation": inflation, "note": ASSUMPTIONS_NOTE}
