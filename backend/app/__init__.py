import mimetypes
import os

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import Config
from .extensions import cors, db, limiter
from .media import InvalidImage

IMMUTABLE = "public, max-age=31536000, immutable"
NO_CACHE = "no-cache"

# Content Security Policy for the app shell. The app is same-origin
# throughout (scripts, styles, images, API); Google Fonts is the one
# external resource: styles from fonts.googleapis.com, files from
# fonts.gstatic.com. No inline scripts or styles anywhere in the build.
CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' blob: data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)

# The production image (python-slim) ships no /etc/mime.types, so Flask would
# otherwise serve the PWA manifest as application/octet-stream.
mimetypes.add_type("application/manifest+json", ".webmanifest")


def _register_frontend(app: Flask) -> None:
    """Serve the built Vue app (including PWA files) when a dist folder exists."""
    dist = app.config.get("FRONTEND_DIST") or ""
    if not os.path.isfile(os.path.join(dist, "index.html")):
        return

    def _send(filename: str, cache_control: str):
        response = send_from_directory(dist, filename)
        response.headers["Cache-Control"] = cache_control
        return response

    def _index():
        # The app shell and the service worker must never be cached hard,
        # otherwise a new deployment would not reach installed PWAs.
        return _send("index.html", NO_CACHE)

    @app.get("/")
    def frontend_index():
        return _index()

    @app.get("/<path:filename>")
    def frontend_asset(filename: str):
        if filename == "api" or filename.startswith("api/"):
            abort(404)
        if os.path.isfile(os.path.join(dist, filename)):
            cache = IMMUTABLE if filename.startswith("assets/") else NO_CACHE
            return _send(filename, cache)
        # Vue Router uses history mode: unknown paths render the app shell.
        return _index()


# Methods that change state. Browsers always send an Origin header on
# these (and have for ~15 years), so a mutating request without one is
# not a browser: curl, the test suite or the docker healthcheck.
MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _register_api_guard(app: Flask) -> None:
    """Reject cross-site browser requests against the API (CSRF defense).

    SameSite=Lax already stops modern browsers from attaching the session
    cookie to cross-site requests. This closes the gaps that remain
    without it:

    - browsers too old for SameSite: a cross-site form/fetch POST,
    - pages on a sibling subdomain (same site, but a foreign origin),
    - cross-site top-level navigations to the two GETs that write
      birthday events (/api/diary, /api/calendar) — navigations carry
      the cookie even under SameSite=Lax.

    The browser's own statement is trusted: Origin and Sec-Fetch-* are
    forbidden headers, client-side JavaScript cannot forge or strip
    them. Mutating requests must carry the app's own Origin; requests
    whose Sec-Fetch-Site names another site may only come from an
    explicitly configured origin (CORS_ORIGINS, for a split frontend).
    Requests without these headers are not browsers and pass untouched.

    Residual: pre-Sec-Fetch browsers (Safari < 16.4) on a cross-site
    navigation to the writing GETs are indistinguishable from curl.
    Mutations are fully covered — Origin is sent by every browser that
    can submit a form.
    """

    @app.before_request
    def _reject_cross_site_requests():
        path = request.path
        if not (path == "/api" or path.startswith("/api/")):
            return None

        allowed_origins = {request.host_url.rstrip("/")}
        allowed_origins.update(
            origin.rstrip("/") for origin in app.config.get("CORS_ORIGINS") or []
        )

        fetch_site = request.headers.get("Sec-Fetch-Site")
        if fetch_site in ("same-site", "cross-site"):
            # The browser itself says the request was initiated from
            # another site. Only a configured origin may do that — and a
            # navigation (which sends no Origin) never may.
            origin = request.headers.get("Origin")
            if origin is None or origin.rstrip("/") not in allowed_origins:
                return jsonify({"error": "cross-site requests are not allowed"}), 403
            return None

        if request.method in MUTATING_METHODS:
            origin = request.headers.get("Origin")
            if origin is not None and origin.rstrip("/") not in allowed_origins:
                return jsonify({"error": "cross-site requests are not allowed"}), 403
        return None


def create_app(config_object=Config):
    app = Flask(__name__, instance_relative_config=False)
    app.config.from_object(config_object)

    if app.config.get("TRUST_PROXY"):
        app.wsgi_app = ProxyFix(
            app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1, x_prefix=1
        )

    os.makedirs(app.config["DATA_DIR"], exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    limiter.init_app(app)
    cors_origins = app.config.get("CORS_ORIGINS") or []
    if any(origin.strip().lower() in ("*", "all") for origin in cors_origins):
        raise RuntimeError(
            "CORS_ORIGINS must list explicit origins (e.g. http://localhost:5173): "
            "'*' is not supported because the API uses cookie authentication."
        )
    if cors_origins:
        cors.init_app(
            app,
            resources={r"/api/*": {"origins": cors_origins}},
            supports_credentials=True,
        )

    if bool((app.config.get("IMMICH_URL") or "").strip()) != bool(
        (app.config.get("IMMICH_API_KEY") or "").strip()
    ):
        app.logger.warning(
            "Immich integration disabled: set both IMMICH_URL and IMMICH_API_KEY"
        )

    from .api import BLUEPRINTS

    for bp in BLUEPRINTS:
        app.register_blueprint(bp)

    _register_api_guard(app)

    @app.errorhandler(429)
    def rate_limited(_error):
        # flask-limiter raises RateLimitExceeded (429); answer in the JSON
        # error shape the frontend expects instead of an HTML error page.
        return jsonify({"error": "too many attempts; please try again later"}), 429

    @app.errorhandler(InvalidImage)
    def invalid_image(error):
        # store_picture rejects uploads that do not decode as an allowed
        # image format; surface that as a JSON 400.
        return jsonify({"error": str(error)}), 400

    @app.after_request
    def security_headers(response):
        # Defense in depth for the app shell and API responses alike.
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Content-Security-Policy", CSP)
        # HSTS only makes sense over TLS; the header would be ignored
        # anyway on plain HTTP.
        if request.is_secure:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/api/version")
    def version():
        return jsonify(
            {
                "version": app.config.get("APP_VERSION") or "0.0.0-dev",
                "commit": app.config.get("GIT_SHA") or "unknown",
            }
        )

    _register_frontend(app)

    with app.app_context():
        from . import models  # noqa: F401

        db.create_all()

        from .schema import ensure_schema

        ensure_schema(db)

    return app
