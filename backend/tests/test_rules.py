"""Tests of the business rules: concurrency, QR scans, scores, maintenance, no-shows."""
import threading
from datetime import timedelta

from conftest import make_resource, make_user

from app import rules
from app.extensions import db
from app.models import Booking, MaintenanceRecord, Notification, Resource, User
from app.services.booking import create_booking
from app.services.checks import run_checks
from app.services.maintenance import clear_flag
from app.services.scan import scan
from app.utils import ApiError, utcnow


def hour(offset_hours):
    return (utcnow() + timedelta(hours=offset_hours)).replace(minute=0, second=0, microsecond=0)


def test_simultaneous_requests_cannot_double_book(app):
    """Ten students ask for the same slot at the same moment: exactly one succeeds."""
    students = [make_user(f"s{i}@x.rw").id for i in range(10)]
    resource_id = make_resource("Busy Room", equipment=False).id
    start, end = hour(24), hour(25)
    results = []
    barrier = threading.Barrier(len(students))

    def attempt(user_id):
        with app.app_context():
            user = db.session.get(User, user_id)
            barrier.wait()
            try:
                create_booking(user, resource_id, start, end)
                results.append("ok")
            except ApiError as err:
                results.append(err.status)
            finally:
                db.session.remove()

    threads = [threading.Thread(target=attempt, args=(uid,)) for uid in students]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count("ok") == 1
    assert results.count(409) == 9
    db.session.rollback()  # end this session's old snapshot (MySQL REPEATABLE READ)
    assert Booking.query.filter_by(resource_id=resource_id).count() == 1


def _approved_equipment_booking(student, resource, start, length=1):
    booking = Booking(user_id=student.id, resource_id=resource.id, start_time=start,
                      end_time=start + timedelta(hours=length), status="approved")
    db.session.add(booking)
    db.session.commit()
    return booking


def test_qr_checkout_and_on_time_return(app):
    staff = make_user("staff@x.rw", role="staff")
    student = make_user("s@x.rw")
    student.reliability_score = 90
    item = make_resource("Oscilloscope")
    start = hour(1)
    booking = _approved_equipment_booking(student, item, start)

    # Too early to collect
    try:
        scan(staff, item.qr_token, now=start - timedelta(minutes=40))
        assert False, "should refuse early collection"
    except ApiError as err:
        assert err.status == 409

    out = scan(staff, item.qr_token.lower(), now=start - timedelta(minutes=10))
    assert out["action"] == "checked_out"
    back = scan(staff, item.qr_token, now=start + timedelta(minutes=50))
    assert back["action"] == "checked_in"

    db.session.refresh(booking)
    assert booking.status == "completed"
    assert booking.usage_log.minutes_late == 0
    assert student.reliability_score == 90 + rules.ON_TIME_BONUS
    assert item.uses_since_service == 1


def test_late_return_lowers_score_and_can_suspend(app):
    staff = make_user("staff@x.rw", role="staff")
    student = make_user("s@x.rw")
    student.reliability_score = 55
    item = make_resource("Microscope")
    start = hour(1)
    _approved_equipment_booking(student, item, start)
    scan(staff, item.qr_token, now=start)
    # Returned 1 day and 2 hours late: -10 - 5 = -15
    scan(staff, item.qr_token, now=start + timedelta(hours=1, days=1, minutes=120))

    assert student.reliability_score == 40
    assert student.is_suspended()
    kinds = [n.kind for n in Notification.query.filter_by(user_id=student.id)]
    assert "penalty" in kinds and "suspended" in kinds
    penalty = Notification.query.filter_by(user_id=student.id, kind="penalty").first()
    assert "lost 15 points" in penalty.message and "now 40" in penalty.message
    try:
        create_booking(student, item.id, hour(30), hour(31))
        assert False, "suspended students cannot book"
    except ApiError as err:
        assert err.status == 403

    # After the suspension period the score is restored to 60
    run_checks(now=student.suspended_until + timedelta(minutes=1))
    assert student.suspended_until is None
    assert student.reliability_score == rules.RESTORE_SCORE_AFTER_SUSPENSION


def test_no_show_and_overdue_alert(app):
    make_user("staff@x.rw", role="staff")
    student = make_user("s@x.rw")
    item = make_resource("Projector")
    start = hour(1)
    booking = _approved_equipment_booking(student, item, start)

    run_checks(now=start + timedelta(minutes=rules.NO_SHOW_AFTER_MINUTES + 1))
    assert booking.status == "no_show"
    assert student.reliability_score == 100 - rules.NO_SHOW_PENALTY

    staff = User.query.filter_by(role="staff").first()
    second = _approved_equipment_booking(student, item, hour(5))
    scan(staff, item.qr_token, now=second.start_time)
    summary = run_checks(now=second.end_time + timedelta(minutes=5))
    assert summary["overdue_alerts"] == 1
    assert second.overdue_notified
    # Only one alert per booking
    assert run_checks(now=second.end_time + timedelta(minutes=10))["overdue_alerts"] == 0


def test_auto_flag_after_x_uses_blocks_bookings_and_tracks_downtime(app):
    staff = make_user("staff@x.rw", role="staff")
    student = make_user("s@x.rw")
    other = make_user("o@x.rw")
    item = make_resource("Arduino Kit", max_uses=2)
    future = _approved_equipment_booking(other, item, hour(48))

    for n in range(2):
        start = hour(2 + 3 * n)
        _approved_equipment_booking(student, item, start)
        scan(staff, item.qr_token, now=start)
        result = scan(staff, item.qr_token, now=start + timedelta(minutes=30))

    assert result["flagged"] is True
    assert item.status == "flagged"
    assert future.status == "cancelled"  # future bookings are cancelled and the student told
    try:
        create_booking(student, item.id, hour(30), hour(31))
        assert False, "flagged items cannot be booked"
    except ApiError as err:
        assert err.status == 409

    flagged_at = MaintenanceRecord.query.one().flagged_at
    record = clear_flag(item, staff, notes="Replaced cables", now=flagged_at + timedelta(hours=3))
    assert record.downtime_minutes == 180
    assert record.reason == "usage_count"
    assert item.status == "available" and item.uses_since_service == 0


def test_time_based_flag(app):
    make_user("staff@x.rw", role="staff")
    item = make_resource("3D Printer")
    item.service_interval_days = 30
    db.session.commit()
    summary = run_checks(now=utcnow() + timedelta(days=31))
    assert summary["flagged"] == 1
    assert db.session.get(Resource, item.id).status == "flagged"
    assert MaintenanceRecord.query.one().reason == "time_interval"
