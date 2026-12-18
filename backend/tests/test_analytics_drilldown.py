"""Clicking a bar in the analytics charts lists the bookings behind it."""
from datetime import timedelta

from conftest import login, make_resource, make_user

from app.extensions import db
from app.models import Booking, User
from app.utils import utcnow


def _past(user, resource, days_ago, hour, status="completed", length=2):
    start = (utcnow() - timedelta(days=days_ago)).replace(hour=hour, minute=15, second=0, microsecond=0)
    booking = Booking(user_id=user.id, resource_id=resource.id, status=status,
                      start_time=start, end_time=start + timedelta(hours=length))
    db.session.add(booking)
    db.session.commit()
    return booking


def test_hour_bar_lists_students_and_equipment_for_that_hour(client):
    alice = make_user("alice@x.rw", name="Alice Uwase")
    bob = make_user("bob@x.rw", name="Bob Mugisha")
    lab_staff = make_user("labtech@x.rw", role="staff")
    lab_staff.department = "laboratory"
    lib_staff = make_user("librarian@x.rw", role="staff")
    lib_staff.department = "library"
    make_user("admin@x.rw", role="admin")
    db.session.commit()
    scope = make_resource("Microscope")
    kit = make_resource("Arduino kit")
    projector = make_resource("Projector")
    projector.area = "library"
    db.session.commit()

    _past(alice, scope, 2, 6)
    _past(bob, kit, 3, 6, status="no_show")
    _past(bob, projector, 4, 6)
    _past(alice, kit, 5, 9)                       # another hour
    _past(alice, scope, 6, 6, status="cancelled")  # cancelled: not counted in the chart
    _past(alice, scope, 60, 6)                     # outside the 30-day period

    lab = login(client, "labtech@x.rw")
    summary = client.get("/api/analytics/summary?days=30&tz_offset=0", headers=lab).get_json()
    assert summary["area"] == "laboratory"
    at_six = next(h["bookings"] for h in summary["by_hour"] if h["hour"] == 6)

    res = client.get("/api/analytics/bookings?days=30&tz_offset=0&hour=6", headers=lab).get_json()
    assert res["count"] == at_six == 2   # matches the bar; library booking left out
    rows = {(r["user"]["full_name"], r["resource_name"], r["status"]) for r in res["items"]}
    assert rows == {("Alice Uwase", "Microscope", "completed"), ("Bob Mugisha", "Arduino kit", "no_show")}

    lib = login(client, "librarian@x.rw")
    lib_rows = client.get("/api/analytics/bookings?days=30&tz_offset=0&hour=6", headers=lib).get_json()["items"]
    assert [r["resource_name"] for r in lib_rows] == ["Projector"]

    admin = login(client, "admin@x.rw")
    assert client.get("/api/analytics/bookings?days=30&tz_offset=0&hour=6", headers=admin).get_json()["count"] == 3

    # The browser's time zone is respected: 06:15 UTC is 08:15 in Kigali (offset -120)
    kigali = client.get("/api/analytics/bookings?days=30&tz_offset=-120&hour=8", headers=lab).get_json()
    assert kigali["count"] == 2
    assert client.get("/api/analytics/bookings?hour=25", headers=lab).status_code == 400
    assert client.get("/api/analytics/bookings?hour=6", headers=login(client, "alice@x.rw")).status_code == 403


def test_upcoming_bookings_tile_and_list(client, app):
    from datetime import timedelta
    from app.extensions import db
    from app.models import Booking, Resource, User
    from app.utils import utcnow
    with app.app_context():
        staff = User(full_name="Admin U", email="upadmin@unilak.ac.rw", role="admin", email_verified=True)
        staff.set_password("Password123")
        st = User(full_name="Stu U", email="upstu@unilak.ac.rw", role="student", email_verified=True, reg_number="R9")
        st.set_password("Password123")
        r = Resource(name="Maths room", area="library", resource_type="room", is_equipment=False, requires_approval=False)
        db.session.add_all([staff, st, r]); db.session.flush()
        now = utcnow()
        def add(days, status):
            db.session.add(Booking(user_id=st.id, resource_id=r.id, status=status,
                                   start_time=now + timedelta(days=days), end_time=now + timedelta(days=days, hours=3)))
        add(3, "approved"); add(5, "pending"); add(10, "approved"); add(2, "cancelled")
        db.session.commit()
    tok = client.post("/api/auth/login", json={"email": "upadmin@unilak.ac.rw", "password": "Password123"}).get_json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    t = client.get("/api/analytics/summary", headers=h).get_json()["totals"]
    assert t["bookings"] == 0 and t["upcoming"] == 2 and t["upcoming_pending"] == 1
    items = client.get("/api/analytics/bookings?upcoming=1", headers=h).get_json()["items"]
    assert [i["status"] for i in items] == ["approved", "pending"]
