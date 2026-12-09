"""Create the initial admin and optional guest account.

Accounts live on the person table: every login is a person with a
username, password and role. This is safe to run on every container
start: existing accounts are never modified, nothing is dropped, and
nothing runs unless a password is provided.

Passwords come from a file, never from a plain env var: env values are
visible via `docker inspect` and in /proc for the lifetime of the
container. In production (APP_ENV=production) the plain vars are
refused outright; outside production they still work for convenience.

Usage:
    ADMIN_USERNAME=admin ADMIN_PASSWORD_FILE=/path/to/secret python -m app.bootstrap

Optional read-only account:
    GUEST_USERNAME=gast GUEST_PASSWORD_FILE=/path/to/secret
"""

import os
import sys

from . import create_app
from .config import IS_PRODUCTION
from .extensions import db
from .models import MIN_PASSWORD_LENGTH, Person


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _read_secret(name: str) -> str:
    """Password for the ADMIN/GUEST account from `<name>_FILE` or `<name>`.

    The file variant wins: its content never shows up in `docker inspect`
    or /proc. In production the plain env var is refused outright.

    A missing file is not an error: the file may be deleted after the first
    start (see README), or an optional account (guest) may never have had
    one. Bootstrap is idempotent and never modifies existing accounts, so
    there is simply no password to apply. Other read errors (e.g. missing
    permissions) still abort loudly.
    """
    file_path = _env(f"{name}_FILE")
    if file_path:
        try:
            with open(file_path, encoding="utf-8") as fh:
                return fh.read().strip()
        except FileNotFoundError:
            print(
                f"bootstrap: {name}_FILE {file_path!r} not found, skipping {name}",
                file=sys.stderr,
            )
            return ""
        except OSError as error:
            raise SystemExit(
                f"bootstrap: cannot read {name}_FILE {file_path!r}: {error}"
            ) from error
    plain = _env(name)
    if plain and IS_PRODUCTION:
        raise SystemExit(
            f"bootstrap: {name} via env is not allowed when APP_ENV=production "
            f"(env values are visible in 'docker inspect'). "
            f"Put the password in a file and set {name}_FILE instead."
        )
    return plain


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
    admin_password = _read_secret("ADMIN_PASSWORD")
    guest_username = _env("GUEST_USERNAME")
    guest_password = _read_secret("GUEST_PASSWORD")

    if not admin_password and not guest_password:
        print("bootstrap: no ADMIN_PASSWORD_FILE/GUEST_PASSWORD_FILE given, nothing to do")
        return 0

    app = create_app()
    with app.app_context():
        created = False
        if admin_password:
            created |= _ensure_account(admin_username, admin_password, "admin")
        else:
            print("bootstrap: no admin password given, no admin account created")
        if guest_password:
            created |= _ensure_account(guest_username or "gast", guest_password, "read")
        if created:
            db.session.commit()
    return 0


if __name__ == "__main__":
    sys.exit(bootstrap())
