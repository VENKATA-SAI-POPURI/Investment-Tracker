"""Google sign-in, JWT sessions, roles and per-request user scope."""
from __future__ import annotations

import os
import time
from datetime import datetime
from functools import wraps

import jwt
import requests
from flask import g, jsonify, request

from .db import Database

ROLES = ("admin", "user", "guest")
TOKEN_DAYS = 30           # a phone not used for this long signs in again
RENEW_AFTER = 86400       # seconds: a session in use gets a fresh token once a day...
SESSION_DAYS = 180        # ...until Google is asked again
PLACEHOLDER_SECRET = "change-me-to-a-long-random-string"      # backend/.env.example, so everybody knows it


def jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET is not configured")
    if secret == PLACEHOLDER_SECRET:
        raise RuntimeError("JWT_SECRET is still the example value, which is public; set a long random one")
    return secret


def verify_google_token(token: str) -> dict | None:
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token

    client_id = os.environ.get("GOOGLE_CLIENT_ID")
    if not client_id:
        print("[auth] GOOGLE_CLIENT_ID not configured")
        return None
    try:
        info = id_token.verify_oauth2_token(token, google_requests.Request(session=requests.Session()), client_id,
                                            clock_skew_in_seconds=10)
    except Exception as e:  # noqa: BLE001
        print(f"[auth] Google token rejected: {e}")
        return None
    if not info.get("email") or not info.get("email_verified"):
        return None
    return {"email": info["email"], "name": info.get("name"), "picture": info.get("picture"), "google_id": info.get("sub")}


def issue_token(email: str, role: str, signed_in: int | None = None, now: int | None = None) -> str:
    """`signed_in` is when Google last vouched for this person; renewing a session keeps it."""
    now = now or int(time.time())
    signed_in = signed_in or now
    return jwt.encode({"email": email, "role": role, "iat": now, "since": signed_in,
                       "exp": min(now + TOKEN_DAYS * 86400, signed_in + SESSION_DAYS * 86400)}, jwt_secret(), algorithm="HS256")


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, jwt_secret(), algorithms=["HS256"], options={"require": ["exp", "iat", "email"]})
    except jwt.InvalidTokenError:
        return None


class Directory:
    """Allowlist + user profile access with a short role cache (so revocations apply quickly)."""

    def __init__(self, db: Database, ttl: float = 60):
        self.db = db
        self.ttl = ttl
        self._everyone: tuple | None = None

    def _people(self) -> dict[str, dict]:
        """Everyone allowed in, by lower-case email: one read a minute, and again after any change to the list."""
        rev, kept = self.db.rev("people"), self._everyone
        if kept and kept[0] == rev and time.time() - kept[1] < self.ttl:
            return kept[2]
        rows = self.db.query("SELECT a.id, a.email, a.added_date, a.role, a.name AS label, a.relation, a.login, "
                             "u.name, u.picture, u.last_login, u.signed_out_at FROM allowlist a "
                             "LEFT JOIN users u ON LOWER(u.email) = LOWER(a.email) ORDER BY a.id")
        out: dict[str, dict] = {}
        for r in rows:
            # the name the admin typed wins over the one Google sent; a person can sign in unless the row says not
            r = {**r, "name": r.get("label") or r.get("name"), "login": r.get("login") in (None, 1, True)}
            out.setdefault(r["email"].lower(), r)
        self._everyone = (rev, time.time(), out)
        return out

    def role(self, email: str) -> str | None:
        return (self._people().get(email.lower()) or {}).get("role")

    def canonical_email(self, email: str) -> str:
        """The allowlist spelling of an email, which is how ledger rows record their owner."""
        return (self._people().get(email.lower()) or {}).get("email") or email

    def signed_out_at(self, email: str) -> int:
        """Sessions started up to this moment are over ("sign out on every device"); 0 when never used."""
        return int((self._people().get(email.lower()) or {}).get("signed_out_at") or 0)

    def sign_out_everywhere(self, email: str):
        at = int(time.time())
        if not self.db.execute("UPDATE users SET signed_out_at = ? WHERE LOWER(email) = LOWER(?)", (at, email)).rowcount:
            self.db.execute("INSERT INTO users (email, created_at, signed_out_at) VALUES (?, ?, ?)", (email, datetime.now().isoformat(), at))

    def can_login(self, email: str) -> bool:
        """False for a person who is only a label on holdings (allowlist.login = 0) or who is not on the list at all."""
        return bool((self._people().get(email.lower()) or {}).get("login"))

    def list(self) -> list[dict]:
        rows = [{k: r[k] for k in ("email", "added_date", "role", "name", "relation", "login", "picture", "last_login")}
                for r in self._people().values()]
        return sorted(rows, key=lambda r: r["added_date"] or "", reverse=True)

    def add(self, email: str, role: str, name: str | None = None, relation: str | None = None, login: bool = True):
        if self.db.one("SELECT id FROM allowlist WHERE LOWER(email) = LOWER(?)", (email,)):
            raise ValueError(f"{email} is already on the allowlist")
        self.db.execute("INSERT INTO allowlist (email, added_date, role, name, relation, login) VALUES (?, ?, ?, ?, ?, ?)",
                        (email, datetime.now().isoformat(), role, name or None, relation or None, 1 if login else 0))

    def set_role(self, email: str, role: str) -> bool:
        n = self.db.execute("UPDATE allowlist SET role = ? WHERE LOWER(email) = LOWER(?)", (role, email)).rowcount
        return n > 0

    def update(self, email: str, name: str | None = ..., relation: str | None = ...) -> bool:
        """Change the name or relation the admin typed (only the arguments given); False when the email is unknown."""
        sets, params = [], []
        if name is not ...:
            sets.append("name = ?"); params.append(name or None)
        if relation is not ...:
            sets.append("relation = ?"); params.append(relation or None)
        if not sets:
            return self.role(email) is not None
        n = self.db.execute(f"UPDATE allowlist SET {', '.join(sets)} WHERE LOWER(email) = LOWER(?)", (*params, email)).rowcount
        return n > 0

    def remove(self, email: str) -> bool:
        n = self.db.execute("DELETE FROM allowlist WHERE LOWER(email) = LOWER(?)", (email,)).rowcount
        return n > 0

    def record_login(self, info: dict):
        now = datetime.now().isoformat()
        if self.db.one("SELECT id FROM users WHERE LOWER(email) = LOWER(?)", (info["email"],)):
            self.db.execute("UPDATE users SET last_login = ?, name = COALESCE(?, name), picture = COALESCE(?, picture) "
                            "WHERE LOWER(email) = LOWER(?)", (now, info.get("name"), info.get("picture"), info["email"]))
        else:
            self.db.execute("INSERT INTO users (email, google_id, name, picture, created_at, last_login) VALUES (?,?,?,?,?,?)",
                            (info["email"], info.get("google_id"), info.get("name"), info.get("picture"), now, now))

    def profile(self, email: str) -> dict:
        return self.db.one("SELECT name, picture FROM users WHERE LOWER(email) = LOWER(?)", (email,)) or {}

    def bootstrap_admin(self, email: str | None):
        """Fresh installs: seed the first admin from ADMIN_EMAIL when the allowlist is empty."""
        if email and not self.db.one("SELECT id FROM allowlist LIMIT 1"):
            self.db.execute("INSERT INTO allowlist (email, added_date, role) VALUES (?, ?, 'admin')",
                            (email, datetime.now().isoformat()))


def authenticate(directory: Directory):
    """before_request hook body: populate g.email / g.role / g.scope or return an error response."""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return jsonify({"error": "Missing authorization token"}), 401
    payload = decode_token(header[7:])
    if not payload or not payload.get("email"):
        return jsonify({"error": "Invalid or expired session — please sign in again"}), 401
    role = directory.role(payload["email"])
    if role not in ROLES:
        return jsonify({"error": "Your access has been revoked"}), 401
    if payload["iat"] <= directory.signed_out_at(payload["email"]):
        return jsonify({"error": "You signed out on every device. Please sign in again"}), 401
    if time.time() - payload["iat"] > RENEW_AFTER and payload.get("since"):
        g.renewed = issue_token(payload["email"], role, payload["since"])
    g.real_email, g.real_role = payload["email"], role
    g.email, g.role, g.impersonating = payload["email"], role, False
    view_as = request.headers.get("X-View-As", "").strip()
    if view_as and role == "admin" and view_as.lower() != g.email.lower():
        target_role = directory.role(view_as)
        if not target_role:
            return jsonify({"error": f"{view_as} is not on the allowlist"}), 400
        g.email, g.role, g.impersonating = view_as, target_role, True
    # users see their own portfolio; admins and guests see the family, or one member picked in the switcher
    g.owner = g.email
    g.scope = g.email if g.role == "user" else None
    portfolio = request.headers.get("X-Portfolio", "").strip()
    if g.role != "user" and portfolio and portfolio.lower() != "family":
        if not directory.role(portfolio):
            return jsonify({"error": f"{portfolio} is not a member of this family"}), 400
        g.scope = g.owner = directory.canonical_email(portfolio)
    return None


def write_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if g.role == "guest":
            return jsonify({"error": "Guests have read-only access"}), 403
        return fn(*a, **kw)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if g.real_role != "admin":
            return jsonify({"error": "Admin access required"}), 403
        return fn(*a, **kw)
    return wrapper
