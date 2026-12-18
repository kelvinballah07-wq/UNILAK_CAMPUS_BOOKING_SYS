"""Email verification, password reset and account settings."""
from datetime import timedelta
from unittest.mock import patch

import pytest
from conftest import login, make_user

from app.services.mailer import outbox


@pytest.fixture(autouse=True)
def clear_outbox():
    outbox.clear()
    yield
    outbox.clear()


def link_token(index=-1):
    return outbox[index]["text"].split("token=")[1].split()[0]


def register(client, email="new@unilak.ac.rw", password="Password123"):
    return client.post("/api/auth/register", json={
        "full_name": "New Student", "email": email, "password": password})


def test_register_sends_verification_and_blocks_login_until_verified(client):
    r = register(client)
    assert r.status_code == 201
    assert r.get_json()["email_sent"] is True
    assert outbox[-1]["to"] == "new@unilak.ac.rw"
    assert "/verify-email?token=" in outbox[-1]["text"]

    blocked = client.post("/api/auth/login", json={"email": "new@unilak.ac.rw", "password": "Password123"})
    assert blocked.status_code == 403
    assert blocked.get_json()["code"] == "email_not_verified"

    verified = client.post("/api/auth/verify-email", json={"token": link_token()})
    assert verified.status_code == 200
    assert verified.get_json()["user"]["email_verified"] is True
    assert "token" in verified.get_json()
    assert login(client, "new@unilak.ac.rw")


def test_weak_password_and_duplicate_email_refused(client):
    assert register(client, password="short1").status_code == 400
    assert register(client, password="onlyletters").status_code == 400
    assert register(client).status_code == 201
    assert register(client).status_code == 409


def test_bad_and_expired_verification_links(client, app):
    register(client)
    token = link_token()
    assert client.post("/api/auth/verify-email", json={"token": token + "x"}).get_json()["code"] == "invalid"
    app.config["VERIFY_TOKEN_HOURS"] = 0
    with patch("itsdangerous.timed.TimestampSigner.get_timestamp", return_value=0):
        old = client.post("/api/auth/register", json={
            "full_name": "Old", "email": "old@unilak.ac.rw", "password": "Password123"})
        assert old.status_code == 201
    expired = client.post("/api/auth/verify-email", json={"token": link_token()})
    assert expired.get_json()["code"] == "expired"


def test_resend_verification_does_not_reveal_accounts(client):
    register(client)
    outbox.clear()
    a = client.post("/api/auth/resend-verification", json={"email": "new@unilak.ac.rw"})
    b = client.post("/api/auth/resend-verification", json={"email": "nobody@unilak.ac.rw"})
    assert a.get_json() == b.get_json()
    assert len(outbox) == 1 and outbox[0]["to"] == "new@unilak.ac.rw"


def test_forgot_and_reset_password_link_works_once(client):
    make_user("s@unilak.ac.rw")
    same_a = client.post("/api/auth/forgot-password", json={"email": "s@unilak.ac.rw"})
    same_b = client.post("/api/auth/forgot-password", json={"email": "ghost@unilak.ac.rw"})
    assert same_a.get_json() == same_b.get_json()
    assert len(outbox) == 1
    token = link_token()

    assert client.post("/api/auth/reset-password",
                       json={"token": token, "password": "weak"}).status_code == 400
    ok = client.post("/api/auth/reset-password", json={"token": token, "password": "NewPass2026"})
    assert ok.status_code == 200
    reused = client.post("/api/auth/reset-password", json={"token": token, "password": "Another2026"})
    assert reused.status_code == 400 and reused.get_json()["code"] == "used"

    assert client.post("/api/auth/login", json={"email": "s@unilak.ac.rw",
                                                "password": "Password123"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "s@unilak.ac.rw",
                                                "password": "NewPass2026"}).status_code == 200


def test_reset_also_verifies_email(client):
    make_user("u@unilak.ac.rw", verified=False)
    client.post("/api/auth/forgot-password", json={"email": "u@unilak.ac.rw"})
    client.post("/api/auth/reset-password", json={"token": link_token(), "password": "NewPass2026"})
    assert client.post("/api/auth/login", json={"email": "u@unilak.ac.rw",
                                                "password": "NewPass2026"}).status_code == 200


def test_settings_profile_and_change_password(client):
    make_user("s@unilak.ac.rw")
    h = login(client, "s@unilak.ac.rw")
    r = client.put("/api/auth/me", json={"full_name": "Kelvin B. Ballah"}, headers=h)
    assert r.get_json()["full_name"] == "Kelvin B. Ballah"
    assert client.put("/api/auth/me", json={"full_name": "  "}, headers=h).status_code == 400

    wrong = client.post("/api/auth/change-password",
                        json={"current_password": "nope", "new_password": "NewPass2026"}, headers=h)
    assert wrong.status_code == 400
    same = client.post("/api/auth/change-password",
                       json={"current_password": "Password123", "new_password": "Password123"}, headers=h)
    assert same.status_code == 400
    ok = client.post("/api/auth/change-password",
                     json={"current_password": "Password123", "new_password": "NewPass2026"}, headers=h)
    assert ok.status_code == 200
    assert client.post("/api/auth/login", json={"email": "s@unilak.ac.rw",
                                                "password": "NewPass2026"}).status_code == 200


def test_students_cannot_change_their_registration_number(client):
    from conftest import login, make_user
    student = make_user("s@x.rw")
    student.reg_number = "UNILAK/2023/0001"
    make_user("other@x.rw").reg_number = "UNILAK/2023/0002"
    make_user("admin@x.rw", role="admin")
    from app.extensions import db
    db.session.commit()

    headers = login(client, "s@x.rw")
    res = client.put("/api/auth/me", headers=headers, json={"reg_number": "UNILAK/2099/9999"})
    assert res.status_code == 403
    # Saving the profile with the same number (and a new name) still works
    res = client.put("/api/auth/me", headers=headers,
                     json={"full_name": "New Name", "reg_number": "UNILAK/2023/0001"})
    assert res.status_code == 200 and res.get_json()["reg_number"] == "UNILAK/2023/0001"

    admin = login(client, "admin@x.rw")
    url = f"/api/users/{student.id}"
    assert client.put(url, headers=admin, json={"reg_number": "UNILAK/2023/0002"}).status_code == 409
    res = client.put(url, headers=admin, json={"reg_number": "UNILAK/2023/0042"})
    assert res.status_code == 200 and res.get_json()["reg_number"] == "UNILAK/2023/0042"
    staff_try = client.put(url, headers=headers, json={"reg_number": "X"})
    assert staff_try.status_code == 403


def test_remember_me_gives_a_longer_session(client, app):
    from flask_jwt_extended import decode_token
    from app.models import User
    from app.extensions import db
    with app.app_context():
        u = User(full_name="Rem", email="rem@unilak.ac.rw", role="student", email_verified=True)
        u.set_password("Password123")
        db.session.add(u); db.session.commit()
    short = client.post("/api/auth/login", json={"email": "rem@unilak.ac.rw", "password": "Password123"}).get_json()
    long = client.post("/api/auth/login", json={"email": "rem@unilak.ac.rw", "password": "Password123",
                                                "remember": True}).get_json()
    assert short["remember"] is False and long["remember"] is True
    with app.app_context():
        s, l = decode_token(short["token"]), decode_token(long["token"])
    assert (s["exp"] - s["iat"]) == 12 * 3600
    assert (l["exp"] - l["iat"]) == 30 * 24 * 3600
