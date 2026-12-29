import re

from flask import Blueprint, current_app, g, jsonify, request

from .. import push
from ..security import ROLES, admin_required, issue_token, verify_google_token

bp = Blueprint("auth", __name__)

RELATIONS = ("self", "spouse", "child", "parent", "other")
LABEL_DOMAIN = "family.invalid"       # a person who is only a label on holdings: never a real mailbox, never a Google sign-in
OWNED_TABLES = ("instruments", "assets", "sip_plans")


def _dir():
    return current_app.extensions["directory"]


@bp.post("/auth/google-login")
def google_login():
    token = (request.get_json(silent=True) or {}).get("token")
    if not token:
        return jsonify({"error": "Token is required"}), 400
    info = verify_google_token(token)
    if not info:
        return jsonify({"error": "Google sign-in could not be verified"}), 401
    role = _dir().role(info["email"])
    if not role:
        return jsonify({"error": "Access denied. Ask the admin to add your email."}), 403
    if not _dir().can_login(info["email"]):
        return jsonify({"error": "This name is a label for holdings, not a sign-in"}), 403
    _dir().record_login(info)
    return jsonify({"token": issue_token(info["email"], role),
                    "user": {"email": info["email"], "name": info.get("name"), "picture": info.get("picture"), "role": role}})


@bp.get("/auth/me")
def me():
    prof = _dir().profile(g.email)
    return jsonify({"email": g.email, "role": g.role, "name": prof.get("name"), "picture": prof.get("picture"),
                    "real_email": g.real_email, "real_role": g.real_role, "impersonating": g.impersonating})


@bp.post("/auth/sign-out-everywhere")
def sign_out_everywhere():
    """For a lost phone: every session this person has, this one included, stops working, and so do their notifications."""
    _dir().sign_out_everywhere(g.real_email)
    push.unsubscribe(current_app.extensions["db"], g.real_email, None, everywhere=True)
    return jsonify({"message": "Signed out on every device"})


@bp.get("/portfolios")
def portfolios():
    """Family members the caller may switch between: everyone for admins and guests, just themselves for users."""
    return jsonify(members_view())


def members_view() -> dict:
    """Everyone the caller may see: name is what the admin typed, else what Google sent, else the email's local part;
    login is False for a person who is only a label on holdings."""
    rows = [r for r in _dir().list() if g.real_role != "user" or r["email"].lower() == g.real_email.lower()]
    me = g.real_email.lower()
    out = [{"email": r["email"], "name": r.get("name") or r["email"].split("@")[0], "role": r["role"],
            "self": r["email"].lower() == me, "relation": r.get("relation") or None, "login": bool(r.get("login"))} for r in rows]
    out.sort(key=lambda r: (not r["self"], r["name"].lower()))
    return {"family": g.real_role != "user", "members": out}


def _member(email: str) -> dict | None:
    r = next((r for r in _dir().list() if r["email"].lower() == email.lower()), None)
    return {"email": r["email"], "name": r.get("name") or r["email"].split("@")[0], "relation": r.get("relation") or None,
            "login": bool(r.get("login")), "role": r["role"]} if r else None


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _relation(data: dict):
    """(ok, relation): None when absent or empty; an unknown word is refused."""
    rel = data.get("relation")
    if rel in (None, ""):
        return True, None
    rel = str(rel).strip().lower()
    return rel in RELATIONS, rel


def _holdings_of(email: str) -> bool:
    db = current_app.extensions["db"]
    return any(db.one(f"SELECT 1 FROM {t} WHERE LOWER(owner) = LOWER(?) LIMIT 1", (email,)) for t in OWNED_TABLES)


@bp.get("/admin/users")
@admin_required
def list_users():
    return jsonify({"users": _dir().list()})


@bp.post("/admin/users")
@admin_required
def add_user():
    """Someone who signs in (an email and a role) or a person who is only a label on holdings (a name, login false):
    the label gets a made-up address under family.invalid so scopes and X-Portfolio keep working."""
    data = request.get_json(silent=True) or {}
    email, role = (data.get("email") or "").strip(), (data.get("role") or "user").strip()
    name = (data.get("name") or "").strip() or None
    ok, relation = _relation(data)
    if not ok:
        return jsonify({"error": "Relation must be self, spouse, child, parent or other"}), 400
    login = data.get("login") is not False and bool(email)
    if not login:
        if not name or not _slug(name):
            return jsonify({"error": "Give the person a name"}), 400
        email, role = f"{_slug(name)}@{LABEL_DOMAIN}", "user"
    else:
        if "@" not in email:
            return jsonify({"error": "A valid email is required"}), 400
        if role not in ROLES:
            return jsonify({"error": "Role must be admin, user or guest"}), 400
    try:
        _dir().add(email, role, name=name, relation=relation, login=login)
    except ValueError:
        return jsonify({"error": f"{name} is already in the family" if not login else f"{email} is already on the allowlist"}), 409
    member = _member(email)
    msg = f"Added {name} as a label for holdings" if not login else f"Added {email} as {role}"
    return jsonify({"message": msg, "member": member}), 201


@bp.patch("/admin/users/<path:email>")
@admin_required
def set_role(email):
    """Any of role, name and relation; a role change keeps the old rules."""
    data = request.get_json(silent=True) or {}
    fields = {}
    if "role" in data:
        role = (data.get("role") or "").strip()
        if role not in ROLES:
            return jsonify({"error": "Role must be admin, user or guest"}), 400
        if email.lower() == g.real_email.lower() and role != "admin":
            return jsonify({"error": "You cannot remove your own admin role"}), 400
        fields["role"] = role
    if "name" in data:
        fields["name"] = (data.get("name") or "").strip() or None
        if not _dir().can_login(email) and not fields["name"]:
            return jsonify({"error": "Give the person a name"}), 400
    if "relation" in data:
        ok, fields["relation"] = _relation(data)
        if not ok:
            return jsonify({"error": "Relation must be self, spouse, child, parent or other"}), 400
    if not fields:
        return jsonify({"error": "Nothing to change: give a role, a name or a relation"}), 400
    if _dir().role(email) is None:
        return jsonify({"error": "User not found"}), 404
    if "role" in fields:
        _dir().set_role(email, fields["role"])
    _dir().update(email, **{k: v for k, v in fields.items() if k in ("name", "relation")})
    member = _member(email)
    msg = f"{email} is now {fields['role']}" if "role" in fields else f"Saved {member['name'] if member else email}"
    return jsonify({"message": msg, "member": member})


@bp.delete("/admin/users/<path:email>")
@admin_required
def remove_user(email):
    if email.lower() == g.real_email.lower():
        return jsonify({"error": "You cannot remove yourself"}), 400
    if _dir().role(email) is None:
        return jsonify({"error": "User not found"}), 404
    if _holdings_of(email):
        return jsonify({"error": "Move or delete their holdings first"}), 409
    if not _dir().remove(email):
        return jsonify({"error": "User not found"}), 404
    return jsonify({"message": f"Removed {email}"})
