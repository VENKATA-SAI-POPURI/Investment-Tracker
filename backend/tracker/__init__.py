"""Investment Tracker API (v2)."""
from __future__ import annotations

import gzip
import os
import threading
import time
import traceback

# "Today" is the owner's day, not the server's: hosts run on UTC, where it is still yesterday until 5:30 am in India
# (which moved due dates, holding periods and the 1 April change of financial year by a day).
os.environ["TZ"] = os.environ.get("APP_TIMEZONE") or "Asia/Kolkata"
if hasattr(time, "tzset"):      # not on Windows, where the PC's own clock is already local
    time.tzset()

from flask import Flask, g, jsonify, request
from flask_cors import CORS

from .db import Database, connect_from_env
from .ledger import Forbidden, Ledger, NotFound, ValidationError
from .migrations import run_migrations
from .security import Directory, authenticate, jwt_secret
from .services import Services

DEFAULT_ORIGINS = [
    "http://localhost:4200",
    "http://127.0.0.1:4200",
    "https://my-investment-tracker.netlify.app",
]
# The scheduled jobs (market scan, daily digest) authenticate with their own token (X-Job-Token), not a user session
MAX_UPLOAD = 30 * 1024 * 1024      # the largest statement or backup accepted; unlimited requests could fill the server's memory
MAX_PUBLIC = 16 * 1024             # before anybody has signed in
PUBLIC_PATHS = {"/api/ping", "/api/auth/google-login", "/api/jobs/market-scan", "/api/jobs/daily-digest"}


def create_app(db: Database | None = None) -> Flask:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(base_dir, ".env"))
    except ImportError:
        pass

    app = Flask(__name__)
    app.json.sort_keys = False
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD
    if len(jwt_secret()) < 32:
        print("[auth] JWT_SECRET is short; use at least 32 random characters")
    given, db = db, db or connect_from_env(base_dir)
    run_migrations(db)

    directory = Directory(db)
    directory.bootstrap_admin(os.environ.get("ADMIN_EMAIL"))
    ledger = Ledger(db)
    app.extensions.update(db=db, directory=directory, ledger=ledger, services=Services(ledger))

    extra = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
    CORS(app, resources={r"/api/*": {"origins": DEFAULT_ORIGINS + extra}},
         allow_headers=["Authorization", "Content-Type", "X-View-As", "X-Portfolio"], expose_headers=["X-Session-Token"],
         max_age=7200)      # the browser asks once whether the app may call this address, not before every call

    @app.before_request
    def guard():
        if not request.path.startswith("/api/") or request.method == "OPTIONS" or request.path in PUBLIC_PATHS:
            request.max_content_length = MAX_PUBLIC
            return None
        return authenticate(directory)

    @app.after_request
    def protect(resp):
        # Answers are private money data: never stored by a browser or proxy, never shown as a page or inside one
        resp.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                             "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
                             "Strict-Transport-Security": "max-age=31536000"})
        if g.get("renewed") and resp.status_code < 400:
            resp.headers["X-Session-Token"] = g.renewed
        return resp

    @app.after_request
    def compress(resp):
        # JSON payloads (the portfolio is ~200 KB) shrink 5-10x; most of the wait on a phone is transfer
        if (resp.status_code < 300 and resp.mimetype == "application/json" and not resp.direct_passthrough
                and "gzip" in request.headers.get("Accept-Encoding", "").lower() and "Content-Encoding" not in resp.headers):
            raw = resp.get_data()
            if len(raw) > 1400:
                resp.set_data(gzip.compress(raw, compresslevel=5))
                resp.headers["Content-Encoding"] = "gzip"
                resp.headers["Content-Length"] = str(len(resp.get_data()))
                resp.vary.add("Accept-Encoding")
        return resp

    @app.get("/api/ping")
    def ping():
        return jsonify({"ok": True, "version": 2})

    @app.errorhandler(ValidationError)
    def bad_request(e):
        return jsonify({"error": str(e)}), 400

    @app.errorhandler(NotFound)
    def not_found(e):
        return jsonify({"error": str(e)}), 404

    @app.errorhandler(Forbidden)
    def forbidden(e):
        return jsonify({"error": str(e) or "Not allowed"}), 403

    @app.errorhandler(404)
    def route_missing(_e):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(413)
    def too_large(_e):
        return jsonify({"error": "That file is too large (30 MB at most)"}), 413

    @app.errorhandler(405)
    def method_missing(_e):
        return jsonify({"error": "Method not allowed"}), 405

    @app.errorhandler(Exception)
    def crash(e):
        traceback.print_exc()
        return jsonify({"error": "Something went wrong on the server. Please try again."}), 500

    from .api import (activity_api, analytics_api, auth_api, buckets_api, family_api, forecast_api, household_api, ledger_api,
                      markets_api, overview_api, reports_api, smart_api, start_api)
    for bp in (auth_api.bp, ledger_api.bp, analytics_api.bp, reports_api.bp, markets_api.bp, forecast_api.bp,
               overview_api.bp, activity_api.bp, family_api.bp, smart_api.bp, start_api.bp, buckets_api.bp, household_api.bp):
        app.register_blueprint(bp, url_prefix="/api")
    if given is None:
        threading.Thread(target=app.extensions["services"].warm, name="warm", daemon=True).start()
    return app
