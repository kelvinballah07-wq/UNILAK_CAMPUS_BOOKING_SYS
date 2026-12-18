import os
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import Resource, User  # noqa: E402
from app.utils import iso, utcnow  # noqa: E402


@pytest.fixture
def app(tmp_path):
    # Set TEST_DATABASE_URL to run the tests on MySQL, e.g.
    # mysql+pymysql://user:pass@localhost/booking_test  (the tables are dropped afterwards)
    mysql_url = os.getenv("TEST_DATABASE_URL")
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": mysql_url or f"sqlite:///{tmp_path / 'test.db'}",
        "SQLALCHEMY_ENGINE_OPTIONS": {"pool_pre_ping": True} if mysql_url
        else {"connect_args": {"timeout": 30}},
        "AUTO_RUN_CHECKS": False,
        "JWT_SECRET_KEY": "test-secret-key-that-is-long-enough-for-hs256",
    })
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def make_user(email, role="student", name=None, verified=True):
    user = User(full_name=name or email.split("@")[0], email=email, role=role,
                email_verified=verified)
    user.set_password("Password123")
    db.session.add(user)
    db.session.commit()
    return user


def make_resource(name="Microscope", equipment=True, approval=False, max_uses=50, max_hours=4):
    resource = Resource(name=name, area="laboratory",
                        resource_type="equipment" if equipment else "room",
                        is_equipment=equipment, requires_approval=approval,
                        max_uses_before_service=max_uses, max_hours=max_hours)
    db.session.add(resource)
    db.session.commit()
    return resource


def login(client, email):
    response = client.post("/api/auth/login", json={"email": email, "password": "Password123"})
    assert response.status_code == 200, response.get_json()
    return {"Authorization": f"Bearer {response.get_json()['token']}"}


def slot(hours_from_now=24, length=1):
    """A future time slot as ISO strings, rounded to the hour."""
    start = (utcnow() + timedelta(hours=hours_from_now)).replace(minute=0, second=0, microsecond=0)
    return iso(start), iso(start + timedelta(hours=length))
