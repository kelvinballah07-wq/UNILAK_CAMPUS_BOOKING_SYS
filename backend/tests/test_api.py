from conftest import login, make_resource, make_user, slot


def test_register_login_and_me(client):
    from app.services.mailer import outbox
    outbox.clear()
    r = client.post("/api/auth/register", json={
        "full_name": "Kelvin Test", "email": "kelvin@unilak.ac.rw",
        "password": "Password123", "reg_number": "UNILAK/1"})
    assert r.status_code == 201 and "token" not in r.get_json()
    token = outbox[-1]["text"].split("token=")[1].split()[0]
    client.post("/api/auth/verify-email", json={"token": token})

    assert client.post("/api/auth/login", json={"email": "kelvin@unilak.ac.rw",
                                                "password": "wrong-password"}).status_code == 401
    headers = login(client, "kelvin@unilak.ac.rw")
    me = client.get("/api/auth/me", headers=headers).get_json()
    assert me["email"] == "kelvin@unilak.ac.rw"
    assert me["reliability_score"] == 100


def test_routes_need_login_and_roles(client, app):
    make_user("s@x.rw")
    assert client.get("/api/resources").status_code == 401
    headers = login(client, "s@x.rw")
    assert client.get("/api/bookings/pending", headers=headers).status_code == 403
    assert client.post("/api/resources", json={}, headers=headers).status_code == 403


def test_booking_and_overlap_rules(client):
    make_user("s1@x.rw")
    make_user("s2@x.rw")
    room = make_resource("Study Room", equipment=False)
    h1, h2 = login(client, "s1@x.rw"), login(client, "s2@x.rw")

    start, end = slot(24, 2)
    r = client.post("/api/bookings", json={"resource_id": room.id, "start_time": start,
                                           "end_time": end}, headers=h1)
    assert r.status_code == 201
    assert r.get_json()["status"] == "approved"  # no approval needed for this room

    # Overlapping slot is refused
    s2, e2 = slot(25, 2)
    r = client.post("/api/bookings", json={"resource_id": room.id, "start_time": s2,
                                           "end_time": e2}, headers=h2)
    assert r.status_code == 409

    # A slot that starts exactly when the first ends is fine
    s3, e3 = slot(26, 1)
    r = client.post("/api/bookings", json={"resource_id": room.id, "start_time": s3,
                                           "end_time": e3}, headers=h2)
    assert r.status_code == 201

    # Too long, in the past, too far ahead
    s4, e4 = slot(30, 6)
    assert client.post("/api/bookings", json={"resource_id": room.id, "start_time": s4,
                                              "end_time": e4}, headers=h2).status_code == 400
    s5, e5 = slot(-5, 1)
    assert client.post("/api/bookings", json={"resource_id": room.id, "start_time": s5,
                                              "end_time": e5}, headers=h2).status_code == 400
    s6, e6 = slot(24 * 20, 1)
    assert client.post("/api/bookings", json={"resource_id": room.id, "start_time": s6,
                                              "end_time": e6}, headers=h2).status_code == 400


def test_calendar_hides_other_students(client):
    make_user("s1@x.rw", name="Alice")
    make_user("s2@x.rw", name="Bob")
    make_user("staff@x.rw", role="staff")
    room = make_resource("Room", equipment=False)
    start, end = slot()
    client.post("/api/bookings", json={"resource_id": room.id, "start_time": start,
                                       "end_time": end}, headers=login(client, "s1@x.rw"))

    other = client.get(f"/api/resources/{room.id}/bookings", headers=login(client, "s2@x.rw"))
    event = other.get_json()[0]
    assert event["status"] == "booked" and "user" not in event

    staff = client.get(f"/api/resources/{room.id}/bookings", headers=login(client, "staff@x.rw"))
    assert staff.get_json()[0]["user"]["full_name"] == "Alice"


def test_approval_workflow(client):
    make_user("s@x.rw")
    make_user("staff@x.rw", role="staff")
    scope = make_resource("Microscope", approval=True)
    hs, hstaff = login(client, "s@x.rw"), login(client, "staff@x.rw")

    start, end = slot()
    booking = client.post("/api/bookings", json={"resource_id": scope.id, "start_time": start,
                                                 "end_time": end, "purpose": "Biology practical"},
                          headers=hs).get_json()
    assert booking["status"] == "pending"

    # The pending request still blocks the slot
    assert client.post("/api/bookings", json={"resource_id": scope.id, "start_time": start,
                                              "end_time": end}, headers=hs).status_code == 409

    assert client.post(f"/api/bookings/{booking['id']}/decide", json={"approve": True},
                       headers=hs).status_code == 403
    queue = client.get("/api/bookings/pending", headers=hstaff).get_json()
    assert [b["id"] for b in queue] == [booking["id"]]

    decided = client.post(f"/api/bookings/{booking['id']}/decide",
                          json={"approve": True}, headers=hstaff).get_json()
    assert decided["status"] == "approved"
    notes = client.get("/api/notifications", headers=hs).get_json()
    assert notes["unread"] == 1 and notes["items"][0]["kind"] == "approved"


def test_reject_frees_slot_and_cancel(client):
    make_user("s@x.rw")
    make_user("staff@x.rw", role="staff")
    scope = make_resource("Microscope", approval=True)
    hs, hstaff = login(client, "s@x.rw"), login(client, "staff@x.rw")
    start, end = slot()
    b = client.post("/api/bookings", json={"resource_id": scope.id, "start_time": start,
                                           "end_time": end}, headers=hs).get_json()
    client.post(f"/api/bookings/{b['id']}/decide", json={"approve": False, "note": "Lab closed"},
                headers=hstaff)
    b2 = client.post("/api/bookings", json={"resource_id": scope.id, "start_time": start,
                                            "end_time": end}, headers=hs)
    assert b2.status_code == 201
    cancelled = client.post(f"/api/bookings/{b2.get_json()['id']}/cancel", headers=hs)
    assert cancelled.get_json()["status"] == "cancelled"


def test_reschedule(client):
    make_user("s@x.rw")
    room = make_resource("Room", equipment=False)
    hs = login(client, "s@x.rw")
    start, end = slot(24, 1)
    b = client.post("/api/bookings", json={"resource_id": room.id, "start_time": start,
                                           "end_time": end}, headers=hs).get_json()
    # Moving a booking onto an overlapping part of itself is allowed
    s2, e2 = slot(24, 2)
    r = client.put(f"/api/bookings/{b['id']}", json={"start_time": s2, "end_time": e2}, headers=hs)
    assert r.status_code == 200 and r.get_json()["end_time"] == e2


def test_staff_resource_management_and_analytics(client):
    make_user("staff@x.rw", role="staff")
    hstaff = login(client, "staff@x.rw")
    r = client.post("/api/resources", json={
        "name": "Spectrometer", "area": "laboratory", "resource_type": "equipment",
        "is_equipment": True, "requires_approval": True, "max_uses_before_service": 10,
        "service_interval_days": 30}, headers=hstaff)
    assert r.status_code == 201
    created = r.get_json()
    assert created["qr_token"].startswith("RES-")

    flagged = client.post(f"/api/resources/{created['id']}/flag", json={"notes": "Lens loose"},
                          headers=hstaff)
    assert flagged.get_json()["reason"] == "manual"
    cleared = client.post(f"/api/resources/{created['id']}/clear-flag", json={}, headers=hstaff)
    assert cleared.get_json()["resource"]["status"] == "available"

    summary = client.get("/api/analytics/summary?days=30&tz_offset=-120", headers=hstaff)
    assert summary.status_code == 200
    assert len(summary.get_json()["by_hour"]) == 24


def test_staff_cannot_make_bookings(client):
    make_user("staff@x.rw", role="staff")
    make_user("admin@x.rw", role="admin")
    room = make_resource("Room", equipment=False)
    start, end = slot()
    for email in ("staff@x.rw", "admin@x.rw"):
        h = login(client, email)
        r = client.post("/api/bookings", json={"resource_id": room.id, "start_time": start,
                                               "end_time": end}, headers=h)
        assert r.status_code == 403
        assert client.get("/api/bookings/mine", headers=h).status_code == 403


def test_analytics_survives_orphaned_booking(client):
    from app.extensions import db
    from app.models import Booking
    from app.utils import utcnow
    from datetime import timedelta
    make_user("staff@x.rw", role="staff")
    student = make_user("s@x.rw")
    mysql = db.engine.dialect.name == "mysql"
    if mysql:  # MySQL refuses orphans unless the check is off, as after a manual delete
        db.session.execute(db.text("SET FOREIGN_KEY_CHECKS=0"))
    db.session.add(Booking(user_id=student.id, resource_id=999, status="completed",
                           start_time=utcnow() - timedelta(days=2),
                           end_time=utcnow() - timedelta(days=2, hours=-1)))
    db.session.commit()
    if mysql:
        db.session.execute(db.text("SET FOREIGN_KEY_CHECKS=1"))
    r = client.get("/api/analytics/summary", headers=login(client, "staff@x.rw"))
    assert r.status_code == 200
    assert r.get_json()["totals"]["bookings"] == 0
