"""The legacy `user` table must merge into `person` on startup."""

import sqlite3

from werkzeug.security import generate_password_hash

from app import create_app
from app.config import Config

OLD_SCHEMA = """
CREATE TABLE person (
    id INTEGER NOT NULL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    birthday DATE,
    picture_id INTEGER
);
CREATE TABLE user (
    id INTEGER NOT NULL PRIMARY KEY,
    person_id INTEGER,
    username VARCHAR(80) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    write_access BOOLEAN
);
CREATE TABLE pin (
    id INTEGER NOT NULL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    author VARCHAR(255),
    text TEXT,
    image_id INTEGER,
    created_at DATETIME,
    updated_at DATETIME
);
"""

# The real legacy schema declared pin.user_id with a table-level FOREIGN KEY
# clause (SQLAlchemy renders db.ForeignKey that way), which SQLite's
# DROP COLUMN refuses to touch. This variant reproduces that shape.
OLD_SCHEMA_WITH_PIN_FK = """
CREATE TABLE person (
    id INTEGER NOT NULL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    birthday DATE,
    picture_id INTEGER
);
CREATE TABLE user (
    id INTEGER NOT NULL PRIMARY KEY,
    person_id INTEGER,
    username VARCHAR(80) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    write_access BOOLEAN
);
CREATE TABLE pin (
    id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    author VARCHAR(255),
    text TEXT,
    image_id INTEGER,
    created_at DATETIME,
    updated_at DATETIME,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES user (id)
);
"""


def _legacy_database(tmp_path, pin_fk=False):
    """Create a pre-merge database: linked account, orphan account, one pin."""
    db_path = tmp_path / "legacy.db"
    connection = sqlite3.connect(db_path)
    connection.executescript(OLD_SCHEMA_WITH_PIN_FK if pin_fk else OLD_SCHEMA)
    connection.execute("INSERT INTO person (name, description) VALUES ('Anna', 'Mutter')")
    connection.execute(
        "INSERT INTO user (person_id, username, password_hash, write_access) "
        "VALUES (1, 'anna', ?, 0)",
        (generate_password_hash("pw"),),
    )
    connection.execute(
        "INSERT INTO user (person_id, username, password_hash, write_access) "
        "VALUES (NULL, 'admin', ?, 1)",
        (generate_password_hash("pw"),),
    )
    connection.execute("INSERT INTO pin (user_id, author, text) VALUES (2, 'Admin', 'Hallo')")
    connection.commit()
    connection.close()
    return db_path


def _config(db_path, tmp_path):
    class MigrationConfig(Config):
        TESTING = True
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path}"
        UPLOAD_FOLDER = str(tmp_path / "uploads")

    return MigrationConfig


def test_merges_legacy_user_table(tmp_path):
    # With the legacy FOREIGN KEY clause on pin.user_id the cleanup must
    # fall back to the table rebuild — the shape real databases have.
    db_path = _legacy_database(tmp_path, pin_fk=True)
    application = create_app(_config(db_path, tmp_path))
    client = application.test_client()

    # Both legacy accounts still log in — now as persons.
    assert client.post("/api/auth/login", json={"username": "admin", "password": "pw"}).status_code == 200
    assert client.post("/api/auth/login", json={"username": "anna", "password": "pw"}).status_code == 200

    # The orphan admin got a person named after its username and keeps
    # admin rights (bootstrap admin promotion).
    me = client.post("/api/auth/login", json={"username": "admin", "password": "pw"}).get_json()
    assert me["user"]["name"] == "admin"
    assert me["user"]["role"] == "admin"

    # People list shows both accounts.
    login = client.post("/api/auth/login", json={"username": "anna", "password": "pw"}).get_json()
    assert login["user"]["role"] == "read"
    items = client.get("/api/people").get_json()["items"]
    accounts = {item["account"]["username"]: item["account"]["role"] for item in items if item["account"]}
    assert accounts == {"admin": "admin", "anna": "read"}

    # The former owner became the pin's assigned person.
    pins = client.get("/api/pins").get_json()["items"]
    assert [person["name"] for person in pins[0]["people"]] == ["admin"]

    with application.app_context():
        from sqlalchemy import text

        from app.extensions import db

        with db.engine.connect() as connection:
            columns = {row[1] for row in connection.execute(text("PRAGMA table_info(person)"))}
            assert {"username", "password_hash", "role"} <= columns
            pin_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(pin)"))}
            assert "person_id" not in pin_columns
            assert "user_id" not in pin_columns
            tables = {
                row[0]
                for row in connection.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table'")
                )
            }
            assert "user" not in tables
            anna = connection.execute(
                text("SELECT name, username, role FROM person WHERE username = 'anna'")
            ).fetchone()
            assert tuple(anna) == ("Anna", "anna", "read")
            pin_row = connection.execute(text("SELECT person_id FROM pin_people")).fetchone()
            admin_id = connection.execute(
                text("SELECT id FROM person WHERE username = 'admin'")
            ).fetchone()
            assert pin_row[0] == admin_id[0]


def test_adds_private_task_columns_to_legacy_events(tmp_path):
    db_path = tmp_path / "legacy-events.db"
    connection = sqlite3.connect(db_path)
    connection.executescript(
        """
        CREATE TABLE person (
            id INTEGER NOT NULL PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            description TEXT,
            birthday DATE,
            picture_id INTEGER,
            username VARCHAR(80),
            password_hash VARCHAR(255),
            role VARCHAR(16)
        );
        CREATE TABLE event (
            id INTEGER NOT NULL PRIMARY KEY,
            title VARCHAR(255) NOT NULL,
            kind VARCHAR(32) NOT NULL,
            description TEXT,
            location VARCHAR(255),
            start_date_time DATETIME,
            stop_date_time DATETIME,
            all_day BOOLEAN,
            cover_picture_id INTEGER,
            created_at DATETIME,
            updated_at DATETIME
        );
        """
    )
    connection.execute(
        "INSERT INTO person (name, username, password_hash, role) VALUES ('Admin', 'admin', ?, 'admin')",
        (generate_password_hash("pw"),),
    )
    connection.execute("INSERT INTO event (title, kind) VALUES ('Alt', 'task')")
    connection.commit()
    connection.close()

    config = _config(db_path, tmp_path)
    application = create_app(config)
    client = application.test_client()
    assert client.post("/api/auth/login", json={"username": "admin", "password": "pw"}).status_code == 200

    items = client.get("/api/tasks").get_json()["items"]
    assert [(item["title"], item["private"]) for item in items] == [("Alt", False)]

    with application.app_context():
        from sqlalchemy import text

        from app.extensions import db

        with db.engine.connect() as conn:
            columns = {row[1] for row in conn.execute(text("PRAGMA table_info(event)"))}
            assert {"is_private", "owner_id"} <= columns

    # A second start must stay a no-op.
    application = create_app(config)
    client = application.test_client()
    assert client.post("/api/auth/login", json={"username": "admin", "password": "pw"}).status_code == 200
    assert len(client.get("/api/tasks").get_json()["items"]) == 1


def test_migration_is_idempotent(tmp_path):
    # Without the FOREIGN KEY clause the cleanup uses plain DROP COLUMN.
    db_path = _legacy_database(tmp_path, pin_fk=False)
    config = _config(db_path, tmp_path)

    application = create_app(config)
    client = application.test_client()
    assert client.post("/api/auth/login", json={"username": "admin", "password": "pw"}).status_code == 200

    # A second start must neither fail nor duplicate anything.
    application = create_app(config)
    client = application.test_client()
    assert client.post("/api/auth/login", json={"username": "admin", "password": "pw"}).status_code == 200
    items = client.get("/api/people").get_json()["items"]
    assert len(items) == 2


def test_drops_dead_user_id_on_already_migrated_db(tmp_path):
    """Databases migrated before the cleanup keep a dead pin.user_id column.

    Mirrors the real shape: pin.user_id still carries its legacy FOREIGN KEY
    clause even though the user table is long gone.
    """
    db_path = tmp_path / "migrated.db"
    connection = sqlite3.connect(db_path)
    connection.executescript(
        """
        CREATE TABLE person (
            id INTEGER NOT NULL PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            description TEXT,
            birthday DATE,
            picture_id INTEGER,
            username VARCHAR(80),
            password_hash VARCHAR(255),
            role VARCHAR(16)
        );
        CREATE TABLE pin (
            id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            author VARCHAR(255),
            text TEXT,
            image_id INTEGER,
            created_at DATETIME,
            updated_at DATETIME,
            person_id INTEGER,
            PRIMARY KEY (id),
            FOREIGN KEY(user_id) REFERENCES user (id),
            FOREIGN KEY(person_id) REFERENCES person (id)
        );
        """
    )
    connection.execute(
        "INSERT INTO person (name, username, password_hash, role) VALUES ('Admin', 'admin', ?, 'admin')",
        (generate_password_hash("pw"),),
    )
    connection.execute(
        "INSERT INTO pin (user_id, author, text, person_id) VALUES (1, 'Admin', 'Hallo', 1)"
    )
    connection.commit()
    connection.close()

    application = create_app(_config(db_path, tmp_path))
    client = application.test_client()
    assert client.post("/api/auth/login", json={"username": "admin", "password": "pw"}).status_code == 200

    # The pin still works and no longer carries the dead columns.
    pins = client.get("/api/pins").get_json()["items"]
    assert [person["name"] for person in pins[0]["people"]] == ["Admin"]

    with application.app_context():
        from sqlalchemy import text

        from app.extensions import db

        with db.engine.connect() as conn:
            columns = {row[1] for row in conn.execute(text("PRAGMA table_info(pin)"))}
            assert "person_id" not in columns
            assert "user_id" not in columns
            assert conn.execute(text("SELECT person_id FROM pin_people")).fetchone()[0] == 1

    # Running again is a no-op.
    application = create_app(_config(db_path, tmp_path))
    client = application.test_client()
    assert client.post("/api/auth/login", json={"username": "admin", "password": "pw"}).status_code == 200
