"""Production readiness: safe settings, sign-in protection, the cron address, admin setup."""
import pytest
from conftest import login, make_user

from app import create_app
from app.extensions import db
from app.models import User
from app.security import check_production_config, limiter

GOOD = {
    "SECRET_KEY": "a" * 64, "JWT_SECRET_KEY": "b" * 64,
    "CORS_ORIGINS": ["https://campus-booking.vercel.app"],
    "SQLALCHEMY_DATABASE_URI": "mysql+pymysql://u:p@db.example.com/booking",
    "FRONTEND_URL": "https://campus-booking.vercel.app",
    "BREVO_API_KEY": "xkeysib-test",
}


def test_unsafe_production_settings_are_refused():
    assert check_production_config(GOOD) == []
    bad = check_production_config({**GOOD, "SECRET_KEY": "dev-secret-change-me", "CORS_ORIGINS": "*",
                                   "SQLALCHEMY_DATABASE_URI": "sqlite:///booking.db"})
    text = " ".join(bad)
    assert "SECRET_KEY" in text and "CORS_ORIGINS" in text and "DATABASE_URL" in text
    same = check_production_config({**GOOD, "JWT_SECRET_KEY": "a" * 64})
    assert any("different" in p for p in same)
    with pytest.raises(RuntimeError, match="Unsafe production settings"):
        create_app({"IS_PRODUCTION": True, "SECRET_KEY": "change-me"})


def test_account_locks_after_repeated_wrong_passwords(client):
    make_user("s@x.rw")
    for _ in range(5):
        res = client.post("/api/auth/login", json={"email": "s@x.rw", "password": "wrong-pass"})
        assert res.status_code == 401
    locked = client.post("/api/auth/login", json={"email": "s@x.rw", "password": "Password123"})
    assert locked.status_code == 429 and "locked" in locked.get_json()["error"]

    # A password reset unlocks it
    from app.services import tokens
    user = User.query.filter_by(email="s@x.rw").first()
    token = tokens.make_reset_token(user)
    assert client.post("/api/auth/reset-password",
                       json={"token": token, "password": "NewPassword456"}).status_code == 200
    ok = client.post("/api/auth/login", json={"email": "s@x.rw", "password": "NewPassword456"})
    assert ok.status_code == 200
    assert db.session.get(User, user.id).failed_logins == 0


def test_successful_sign_in_clears_the_failure_count(client):
    make_user("s@x.rw")
    for _ in range(4):
        client.post("/api/auth/login", json={"email": "s@x.rw", "password": "wrong-pass"})
    assert client.post("/api/auth/login", json={"email": "s@x.rw", "password": "Password123"}).status_code == 200
    for _ in range(4):
        client.post("/api/auth/login", json={"email": "s@x.rw", "password": "wrong-pass"})
    assert client.post("/api/auth/login", json={"email": "s@x.rw", "password": "Password123"}).status_code == 200


def test_too_many_attempts_from_one_address(app, client):
    app.config["RATE_LIMITS_IN_TESTS"] = True
    limiter.reset()
    try:
        for i in range(20):
            client.post("/api/auth/login", json={"email": f"nobody{i}@x.rw", "password": "x"})
        res = client.post("/api/auth/login", json={"email": "other@x.rw", "password": "x"})
        assert res.status_code == 429 and "Too many attempts" in res.get_json()["error"]
        for _ in range(5):
            client.post("/api/auth/forgot-password", json={"email": "a@x.rw"})
        assert client.post("/api/auth/forgot-password", json={"email": "a@x.rw"}).status_code == 429
    finally:
        app.config["RATE_LIMITS_IN_TESTS"] = False
        limiter.reset()


def test_cron_address_needs_the_token(app, client):
    assert client.get("/api/cron/run-checks").status_code == 404      # no CRON_TOKEN set: off
    app.config["CRON_TOKEN"] = "cron-secret-123"
    assert client.get("/api/cron/run-checks?token=wrong").status_code == 403
    res = client.get("/api/cron/run-checks", headers={"X-Cron-Token": "cron-secret-123"})
    assert res.status_code == 200 and res.get_json()["ok"] and "reminders" in res.get_json()
    assert client.post("/api/cron/run-checks?token=cron-secret-123").status_code == 200


def test_security_headers(client):
    res = client.get("/api/health")
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"


def test_create_admin_and_no_demo_seed_in_production(app):
    runner = app.test_cli_runner()
    weak = runner.invoke(args=["create-admin", "--email", "boss@unilak.ac.rw", "--name", "Boss",
                               "--password", "short"])
    assert weak.exit_code != 0
    res = runner.invoke(args=["create-admin", "--email", "Boss@UNILAK.ac.rw", "--name", "Head Librarian",
                              "--password", "Strong-Pass-2026"])
    assert res.exit_code == 0, res.output
    admin = User.query.filter_by(email="boss@unilak.ac.rw").first()
    assert admin.role == "admin" and admin.email_verified and admin.check_password("Strong-Pass-2026")

    app.config["IS_PRODUCTION"] = True
    refused = runner.invoke(args=["seed"])
    assert refused.exit_code != 0 and "disabled" in refused.output
    assert User.query.filter_by(email="admin@unilak.ac.rw").first() is None
    ok = runner.invoke(args=["seed-resources"])
    assert ok.exit_code == 0 and "sample resources" in ok.output


def test_brevo_api_is_used_when_configured(app, monkeypatch):
    import json
    import urllib.request
    from app.services import mailer
    sent = {}

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"{}"

    def fake_urlopen(req, timeout):
        sent["url"] = req.full_url
        sent["key"] = req.headers["Api-key"]
        sent["body"] = json.loads(req.data)
        return Reply()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    app.config.update(TESTING=False, BREVO_API_KEY="xkeysib-abc",
                      MAIL_FROM="Campus Booking <kelvin@gmail.com>")
    try:
        mailer.send_email("student@x.rw", "Hello", "Plain text", "<p>Hi</p>")
    finally:
        app.config.update(TESTING=True, BREVO_API_KEY="")
    assert sent["url"] == "https://api.brevo.com/v3/smtp/email" and sent["key"] == "xkeysib-abc"
    assert sent["body"]["sender"] == {"name": "Campus Booking", "email": "kelvin@gmail.com"}
    assert sent["body"]["to"] == [{"email": "student@x.rw"}] and sent["body"]["htmlContent"] == "<p>Hi</p>"
