from datetime import date, datetime

from flask import Blueprint, g, jsonify, request

from ..birthdays import ensure_birthday_events
from ..extensions import db
from ..models import MIN_PASSWORD_LENGTH, ROLES, Person
from .auth import admin_required, login_required, write_required

bp = Blueprint("people", __name__, url_prefix="/api/people")


def parse_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def apply_payload(person, data):
    if "name" in data:
        person.name = (data.get("name") or "").strip()
    if "description" in data:
        person.description = data.get("description") or ""
    if "birthday" in data:
        person.birthday = parse_date(data.get("birthday"))
    if "picture_id" in data:
        person.picture_id = data.get("picture_id")


def _person_or_error(person_id):
    person = db.session.get(Person, person_id)
    if not person:
        return None, (jsonify({"error": "not found"}), 404)
    return person, None


def _admin_count():
    return Person.query.filter_by(role="admin").count()


def _has_content(person):
    """True when the person carries past content that must survive deletion.

    That is: participation in a real event or an auto-generated birthday that
    grew into a memory (has photos). Empty auto-generated birthdays do not
    count — they are derived data. Pin assignments are only labels and are
    removed with the person instead.
    """
    for event in person.events:
        if event.kind != "event_birthday" or event.pictures:
            return True
    return False


def _person_payload(person):
    data = person.to_dict(with_account=True)
    data["has_content"] = _has_content(person)
    return data


def _username_taken(username, person_id=None):
    query = Person.query.filter_by(username=username)
    if person_id:
        query = query.filter(Person.id != person_id)
    return query.first() is not None


@bp.get("")
@login_required
def list_people():
    people = Person.query.order_by(Person.name).all()
    return jsonify({"items": [_person_payload(p) for p in people]})


@bp.get("/<int:person_id>")
@login_required
def get_person(person_id):
    person, error = _person_or_error(person_id)
    if error:
        return error
    data = _person_payload(person)
    data["events"] = [e.to_dict() for e in person.events]
    return jsonify({"person": data})


@bp.post("")
@write_required
def create_person():
    data = request.get_json(silent=True) or {}
    if not (data.get("name") or "").strip():
        return jsonify({"error": "name is required"}), 400
    person = Person()
    apply_payload(person, data)
    db.session.add(person)
    db.session.commit()

    if person.birthday:
        ensure_birthday_events(datetime.now().year, person=person)

    return jsonify({"person": _person_payload(person)}), 201


@bp.put("/<int:person_id>")
@write_required
def update_person(person_id):
    person, error = _person_or_error(person_id)
    if error:
        return error
    apply_payload(person, request.get_json(silent=True) or {})
    db.session.commit()
    return jsonify({"person": _person_payload(person)})


@bp.delete("/<int:person_id>")
@write_required
def delete_person(person_id):
    person, error = _person_or_error(person_id)
    if error:
        return error
    if person.has_login:
        # Deleting a person with a login also removes the account.
        if g.user.role != "admin":
            return jsonify({"error": "admin access required"}), 403
        if person.id == g.user.id:
            return jsonify({"error": "you cannot delete your own account"}), 400
        if person.role == "admin" and _admin_count() <= 1:
            return jsonify({"error": "cannot delete the last admin"}), 400
    if _has_content(person):
        return (
            jsonify(
                {
                    "error": (
                        "person has events, photos or pins and cannot be deleted; "
                        "deactivate the account instead to keep the past content"
                    )
                }
            ),
            409,
        )
    for event in list(person.events):
        if event.kind == "event_birthday":
            db.session.delete(event)
    for pin in list(person.assigned_pins):
        pin.people.remove(person)
    db.session.delete(person)
    db.session.commit()
    return jsonify({"ok": True})


# --- Account management (admin only) ---------------------------------------


@bp.post("/<int:person_id>/account")
@admin_required
def create_account(person_id):
    person, error = _person_or_error(person_id)
    if error:
        return error
    if person.has_login:
        return jsonify({"error": "account already exists"}), 400

    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    role = data.get("role")
    if not username:
        return jsonify({"error": "username is required"}), 400
    if _username_taken(username):
        return jsonify({"error": "username is already taken"}), 400
    if role not in ROLES:
        return jsonify({"error": "invalid role"}), 400
    if len(password) < MIN_PASSWORD_LENGTH:
        return jsonify(
            {"error": f"password must be at least {MIN_PASSWORD_LENGTH} characters"}
        ), 400

    person.username = username
    person.role = role
    person.set_password(password)
    db.session.commit()
    return jsonify({"person": _person_payload(person)}), 201


@bp.put("/<int:person_id>/account")
@admin_required
def update_account(person_id):
    person, error = _person_or_error(person_id)
    if error:
        return error
    if not person.has_login:
        return jsonify({"error": "person has no account"}), 404

    data = request.get_json(silent=True) or {}
    if "username" in data:
        username = (data.get("username") or "").strip()
        if not username:
            return jsonify({"error": "username is required"}), 400
        if _username_taken(username, person_id=person.id):
            return jsonify({"error": "username is already taken"}), 400
        person.username = username
    if "role" in data:
        role = data.get("role")
        if role not in ROLES:
            return jsonify({"error": "invalid role"}), 400
        if person.id == g.user.id and role != person.role:
            return jsonify({"error": "you cannot change your own role"}), 400
        if person.role == "admin" and role != "admin" and _admin_count() <= 1:
            return jsonify({"error": "cannot demote the last admin"}), 400
        person.role = role

    db.session.commit()
    return jsonify({"person": _person_payload(person)})


@bp.put("/<int:person_id>/account/password")
@admin_required
def reset_account_password(person_id):
    person, error = _person_or_error(person_id)
    if error:
        return error
    if not person.has_login:
        return jsonify({"error": "person has no account"}), 404

    data = request.get_json(silent=True) or {}
    password = data.get("password") or ""
    if len(password) < MIN_PASSWORD_LENGTH:
        return jsonify(
            {"error": f"password must be at least {MIN_PASSWORD_LENGTH} characters"}
        ), 400

    person.set_password(password)
    db.session.commit()
    return jsonify({"person": _person_payload(person)})


@bp.delete("/<int:person_id>/account")
@admin_required
def remove_account(person_id):
    person, error = _person_or_error(person_id)
    if error:
        return error
    if not person.has_login:
        return jsonify({"error": "person has no account"}), 404
    if person.id == g.user.id:
        return jsonify({"error": "you cannot remove your own login"}), 400
    if person.role == "admin" and _admin_count() <= 1:
        return jsonify({"error": "cannot remove the last admin"}), 400

    person.username = None
    person.password_hash = None
    person.role = None
    db.session.commit()
    return jsonify({"person": _person_payload(person)})
