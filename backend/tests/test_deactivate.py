"""Deactivating an account keeps its history but stops it signing in or booking."""
from conftest import login, make_resource, make_user, slot

from app.extensions import db
from app.models import Booking, User, WaitlistEntry


def setup(app):
    with app.app_context():
        make_user("admin@unilak.ac.rw", role="admin")
        stu = make_user("amy@unilak.ac.rw")
        other = make_user("ben@unilak.ac.rw")
        res = make_resource("Scope", equipment=False)
        return stu.id, other.id, res.id


def test_deactivated_student_is_signed_out_and_bookings_freed(client, app):
    sid, bid, rid = setup(app)
    sh = login(client, "amy@unilak.ac.rw")
    start, end = slot(48)
    made = client.post("/api/bookings", headers=sh, json={"resource_id": rid, "start_time": start, "end_time": end})
    assert made.status_code in (200, 201), made.get_json()
    # Ben waits for the same time
    bh = login(client, "ben@unilak.ac.rw")
    client.post("/api/waitlist", headers=bh, json={"resource_id": rid, "start_time": start, "end_time": end})

    ah = login(client, "admin@unilak.ac.rw")
    r = client.post(f"/api/admin/users/{sid}/deactivate", headers=ah)
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["cancelled_bookings"] == 1 and r.get_json()["user"]["deactivated_at"]

    # Her open session stops working, and she cannot sign in again
    assert client.get("/api/auth/me", headers=sh).status_code == 401
    blocked = client.post("/api/auth/login", json={"email": "amy@unilak.ac.rw", "password": "Password123"})
    assert blocked.status_code == 403 and blocked.get_json()["code"] == "account_deactivated"
    # A wrong password does not reveal that the account is deactivated
    wrong = client.post("/api/auth/login", json={"email": "amy@unilak.ac.rw", "password": "nope-nope1"})
    assert wrong.status_code == 401

    with app.app_context():
        assert db.session.get(User, sid).reliability_score == 100     # history kept
        assert Booking.query.filter_by(user_id=sid).one().status == "cancelled"
        # The freed time reached the waiting list
        assert WaitlistEntry.query.filter_by(user_id=bid).one().status == "notified"

    # Reactivating restores access with the same record
    assert client.post(f"/api/admin/users/{sid}/reactivate", headers=ah).status_code == 200
    assert login(client, "amy@unilak.ac.rw")


def test_cannot_deactivate_with_items_out_or_yourself(client, app):
    sid, _, rid = setup(app)
    with app.app_context():
        from datetime import timedelta
        from app.utils import utcnow
        db.session.add(Booking(user_id=sid, resource_id=rid, status="checked_out",
                               start_time=utcnow() - timedelta(hours=1), end_time=utcnow() + timedelta(hours=1)))
        db.session.commit()
        admin_id = User.query.filter_by(email="admin@unilak.ac.rw").one().id
    ah = login(client, "admin@unilak.ac.rw")
    r = client.post(f"/api/admin/users/{sid}/deactivate", headers=ah)
    assert r.status_code == 409 and "checked out" in r.get_json()["error"]
    assert client.post(f"/api/admin/users/{admin_id}/deactivate", headers=ah).status_code == 400


def test_only_admins_deactivate_and_deactivated_get_no_emails(client, app):
    sid, _, _ = setup(app)
    with app.app_context():
        make_user("lib@unilak.ac.rw", role="staff")
    lh = login(client, "lib@unilak.ac.rw")
    assert client.post(f"/api/admin/users/{sid}/deactivate", headers=lh).status_code == 403
    ah = login(client, "admin@unilak.ac.rw")
    client.post(f"/api/admin/users/{sid}/deactivate", headers=ah)
    from app.services.mailer import outbox
    outbox.clear()
    a = client.post("/api/auth/forgot-password", json={"email": "amy@unilak.ac.rw"})
    b = client.post("/api/auth/forgot-password", json={"email": "ghost@unilak.ac.rw"})
    assert a.get_json() == b.get_json() and outbox == []
    # Announcements skip deactivated students
    res = client.post("/api/announcements", headers=ah, json={"title": "Hi", "message": "All", "audience": "all"})
    assert res.get_json()["recipients"] == 1   # only Ben
