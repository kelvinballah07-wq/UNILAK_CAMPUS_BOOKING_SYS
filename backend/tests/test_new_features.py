"""Opening hours, reminders, condition at return, report export and the waiting list."""
from datetime import datetime, time, timedelta

from conftest import login, make_resource, make_user

from app.extensions import db
from app.models import Booking, Closure, MaintenanceRecord, Notification, WaitlistEntry
from app.services.checks import run_checks
from app.services.hours import ensure_default_hours, local_to_utc, to_local
from app.utils import iso, utcnow


def at(days_ahead_weekday, hour, minute=0):
    """UTC time of the next given weekday (0 = Monday) at a Kigali clock time, 1-8 days ahead."""
    today = to_local(utcnow()).date()
    ahead = (days_ahead_weekday - today.weekday()) % 7 or 7
    day = today + timedelta(days=ahead)
    return local_to_utc(datetime.combine(day, time(hour, minute), to_local(utcnow()).tzinfo))


def book(client, headers, resource, start, end):
    return client.post("/api/bookings", headers=headers, json={
        "resource_id": resource.id, "start_time": iso(start), "end_time": iso(end)})


# ---------- Opening hours and closed days ----------

def test_bookings_must_fit_opening_hours(client):
    ensure_default_hours()  # library Mon-Fri 07-22, Sat 08-18, Sun closed; lab Mon-Fri 08-18
    make_user("s@x.rw")
    s = login(client, "s@x.rw")
    scope = make_resource("Microscope", max_hours=72)  # laboratory

    ok = book(client, s, scope, at(1, 9), at(1, 11))                       # Tuesday 09-11
    assert ok.status_code == 201, ok.get_json()
    early = book(client, s, scope, at(2, 6), at(2, 8))                     # Wednesday 06:00
    assert early.status_code == 400 and "08:00–18:00" in early.get_json()["error"]
    late = book(client, s, scope, at(2, 17), at(2, 19))                    # ends after closing
    assert late.status_code == 400 and "closes at 18:00" in late.get_json()["error"]
    sunday = book(client, s, scope, at(6, 10), at(6, 11))
    assert sunday.status_code == 400 and "closed on Sundays" in sunday.get_json()["error"]
    # A multi-day loan may run through the weekend but must end on an open day
    over_weekend = book(client, s, scope, at(4, 10), at(4, 10) + timedelta(days=3))  # Fri -> Mon
    assert over_weekend.status_code == 201, over_weekend.get_json()
    ends_saturday = book(client, s, scope, at(3, 10), at(3, 10) + timedelta(days=2))  # Thu -> Sat
    assert ends_saturday.status_code == 400 and "returned" in ends_saturday.get_json()["error"]


def test_closed_days_refuse_and_cancel_bookings(client):
    ensure_default_hours()
    make_user("s@x.rw")
    labtech = make_user("labtech@x.rw", role="staff")
    labtech.department = "laboratory"
    db.session.commit()
    scope = make_resource("Microscope")
    s, lab = login(client, "s@x.rw"), login(client, "labtech@x.rw")
    booked = book(client, s, scope, at(1, 9), at(1, 10)).get_json()

    day = to_local(at(1, 9)).date().isoformat()
    res = client.post("/api/closures", headers=lab, json={"start_date": day, "reason": "Staff training"})
    assert res.status_code == 201 and res.get_json()["bookings_cancelled"] == 1
    assert db.session.get(Booking, booked["id"]).status == "cancelled"
    note = Notification.query.filter_by(kind="cancelled").first()
    assert "Staff training" in note.message
    refused = book(client, s, scope, at(1, 14), at(1, 15))
    assert refused.status_code == 400 and "Staff training" in refused.get_json()["error"]
    # Library staff cannot close the laboratory
    librarian = make_user("lib@x.rw", role="staff")
    librarian.department = "library"
    db.session.commit()
    assert client.post("/api/closures", headers=login(client, "lib@x.rw"), json={
        "area": "laboratory", "start_date": day, "reason": "x"}).status_code == 403
    hours = client.get("/api/hours", headers=s).get_json()
    assert hours["laboratory"]["closures"][0]["reason"] == "Staff training"
    assert client.delete(f"/api/closures/{Closure.query.first().id}", headers=lab).status_code == 200


def test_staff_change_their_own_opening_hours(client):
    ensure_default_hours()
    lib = make_user("lib@x.rw", role="staff")
    lib.department = "library"
    db.session.commit()
    headers = login(client, "lib@x.rw")
    week = [{"weekday": d, "closed": d == 6, "opens": "08:00", "closes": "20:00"} for d in range(7)]
    res = client.put("/api/hours/library", headers=headers, json={"weekly": week})
    assert res.status_code == 200 and res.get_json()["weekly"][0]["closes"] == "20:00"
    assert client.put("/api/hours/laboratory", headers=headers, json={"weekly": week}).status_code == 403
    week[0]["closes"] = "07:00"
    assert client.put("/api/hours/library", headers=headers, json={"weekly": week}).status_code == 400


# ---------- Reminders ----------

def test_reminders_before_collection_and_return(client):
    from app.services.mailer import outbox
    outbox.clear()
    student = make_user("s@x.rw")
    quiet = make_user("q@x.rw")
    quiet.email_reminders = False
    scope = make_resource("Microscope")
    now = utcnow()
    soon = Booking(user_id=student.id, resource_id=scope.id, status="approved",
                   start_time=now + timedelta(minutes=45), end_time=now + timedelta(hours=2),
                   created_at=now - timedelta(days=1))
    out = Booking(user_id=quiet.id, resource_id=make_resource("Kit").id, status="checked_out",
                  start_time=now - timedelta(hours=3), end_time=now + timedelta(minutes=90),
                  created_at=now - timedelta(days=1))
    db.session.add_all([soon, out])
    db.session.commit()

    summary = run_checks(now)
    assert summary["reminders"] == 2
    kinds = [(n.user_id, n.kind) for n in Notification.query.filter_by(kind="reminder")]
    assert (student.id, "reminder") in kinds and (quiet.id, "reminder") in kinds
    assert [m["to"] for m in outbox] == ["s@x.rw"]          # q@x.rw switched emails off
    assert "collect Microscope" in outbox[0]["text"]
    assert run_checks(now)["reminders"] == 0                 # sent only once


# ---------- Condition check at return ----------

def test_damaged_return_flags_item_and_tells_student(client):
    student = make_user("s@x.rw")
    make_user("staff@x.rw", role="staff")
    scope = make_resource("Microscope")
    now = utcnow()
    b = Booking(user_id=student.id, resource_id=scope.id, status="approved",
                start_time=now, end_time=now + timedelta(hours=2))
    db.session.add(b)
    db.session.commit()
    staff = login(client, "staff@x.rw")

    look = client.get(f"/api/scan/lookup?code={scope.qr_token}", headers=staff).get_json()
    assert look["action"] == "check_out"
    client.post("/api/scan", headers=staff, json={"code": scope.qr_token})
    assert client.get(f"/api/scan/lookup?code={scope.qr_token}", headers=staff).get_json()["action"] == "check_in"

    no_note = client.post("/api/scan", headers=staff, json={"code": scope.qr_token, "condition": "damaged"})
    assert no_note.status_code == 400
    res = client.post("/api/scan", headers=staff, json={
        "code": scope.qr_token, "condition": "damaged", "note": "Cracked lens"}).get_json()
    assert res["action"] == "checked_in" and res["flagged"]
    assert res["booking"]["usage"]["return_condition"] == "damaged"
    record = MaintenanceRecord.query.filter_by(resource_id=scope.id).first()
    assert record.reason == "damage" and "Cracked lens" in record.notes
    assert Notification.query.filter_by(user_id=student.id, kind="damage").count() == 1


# ---------- Report export ----------

def test_csv_reports_for_own_area(client):
    student = make_user("s@x.rw", name="Alice Uwase")
    lab = make_user("labtech@x.rw", role="staff")
    lab.department = "laboratory"
    db.session.commit()
    scope = make_resource("Microscope")
    projector = make_resource("Projector")
    projector.area = "library"
    past = utcnow() - timedelta(days=2)
    db.session.add_all([
        Booking(user_id=student.id, resource_id=scope.id, status="completed", start_time=past,
                end_time=past + timedelta(hours=2)),
        Booking(user_id=student.id, resource_id=projector.id, status="completed",
                start_time=past, end_time=past + timedelta(hours=1)),
    ])
    db.session.commit()
    headers = login(client, "labtech@x.rw")
    res = client.get("/api/analytics/report.csv?kind=bookings&days=30", headers=headers)
    assert res.status_code == 200 and res.mimetype == "text/csv"
    text = res.get_data(as_text=True)
    assert "Alice Uwase" in text and "Microscope" in text and "Projector" not in text
    assert "attachment" in res.headers["Content-Disposition"]
    summary = client.get("/api/analytics/report.csv?kind=resources&days=30", headers=headers)
    assert "Utilization %" in summary.get_data(as_text=True)


# ---------- Waiting list ----------

def test_waiting_list_notifies_when_the_time_frees_up(client):
    make_user("first@x.rw")
    make_user("second@x.rw")
    kit = make_resource("Arduino kit")
    first, second = login(client, "first@x.rw"), login(client, "second@x.rw")
    start, end = utcnow() + timedelta(days=1), utcnow() + timedelta(days=1, hours=2)
    taken = book(client, first, kit, start, end).get_json()

    # Free times cannot be waited for; taken ones can
    free = client.post("/api/waitlist", headers=second, json={
        "resource_id": kit.id, "start_time": iso(start + timedelta(hours=5)),
        "end_time": iso(start + timedelta(hours=6))})
    assert free.status_code == 409
    res = client.post("/api/waitlist", headers=second, json={
        "resource_id": kit.id, "start_time": iso(start), "end_time": iso(end)})
    assert res.status_code == 201
    dup = client.post("/api/waitlist", headers=second, json={
        "resource_id": kit.id, "start_time": iso(start), "end_time": iso(end)})
    assert dup.status_code == 409

    client.post(f"/api/bookings/{taken['id']}/cancel", headers=first)
    entry = WaitlistEntry.query.first()
    assert entry.status == "notified"
    note = Notification.query.filter_by(kind="waitlist").first()
    assert "Arduino kit is now free" in note.message and note.link == f"/resources/{kit.id}"

    # Booking it closes the waiting-list entry
    assert book(client, second, kit, start, end).status_code == 201
    assert db.session.get(WaitlistEntry, entry.id).status == "booked"
    mine = client.get("/api/waitlist/mine", headers=second).get_json()
    assert mine[0]["status"] == "booked"


def test_waiting_list_counts_as_demand_and_expires(client):
    make_user("a@x.rw")
    make_user("b@x.rw")
    make_user("admin@x.rw", role="admin")
    kit = make_resource("Kit")
    a, b = login(client, "a@x.rw"), login(client, "b@x.rw")
    start, end = utcnow() + timedelta(hours=3), utcnow() + timedelta(hours=4)
    book(client, a, kit, start, end)
    client.post("/api/waitlist", headers=b, json={"resource_id": kit.id, "start_time": iso(start),
                                                    "end_time": iso(end)})
    data = client.get("/api/analytics/summary?days=7", headers=login(client, "admin@x.rw")).get_json()
    assert data["totals"]["waitlist_requests"] == 1
    assert next(u for u in data["utilization"] if u["name"] == "Kit")["waitlist_requests"] == 1
    assert run_checks(utcnow() + timedelta(hours=3, minutes=1))["waitlist_expired"] == 1


def test_early_return_frees_the_rest_of_the_slot_on_the_calendar(app, client):
    """Booked 9:00-10:00, returned at 9:30: the calendar shows it until 9:30 and 9:30-10:00 can be booked."""
    from datetime import timedelta
    from app.extensions import db
    from app.models import Booking, Resource, UsageLog, User
    from app.utils import utcnow
    with app.app_context():
        now = utcnow().replace(microsecond=0)
        a = User(full_name="Ann", email="ann@unilak.ac.rw", role="student", email_verified=True, reg_number="A1")
        b = User(full_name="Ben", email="ben@unilak.ac.rw", role="student", email_verified=True, reg_number="B1")
        for u in (a, b):
            u.set_password("Password123")
        r = Resource(name="Scope", area="laboratory", resource_type="equipment", is_equipment=True)
        db.session.add_all([a, b, r]); db.session.flush()
        start, end = now + timedelta(hours=2), now + timedelta(hours=3)
        booking = Booking(user_id=a.id, resource_id=r.id, start_time=start, end_time=end, status="completed")
        db.session.add(booking); db.session.flush()
        db.session.add(UsageLog(booking_id=booking.id, checked_out_at=start, checked_out_by=a.id,
                                returned_at=start + timedelta(minutes=30), returned_to=a.id))
        db.session.commit()
        rid, start_iso = r.id, start
    tok = client.post("/api/auth/login", json={"email": "ben@unilak.ac.rw", "password": "Password123"}).get_json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    [ev] = client.get(f"/api/resources/{rid}/bookings", headers=h).get_json()
    assert ev["returned_early"] is True and ev["status"] == "done"
    assert ev["end_time"] < ev["booked_end_time"]
    # The freed half hour can be booked by someone else
    res = client.post("/api/bookings", headers=h, json={
        "resource_id": rid,
        "start_time": (start_iso + timedelta(minutes=30)).isoformat() + "Z",
        "end_time": (start_iso + timedelta(minutes=60)).isoformat() + "Z"})
    assert res.status_code in (200, 201), res.get_json()
