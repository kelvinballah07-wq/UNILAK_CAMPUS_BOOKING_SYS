"""Announcements from library and laboratory staff to students."""
from app.extensions import db
from app.models import Announcement, Notification, User


def _user(email, role="student", department=None):
    u = User(full_name=email.split("@")[0].title(), email=email, role=role, department=department,
             email_verified=True, reg_number="R" + email[:3] if role == "student" else None)
    u.set_password("Password123")
    db.session.add(u)
    return u


def _token(client, email):
    return client.post("/api/auth/login", json={"email": email, "password": "Password123"}).get_json()["token"]


def _setup(app):
    with app.app_context():
        _user("lib@unilak.ac.rw", "staff", "library")
        _user("lab@unilak.ac.rw", "staff", "laboratory")
        _user("admin@unilak.ac.rw", "admin")
        for name in ("amy", "bob", "cleo"):
            _user(f"{name}@unilak.ac.rw")
        db.session.commit()


def test_librarian_announcement_reaches_every_student(app, client):
    _setup(app)
    h = {"Authorization": f"Bearer {_token(client, 'lib@unilak.ac.rw')}"}
    res = client.post("/api/announcements", headers=h, json={
        "title": "Library closes at 2 pm on Friday", "message": "Staff training.",
        "audience": "laboratory", "send_email": True})
    assert res.status_code == 201, res.get_json()
    body = res.get_json()
    assert body["audience"] == "library"          # a librarian always announces for the library
    assert body["recipients"] == 3 and body["emailed"] is True
    with app.app_context():
        notes = Notification.query.filter_by(kind="announcement").all()
        assert len(notes) == 3
        assert all(n.message == "Library: Library closes at 2 pm on Friday" and n.feedback == "Staff training."
                   and n.link == "/announcements" for n in notes)
    # Students see it on the Announcements page, with the sender
    sh = {"Authorization": f"Bearer {_token(client, 'amy@unilak.ac.rw')}"}
    [item] = client.get("/api/announcements", headers=sh).get_json()
    assert item["title"].startswith("Library closes") and item["sender"]["full_name"] == "Lib"
    assert "recipients" not in item              # staff-only detail


def test_admin_chooses_the_audience_and_students_cannot_post(app, client):
    _setup(app)
    ah = {"Authorization": f"Bearer {_token(client, 'admin@unilak.ac.rw')}"}
    res = client.post("/api/announcements", headers=ah, json={"title": "Exam week", "message": "Longer hours.",
                                                              "audience": "all"})
    assert res.get_json()["audience"] == "all"
    sh = {"Authorization": f"Bearer {_token(client, 'bob@unilak.ac.rw')}"}
    assert client.post("/api/announcements", headers=sh, json={"title": "x", "message": "y"}).status_code == 403


def test_validation_and_ending(app, client):
    _setup(app)
    lh = {"Authorization": f"Bearer {_token(client, 'lab@unilak.ac.rw')}"}
    assert client.post("/api/announcements", headers=lh, json={"title": "", "message": "y"}).status_code == 400
    assert client.post("/api/announcements", headers=lh,
                       json={"title": "t", "message": "x" * 1001}).status_code == 400
    assert client.post("/api/announcements", headers=lh,
                       json={"title": "t", "message": "m", "ends_on": "2000-01-01"}).status_code == 400
    from datetime import date, timedelta
    soon = (date.today() + timedelta(days=14)).isoformat()
    assert client.post("/api/announcements", headers=lh,
                       json={"title": "t", "message": "m",
                             "ends_on": (date.today() + timedelta(days=400)).isoformat()}).status_code == 400
    made = client.post("/api/announcements", headers=lh, json={"title": "New microscopes", "message": "Book them.",
                                                               "ends_on": soon}).get_json()
    # Another staff member cannot end it; the sender can
    bh = {"Authorization": f"Bearer {_token(client, 'lib@unilak.ac.rw')}"}
    assert client.delete(f"/api/announcements/{made['id']}", headers=bh).status_code == 403
    assert client.delete(f"/api/announcements/{made['id']}", headers=lh).status_code == 200
    sh = {"Authorization": f"Bearer {_token(client, 'cleo@unilak.ac.rw')}"}
    assert client.get("/api/announcements", headers=sh).get_json() == []
    with app.app_context():
        assert Announcement.query.count() == 1     # ended, not deleted


def test_announcement_email_shows_html_as_text(app, client):
    """A message containing HTML must not become a live link or script in the email."""
    from app.services import mailer
    _setup(app)
    mailer.outbox.clear()
    h = {"Authorization": f"Bearer {_token(client, 'lib@unilak.ac.rw')}"}
    attack = '<a href="https://evil.example">Click to verify</a><script>x()</script>'
    client.post("/api/announcements", headers=h,
                json={"title": "Notice <b>now</b>", "message": attack, "send_email": True})
    assert mailer.outbox, "emails should be collected in tests"
    html = mailer.outbox[-1]["html"]
    assert "<script>" not in html and '<a href="https://evil.example">' not in html
    assert "&lt;script&gt;" in html
