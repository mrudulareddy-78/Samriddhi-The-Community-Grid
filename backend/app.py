"""Flask application factory."""
import logging
import threading
import time

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from .blockchain import chain
from .config import Config
from .db import WRITE_LOCK, close_db, connect, init_schema
from .evidence import pinner
from .utils import ApiError

log = logging.getLogger("samriddhi")


def create_app(start_background=False, auto_seed=True):
    app = Flask(__name__, static_folder=None)
    app.config["SECRET_KEY"] = Config.secret_key()
    app.config["MAX_CONTENT_LENGTH"] = (Config.MAX_UPLOAD_MB * Config.MAX_FILES_PER_REQUEST + 2) * 1024 * 1024
    app.json.sort_keys = False

    conn = connect()
    init_schema(conn)
    if auto_seed and conn.execute("SELECT COUNT(*) n FROM users").fetchone()["n"] == 0:
        from .seed import seed
        log.info("Empty database – loading demonstration data …")
        seed(conn)
    conn.close()

    chain.configure_from_env()

    from .routes.core import bp as core_bp
    from .routes.governance import bp as gov_bp
    from .routes.incidents import bp as inc_bp
    for bp in (core_bp, inc_bp, gov_bp):
        app.register_blueprint(bp, url_prefix="/api")
    app.teardown_appcontext(close_db)

    @app.errorhandler(ApiError)
    def _api_error(e):
        body = {"ok": False, "error": e.message}
        if e.details:
            body["details"] = e.details
        return jsonify(body), e.status

    @app.errorhandler(RequestEntityTooLarge)
    def _too_large(_e):
        return jsonify({"ok": False, "error": f"Upload too large (max {Config.MAX_UPLOAD_MB} MB per file)"}), 413

    @app.errorhandler(HTTPException)
    def _http(e):
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": e.description}), e.code
        return e

    @app.errorhandler(Exception)
    def _unhandled(e):
        log.exception("Unhandled error")
        return jsonify({"ok": False, "error": "Internal server error – see server console"}), 500

    @app.after_request
    def _headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        if not request.path.startswith("/api/evidence"):
            resp.headers.setdefault("Content-Security-Policy",
                                    "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                                    "script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        if request.path.startswith("/api/"):
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    @app.get("/api/health")
    def health():
        from .ai.classifier import ai_status
        return jsonify({"ok": True, "service": "samriddhi", "chain": chain.status()["mode"],
                        "ai": ai_status()["active_engine"]})

    @app.get("/")
    def index():
        return send_from_directory(Config.FRONTEND_DIR, "index.html")

    @app.get("/<path:path>")
    def static_files(path):
        if path.startswith("api/"):
            return jsonify({"ok": False, "error": "Not found"}), 404
        full = Config.FRONTEND_DIR / path
        if full.is_file():
            return send_from_directory(Config.FRONTEND_DIR, path)
        return send_from_directory(Config.FRONTEND_DIR, "index.html")

    if start_background and Config.BACKGROUND_WORKERS:
        start_workers()
    return app


_started = False


def start_workers():
    global _started
    if _started:
        return
    _started = True

    def sla_loop():
        from .sla import check_sla
        while True:
            try:
                c = connect()
                with WRITE_LOCK:
                    res = check_sla(c)
                    c.commit()
                if res["new_breaches"] or res["new_escalations"]:
                    log.info("SLA engine: %s", res)
                c.close()
            except Exception:
                log.exception("SLA engine error")
            time.sleep(Config.SLA_CHECK_INTERVAL)

    threading.Thread(target=sla_loop, daemon=True, name="sla-engine").start()

    from .ai.classifier import clip_dependencies_installed, clip_engine
    if Config.AI_MODE != "heuristic" and clip_dependencies_installed():
        # preload CLIP in the background so the first analysis is fast (download on first run)
        threading.Thread(target=clip_engine.available, daemon=True, name="clip-preload").start()
    chain.start_worker()
    pinner.start()
