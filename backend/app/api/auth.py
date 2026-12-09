from functools import wraps

from flask import Blueprint, g, jsonify, request, session

from ..extensions import db
from ..models import MIN_PASSWORD_LENGTH, Person

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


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
def login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    person = Person.query.filter_by(username=username).first()
    if not person or not person.check_password(password):
        return jsonify({"error": "invalid credentials"}), 401
    session["user_id"] = person.id
    # Persistent login: the cookie outlives the browser session and expires
    # after PERMANENT_SESSION_LIFETIME (refreshed on each request).
    session.permanent = True
    return jsonify({"user": person.to_account_dict()})


@bp.post("/logout")
def logout():
    session.pop("user_id", None)
    return jsonify({"ok": True})


@bp.get("/me")
def me():
    user = current_user()
    return jsonify({"user": user.to_account_dict() if user else None})


@bp.put("/password")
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
