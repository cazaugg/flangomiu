import os
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
REPO_DIR = os.path.dirname(BASE_DIR)

# All persistent state (SQLite database and uploaded pictures) lives in one
# directory so a single volume/bind mount is enough to back everything up.
DATA_DIR = os.path.abspath(
    os.environ.get("DATA_DIR") or os.path.join(BASE_DIR, "instance")
)
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")

# Built frontend (served by Flask in production). Absent during development.
FRONTEND_DIST = os.path.abspath(
    os.environ.get("FRONTEND_DIST") or os.path.join(REPO_DIR, "frontend", "dist")
)

APP_ENV = (os.environ.get("APP_ENV") or "development").strip().lower()
IS_PRODUCTION = APP_ENV in {"production", "prod"}


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _secret_key() -> str:
    value = (os.environ.get("SECRET_KEY") or "").strip()
    if value:
        return value
    if IS_PRODUCTION:
        raise RuntimeError(
            "SECRET_KEY must be set when APP_ENV=production. "
            "Generate one with: python -c 'import secrets; print(secrets.token_hex(32))'"
        )
    return "dev-secret-change-me"


def _app_version() -> str:
    """Release version from APP_VERSION or the repository's VERSION file."""
    value = (os.environ.get("APP_VERSION") or "").strip()
    if value:
        return value
    try:
        with open(os.path.join(REPO_DIR, "VERSION"), encoding="utf-8") as fh:
            version = fh.read().strip()
        if version:
            return version
    except OSError:
        pass
    return "0.0.0-dev"


def _git_sha() -> str:
    """Commit hash supplied at build/runtime; 'unknown' when absent."""
    return (os.environ.get("GIT_SHA") or "").strip() or "unknown"


def _immich_url() -> str:
    """Base URL of the Immich instance, without trailing slash or /api.

    A bare hostname (no scheme) defaults to https://.
    """
    value = (os.environ.get("IMMICH_URL") or "").strip().rstrip("/")
    if value and "://" not in value:
        value = f"https://{value}"
    if value.lower().endswith("/api"):
        value = value[:-4].rstrip("/")
    return value


def _immich_api_key() -> str:
    """Immich API key from IMMICH_API_KEY_FILE (wins) or IMMICH_API_KEY."""
    file_path = (os.environ.get("IMMICH_API_KEY_FILE") or "").strip()
    if file_path:
        try:
            with open(file_path, encoding="utf-8") as fh:
                return fh.read().strip()
        except OSError:
            return ""
    return (os.environ.get("IMMICH_API_KEY") or "").strip()


class Config:
    APP_ENV = APP_ENV
    IS_PRODUCTION = IS_PRODUCTION
    APP_VERSION = _app_version()
    GIT_SHA = _git_sha()

    SECRET_KEY = _secret_key()
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or (
        "sqlite:///" + os.path.join(DATA_DIR, "flagomiu.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    DATA_DIR = DATA_DIR
    UPLOAD_FOLDER = UPLOAD_DIR
    FRONTEND_DIST = FRONTEND_DIST

    # Same-origin deployment needs no CORS at all; only enable it when the
    # origins are configured explicitly (comma separated). create_app
    # rejects wildcards: the API is cookie-authenticated, and reflecting
    # arbitrary origins with credentials is never safe.
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.environ.get("CORS_ORIGINS", "").split(",")
        if origin.strip()
    ]

    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_UPLOAD_MB", "32")) * 1024 * 1024

    # Optional Immich integration: when both are set, users can pick pictures
    # from a central Immich instance. Pictures are referenced live through the
    # backend proxy, never copied or modified.
    IMMICH_URL = _immich_url()
    IMMICH_API_KEY = _immich_api_key()
    # Verify Immich's TLS certificate. Default true; set false only for
    # instances using a self-signed/local-CA certificate the runtime does not trust.
    IMMICH_VERIFY_SSL = env_bool("IMMICH_VERIFY_SSL", True)

    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = env_bool("SESSION_COOKIE_SECURE", IS_PRODUCTION)

    # Login persistence: with a permanent session the cookie survives browser
    # restarts and is refreshed on each request (sliding window).
    SESSION_LIFETIME_DAYS = int(os.environ.get("SESSION_LIFETIME_DAYS", "30"))
    PERMANENT_SESSION_LIFETIME = timedelta(days=SESSION_LIFETIME_DAYS)

    # Brute-force protection for the auth-sensitive endpoints, login and
    # password change: stacked per-IP limits (burst + slow drip) in one
    # comma separated string. Each route counts its own attempts.
    # remote_addr must be the real client IP: keep a reverse proxy in front
    # (TRUST_PROXY), or a forged X-Forwarded-For would bypass the limit.
    LOGIN_RATELIMIT = os.environ.get("LOGIN_RATELIMIT", "5 per minute, 30 per hour").strip()

    PREFERRED_URL_SCHEME = "https" if IS_PRODUCTION else "http"

    # Trust one reverse proxy hop (Coolify/Traefik) for scheme and client IP.
    TRUST_PROXY = env_bool("TRUST_PROXY", IS_PRODUCTION)

    JSON_SORT_KEYS = False
