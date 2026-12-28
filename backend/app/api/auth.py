import secrets
from functools import wraps

from flask import Blueprint, current_app, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from .. import immich
from ..extensions import db, limiter
from ..models import MIN_PASSWORD_LENGTH, Person

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

# Hash of a random password, burned when the username is unknown so that a
# failed login takes equally long whether or not the username exists.
# Without this, the scrypt check (~100ms) for a valid username makes the
# response measurably slower than for an unknown one — a timing oracle for
# username enumeration.
_DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32))


def current_user():
    person_id = session.get("user_id")
    if not person_id:
        return None
    person = db.session.get(Person, person_id)
    if not person or not person.has_login:
        return None
    return person


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "authentication required"}), 401
        g.user = user
        return fn(*args, **kwargs)

    return wrapper


def write_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "authentication required"}), 401
        if user.role not in ("admin", "write"):
            return jsonify({"error": "write access required"}), 403
        g.user = user
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "authentication required"}), 401
        if user.role != "admin":
            return jsonify({"error": "admin access required"}), 403
        g.user = user
        return fn(*args, **kwargs)

    return wrapper


@bp.post("/login")
@limiter.limit(lambda: current_app.config["LOGIN_RATELIMIT"])
def login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    person = Person.query.filter_by(username=username).first()
    if not person:
        # Unknown username: burn a hash check anyway so the response time
        # does not reveal which usernames exist.
        check_password_hash(_DUMMY_HASH, password)
        return jsonify({"error": "invalid credentials"}), 401
    if not person.check_password(password):
        return jsonify({"error": "invalid credentials"}), 401
    session["user_id"] = person.id
    # Persistent login: the cookie outlives the browser session and expires
    # after PERMANENT_SESSION_LIFETIME (refreshed on each request).
    session.permanent = True
    return jsonify(
        {"user": person.to_account_dict(), "immich": {"enabled": immich.enabled()}}
    )


@bp.post("/logout")
def logout():
    # clear() (not just pop("user_id")): empties the signed cookie entirely,
    # including the _permanent flag from a previous login.
    session.clear()
    return jsonify({"ok": True})


@bp.get("/me")
def me():
    user = current_user()
    return jsonify(
        {
            "user": user.to_account_dict() if user else None,
            "immich": {"enabled": immich.enabled()},
        }
    )


# Same per-IP limit as login, counted separately (own bucket per
# endpoint): a stolen session cookie must not allow unlimited online
# guessing of the current password.
@bp.put("/password")
@limiter.limit(lambda: current_app.config["LOGIN_RATELIMIT"])
def change_password():
    """Self-service password change for the logged-in person."""
    user = current_user()
    if not user:
        return jsonify({"error": "authentication required"}), 401
    data = request.get_json(silent=True) or {}
    current_password = data.get("current_password") or ""
    new_password = data.get("new_password") or ""
    if not user.check_password(current_password):
        return jsonify({"error": "current password is incorrect"}), 403
    if len(new_password) < MIN_PASSWORD_LENGTH:
        return jsonify(
            {"error": f"password must be at least {MIN_PASSWORD_LENGTH} characters"}
        ), 400
    user.set_password(new_password)
    db.session.commit()
    return jsonify({"ok": True})
