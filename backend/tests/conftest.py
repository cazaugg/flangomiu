import pytest

from app import create_app
from app.config import Config
from app.extensions import db
from app.models import Person


@pytest.fixture
def app(tmp_path):
    class TestConfig(Config):
        TESTING = True
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 'test.db'}"
        UPLOAD_FOLDER = str(tmp_path / "uploads")
        # The suite logs in constantly from 127.0.0.1; the login rate limit
        # gets its own dedicated app instance in its test.
        RATELIMIT_ENABLED = False

    application = create_app(TestConfig)
    with application.app_context():
        admin = Person(name="Admin", username="admin", role="admin")
        admin.set_password("pw")
        viewer = Person(name="Viewer", username="viewer", role="read")
        viewer.set_password("pw")
        editor = Person(name="Editor", username="editor", role="write")
        editor.set_password("pw")
        db.session.add_all([admin, viewer, editor])
        db.session.commit()
        yield application
        db.session.remove()


@pytest.fixture
def client(app):
    return app.test_client()
