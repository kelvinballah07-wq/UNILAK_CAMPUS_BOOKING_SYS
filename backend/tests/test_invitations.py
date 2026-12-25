"""Accounts created by the administrator, activated from an invitation email."""
from datetime import timedelta
from unittest.mock import patch

import pytest
from conftest import login, make_user

from app.extensions import db
from app.models import User
from app.services.mailer import outbox


@pytest.fixture(autouse=True)
def clear_outbox():
    outbox.clear()
    yield
    outbox.clear()


def token_from(mail):
    return mail["text"].split("token=")[1].split()[0]


def admin(client, app):
    with app.app_context():
        make_user("admin@unilak.ac.rw", role="admin")
    return login(client, "admin@unilak.ac.rw")


def test_admin_adds_a_student_who_sets_a_password_and_signs_in(client, app):
    h = admin(client, app)
    r = client.post("/api/admin/students", headers=h, json={
        "full_name": "  Kelvin   Ballah ", "reg_number": "unilak/2023/0042", "email": "Kelvin@unilak.ac.rw"})
    assert r.status_code == 201, r.get_json()
    body = r.get_json()
    assert body["invite_sent"] is True
    assert body["user"]["activated"] is False and body["user"]["reg_number"] == "UNILAK/2023/0042"
    assert outbox[-1]["to"] == "kelvin@unilak.ac.rw" and "/activate?token=" in outbox[-1]["text"]

    # Cannot sign in before setting a password
    blocked = client.post("/api/auth/login", json={"email": "kelvin@unilak.ac.rw", "password": "Password123"})
    assert blocked.status_code == 403 and blocked.get_json()["code"] == "not_activated"

    token = token_from(outbox[-1])
    info = client.get(f"/api/auth/invite?token={token}").get_json()
    assert info == {"full_name": "Kelvin Ballah", "email": "kelvin@unilak.ac.rw", "reg_number": "UNILAK/2023/0042"}
    assert client.post("/api/auth/accept-invite", json={"token": token, "password": "short1"}).status_code == 400
    done = client.post("/api/auth/accept-invite", json={"token": token, "password": "Library2026"})
    assert done.status_code == 200 and "token" in done.get_json()
    assert done.get_json()["user"]["activated"] is True and done.get_json()["user"]["email_verified"] is True
    # The link works once
    again = client.post("/api/auth/accept-invite", json={"token": token, "password": "Another2026"})
    assert again.get_json()["code"] == "used"
    assert client.post("/api/auth/login", json={"email": "kelvin@unilak.ac.rw",
                                                "password": "Library2026"}).status_code == 200


def test_one_account_per_student(client, app):
    h = admin(client, app)
    client.post("/api/admin/students", headers=h, json={
        "full_name": "A", "reg_number": "R/1", "email": "a@unilak.ac.rw"})
    same_reg = client.post("/api/admin/students", headers=h, json={
        "full_name": "A again", "reg_number": " r/1 ", "email": "a2@unilak.ac.rw"})
    assert same_reg.status_code == 409 and "R/1" in same_reg.get_json()["error"]
    same_email = client.post("/api/admin/students", headers=h, json={
        "full_name": "B", "reg_number": "R/2", "email": "A@UNILAK.AC.RW"})
    assert same_email.status_code == 409
    assert client.post("/api/admin/students", headers=h, json={
        "full_name": "", "reg_number": "R/3", "email": "c@unilak.ac.rw"}).status_code == 400


def test_only_admins_add_students(client, app):
    with app.app_context():
        make_user("lib@unilak.ac.rw", role="staff")
        make_user("stu@unilak.ac.rw")
    for who in ("lib@unilak.ac.rw", "stu@unilak.ac.rw"):
        h = login(client, who)
        assert client.post("/api/admin/students", headers=h, json={
            "full_name": "X", "reg_number": "R/9", "email": "x@unilak.ac.rw"}).status_code == 403
        assert client.post("/api/admin/students/import", headers=h, json={"csv": "a"}).status_code == 403


def test_class_list_import_adds_valid_rows_and_reports_the_rest(client, app):
    h = admin(client, app)
    client.post("/api/admin/students", headers=h, json={
        "full_name": "Existing", "reg_number": "R/1", "email": "old@unilak.ac.rw"})
    outbox.clear()
    csv_text = (
        "Full name;Registration number;Email\n"
        "Amy Uwase;R/10;amy@unilak.ac.rw\n"
        "Bob Mugisha;R/11;bob@unilak.ac.rw\n"
        "Dup Reg;R/10;dup@unilak.ac.rw\n"
        "Already Here;R/1;someone@unilak.ac.rw\n"
        "No Email;R/12;not-an-email\n"
        ";;\n"
    )
    r = client.post("/api/admin/students/import", headers=h, json={"csv": csv_text})
    assert r.status_code == 201, r.get_json()
    body = r.get_json()
    assert body["created"] == 2
    assert [s["line"] for s in body["skipped"]] == [4, 5, 6]
    assert sorted(m["to"] for m in outbox) == ["amy@unilak.ac.rw", "bob@unilak.ac.rw"]
    with app.app_context():
        amy = User.query.filter_by(email="amy@unilak.ac.rw").one()
        assert amy.role == "student" and not amy.activated and amy.invited_at is not None


def test_import_needs_the_three_columns(client, app):
    h = admin(client, app)
    r = client.post("/api/admin/students/import", headers=h, json={"csv": "name,email\nA,a@x.rw\n"})
    assert r.status_code == 400 and "registration number" in r.get_json()["error"]


def test_expired_invitation_can_be_sent_again(client, app):
    h = admin(client, app)
    with patch("itsdangerous.timed.TimestampSigner.get_timestamp", return_value=0):
        client.post("/api/admin/students", headers=h, json={
            "full_name": "Late", "reg_number": "R/5", "email": "late@unilak.ac.rw"})
    old = token_from(outbox[-1])
    assert client.post("/api/auth/accept-invite", json={"token": old, "password": "Library2026"}
                       ).get_json()["code"] == "expired"
    # The student asks again from the sign-in page ("Forgot password?" works too)
    outbox.clear()
    client.post("/api/auth/forgot-password", json={"email": "late@unilak.ac.rw"})
    assert "/activate?token=" in outbox[-1]["text"]
    # Or the admin resends it
    with app.app_context():
        uid = User.query.filter_by(email="late@unilak.ac.rw").one().id
    r = client.post(f"/api/admin/users/{uid}/invite", headers=h)
    assert r.status_code == 200
    fresh = token_from(outbox[-1])
    assert client.post("/api/auth/accept-invite", json={"token": fresh, "password": "Library2026"}).status_code == 200
    assert client.post(f"/api/admin/users/{uid}/invite", headers=h).status_code == 409


def test_invitation_email_escapes_names(client, app):
    h = admin(client, app)
    client.post("/api/admin/students", headers=h, json={
        "full_name": "<script>x()</script>", "reg_number": "R/7", "email": "s7@unilak.ac.rw"})
    assert "<script>" not in outbox[-1]["html"]
