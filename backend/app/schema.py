"""Merge the legacy `user` table into `person`.

Flangomiu does not use Alembic: tables are created with db.create_all(),
which never alters existing tables. Databases created before accounts
lived on the person table still have a separate `user` table. This
module migrates such a database once, on startup, in a single
transaction:

- `person` gains the username / password_hash / role columns
- every `user` row is copied onto its person; accounts without a person
  get a new person named after the username
- `pin.user_id` becomes `pin.person_id`
- the bootstrap admin (ADMIN_USERNAME, default "admin") keeps admin rights
- the old `user` table is dropped
- the dead legacy `pin.user_id` column is removed — including on
  databases that were already migrated before this cleanup existed
- the former pin owner moves into `pin_people`, then `pin.person_id` is
  dropped as well

Fresh databases already match the current models and are left alone.
"""

import os
import sqlite3

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

# SQLite added ALTER TABLE ... DROP COLUMN in 3.35. On older engines the
# dead column simply stays (it is never read or written).
DROP_COLUMN_MIN_SQLITE = (3, 35, 0)

# Replacement pin table when pin.user_id must be dropped but its legacy
# FOREIGN KEY clause blocks ALTER TABLE ... DROP COLUMN.
PIN_TABLE_WITHOUT_USER_ID = """
CREATE TABLE pin_migrated (
    id INTEGER NOT NULL,
    author VARCHAR(255),
    text TEXT,
    image_id INTEGER,
    created_at DATETIME,
    updated_at DATETIME,
    person_id INTEGER,
    PRIMARY KEY (id),
    FOREIGN KEY(person_id) REFERENCES person (id),
    FOREIGN KEY(image_id) REFERENCES picture (id)
)
"""

# Replacement pin table once the former owner moved into pin_people.
PIN_TABLE_WITHOUT_PERSON_ID = """
CREATE TABLE pin_migrated (
    id INTEGER NOT NULL,
    author VARCHAR(255),
    text TEXT,
    image_id INTEGER,
    created_at DATETIME,
    updated_at DATETIME,
    PRIMARY KEY (id),
    FOREIGN KEY(image_id) REFERENCES picture (id)
)
"""


def _columns(connection, table):
    return {row[1] for row in connection.execute(text(f"PRAGMA table_info({table})"))}


def _drop_dead_pin_user_id(connection) -> None:
    """Remove the legacy pin.user_id column once pin.person_id exists."""
    pin_columns = _columns(connection, "pin")
    if "user_id" not in pin_columns or "person_id" not in pin_columns:
        return
    if sqlite3.sqlite_version_info < DROP_COLUMN_MIN_SQLITE:
        return
    try:
        connection.execute(text("ALTER TABLE pin DROP COLUMN user_id"))
    except OperationalError as error:
        if "foreign key definition" not in str(error):
            raise
        # Legacy databases declare pin.user_id with a FOREIGN KEY clause,
        # and SQLite refuses to drop a column used in a foreign key
        # definition. Rebuild the table without the dead column instead
        # (SQLite's classic 12-step ALTER TABLE).
        connection.execute(text(PIN_TABLE_WITHOUT_USER_ID))
        connection.execute(
            text(
                "INSERT INTO pin_migrated "
                "(id, author, text, image_id, created_at, updated_at, person_id) "
                "SELECT id, author, text, image_id, created_at, updated_at, person_id FROM pin"
            )
        )
        connection.execute(text("DROP TABLE pin"))
        connection.execute(text("ALTER TABLE pin_migrated RENAME TO pin"))
    print("schema: dropped legacy pin.user_id column")


def _migrate_pin_people(connection) -> None:
    """Move a legacy pin owner into pin_people, then drop pin.person_id."""
    if "person_id" not in _columns(connection, "pin"):
        return
    connection.execute(
        text(
            "INSERT OR IGNORE INTO pin_people (pin_id, person_id) "
            "SELECT id, person_id FROM pin WHERE person_id IS NOT NULL"
        )
    )
    if sqlite3.sqlite_version_info < DROP_COLUMN_MIN_SQLITE:
        return
    try:
        connection.execute(text("ALTER TABLE pin DROP COLUMN person_id"))
    except OperationalError as error:
        if "foreign key definition" not in str(error):
            raise
        # The legacy column is part of a FOREIGN KEY definition, which
        # SQLite refuses to drop. Rebuild the table without it.
        connection.execute(text(PIN_TABLE_WITHOUT_PERSON_ID))
        connection.execute(
            text(
                "INSERT INTO pin_migrated "
                "(id, author, text, image_id, created_at, updated_at) "
                "SELECT id, author, text, image_id, created_at, updated_at FROM pin"
            )
        )
        connection.execute(text("DROP TABLE pin"))
        connection.execute(text("ALTER TABLE pin_migrated RENAME TO pin"))
    print("schema: moved pin owners into pin_people and dropped pin.person_id")


def _ensure_event_privacy(connection) -> None:
    """Add the private-task columns to databases created before them."""
    event_columns = _columns(connection, "event")
    if "is_private" not in event_columns:
        connection.execute(
            text("ALTER TABLE event ADD COLUMN is_private BOOLEAN NOT NULL DEFAULT 0")
        )
    if "owner_id" not in event_columns:
        connection.execute(text("ALTER TABLE event ADD COLUMN owner_id INTEGER REFERENCES person(id)"))


def ensure_schema(db) -> None:
    with db.engine.begin() as connection:
        # This migration is independent of the user/person merge below.
        _ensure_event_privacy(connection)

        if "username" in _columns(connection, "person"):
            # Already migrated: only the pin cleanup may be pending.
            _drop_dead_pin_user_id(connection)
            _migrate_pin_people(connection)
            return

        # Old database shape: add the account columns to person.
        connection.execute(text("ALTER TABLE person ADD COLUMN username VARCHAR(80)"))
        connection.execute(text("ALTER TABLE person ADD COLUMN password_hash VARCHAR(255)"))
        connection.execute(text("ALTER TABLE person ADD COLUMN role VARCHAR(16)"))

        users = []
        migrate_pins = False
        if _columns(connection, "user"):
            users = connection.execute(
                text(
                    "SELECT id, person_id, username, password_hash, write_access "
                    "FROM user ORDER BY id"
                )
            ).fetchall()
            pin_columns = _columns(connection, "pin")
            if "user_id" in pin_columns and "person_id" not in pin_columns:
                connection.execute(
                    text("ALTER TABLE pin ADD COLUMN person_id INTEGER REFERENCES person(id)")
                )
            migrate_pins = "person_id" in _columns(connection, "pin")

        for user_id, person_id, username, password_hash, write_access in users:
            role = "write" if write_access else "read"
            if person_id is None:
                # Account without a person: create one named after the username.
                connection.execute(
                    text(
                        "INSERT INTO person (name, description, username, password_hash, role) "
                        "VALUES (:name, '', :username, :password_hash, :role)"
                    ),
                    {
                        "name": username,
                        "username": username,
                        "password_hash": password_hash,
                        "role": role,
                    },
                )
                person_id = connection.execute(text("SELECT last_insert_rowid()")).scalar_one()
            else:
                connection.execute(
                    text(
                        "UPDATE person SET username = :username, "
                        "password_hash = :password_hash, role = :role WHERE id = :person_id"
                    ),
                    {
                        "username": username,
                        "password_hash": password_hash,
                        "role": role,
                        "person_id": person_id,
                    },
                )
            if migrate_pins:
                connection.execute(
                    text("UPDATE pin SET person_id = :person_id WHERE user_id = :user_id"),
                    {"person_id": person_id, "user_id": user_id},
                )

        _drop_dead_pin_user_id(connection)
        _migrate_pin_people(connection)

        if users:
            # The bootstrap admin account keeps its admin role.
            admin_username = (os.environ.get("ADMIN_USERNAME") or "admin").strip() or "admin"
            connection.execute(
                text("UPDATE person SET role = 'admin' WHERE username = :username"),
                {"username": admin_username},
            )
            connection.execute(text("DROP TABLE user"))
            print("schema: merged user accounts into the person table")
