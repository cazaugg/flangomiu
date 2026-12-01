"""Create the initial admin and optional guest account from environment variables.

Accounts live on the person table: every login is a person with a
username, password and role. This is safe to run on every container
start: existing accounts are never modified, nothing is dropped, and
nothing runs unless a password is provided.

Usage:
    ADMIN_USERNAME=admin ADMIN_PASSWORD=... python -m app.bootstrap

Optional read-only account:
    GUEST_USERNAME=gast GUEST_PASSWORD=...
"""

import os
import sys

from . import create_app
from .extensions import db
from .models import MIN_PASSWORD_LENGTH, Person


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _ensure_account(username: str, password: str, role: str) -> bool:
    """Create the account when missing. Returns True when an account was created."""
    existing = Person.query.filter_by(username=username).first()
    if existing is not None:
        print(f"bootstrap: account '{username}' already exists, left unchanged")
        return False

    if len(password) < MIN_PASSWORD_LENGTH:
        raise SystemExit(
            f"bootstrap: password for '{username}' must be at least "
            f"{MIN_PASSWORD_LENGTH} characters"
        )

    person = Person(name=username, username=username, role=role)
    person.set_password(password)
    db.session.add(person)
    print(f"bootstrap: created account '{username}' (role: {role})")
    return True


def bootstrap() -> int:
    admin_username = _env("ADMIN_USERNAME") or "admin"
    admin_password = _env("ADMIN_PASSWORD")
    guest_username = _env("GUEST_USERNAME")
    guest_password = _env("GUEST_PASSWORD")

    if not admin_password and not guest_password:
        print("bootstrap: no ADMIN_PASSWORD/GUEST_PASSWORD set, nothing to do")
        return 0

    app = create_app()
    with app.app_context():
        created = False
        if admin_password:
            created |= _ensure_account(admin_username, admin_password, "admin")
        else:
            print("bootstrap: ADMIN_PASSWORD not set, no admin account created")
        if guest_password:
            created |= _ensure_account(guest_username or "gast", guest_password, "read")
        if created:
            db.session.commit()
    return 0


if __name__ == "__main__":
    sys.exit(bootstrap())
