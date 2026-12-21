"""Demo data so the system can be tried at once. Run: flask seed"""
from .extensions import db
from .models import Resource, User
from .utils import utcnow

DEMO_PASSWORD = "Password123"

USERS = [
    ("System Administrator", "admin@unilak.ac.rw", "admin", None, None),
    ("Library Desk", "librarian@unilak.ac.rw", "staff", None, "library"),
    ("Lab Technician", "labtech@unilak.ac.rw", "staff", None, "laboratory"),
    ("Demo Student One", "student1@unilak.ac.rw", "student", "UNILAK/2023/0001", None),
    ("Demo Student Two", "student2@unilak.ac.rw", "student", "UNILAK/2023/0002", None),
    ("Demo Student Three", "student3@unilak.ac.rw", "student", "UNILAK/2023/0003", None),
]

# name, area, type, location, is_equipment, requires_approval, max_hours (longest booking;
# equipment may be lent for days: 72 = 3 days), X uses, Y days
RESOURCES = [
    ("Group Study Room A", "library", "room", "Library, 1st floor", False, False, 3, 50, 90),
    ("Group Study Room B", "library", "room", "Library, 1st floor", False, False, 3, 50, 90),
    ("Silent Study Room", "library", "room", "Library, 2nd floor", False, False, 4, 50, 90),
    ("Library PC 01", "library", "computer", "Library, e-resources corner", False, False, 2, 50, 90),
    ("Library PC 02", "library", "computer", "Library, e-resources corner", False, False, 2, 50, 90),
    ("Projector (portable)", "library", "equipment", "Library desk", True, True, 72, 40, 90),
    ("Computer Lab 1", "laboratory", "room", "ICT block, room 101", False, True, 4, 50, 90),
    ("Digital Microscope", "laboratory", "equipment", "Science lab, cabinet 2", True, True, 24, 30, 60),
    ("Oscilloscope", "laboratory", "equipment", "Electronics lab", True, True, 48, 40, 90),
    ("Arduino Starter Kit", "laboratory", "equipment", "Electronics lab, shelf B", True, False, 168, 3, 30),
    ("3D Printer", "laboratory", "equipment", "Maker space", True, True, 24, 20, 30),
]


def _add_resources():
    created_resources = 0
    for name, area, rtype, location, equip, approval, hours, uses, days in RESOURCES:
        if not Resource.query.filter_by(name=name).first():
            db.session.add(Resource(
                name=name, area=area, resource_type=rtype, location=location,
                is_equipment=equip, requires_approval=approval, max_hours=hours,
                max_uses_before_service=uses, service_interval_days=days,
            ))
            created_resources += 1
    return created_resources


def seed_resources():
    """Sample resources and default opening hours, with no accounts (safe on a live server)."""
    created = _add_resources()
    db.session.commit()
    from .services.hours import ensure_default_hours
    ensure_default_hours()
    from .books import seed_books
    from .lab_equipment import seed_lab_equipment
    return (f"Added {created} sample resources. {seed_books()} {seed_lab_equipment()} "
            "Edit or retire them in Manage resources.")


def seed():
    created_users = 0
    for name, email, role, reg, department in USERS:
        if not User.query.filter_by(email=email).first():
            user = User(full_name=name, email=email, role=role, reg_number=reg, department=department,
                        email_verified=True, email_verified_at=utcnow())
            user.set_password(DEMO_PASSWORD)
            db.session.add(user)
            created_users += 1
    created_resources = _add_resources()
    db.session.commit()
    from .services.hours import ensure_default_hours
    ensure_default_hours()
    from .books import seed_books
    from .lab_equipment import seed_lab_equipment
    seed_books()
    seed_lab_equipment()
    return (f"Seeded {created_users} users, {created_resources} resources, the library books and the lab equipment. "
            f"Demo password for every account: {DEMO_PASSWORD}")


def seed_history(days=30):
    """Add a month of past bookings so the analytics page has something to show.

    For demonstrations only: these bookings are written directly, not through
    the booking rules, because they are in the past.
    """
    import random
    from datetime import timedelta

    from .models import Booking, UsageLog
    from .services.scoring import apply_score, late_penalty
    from .utils import utcnow

    rng = random.Random(42)
    students = User.query.filter_by(role="student").all()
    staff = User.query.filter(User.role.in_(("staff", "admin"))).first()
    resources = Resource.query.filter_by(status="available").all()
    if not students or not staff or Booking.query.count() > 0:
        return "Skipped: run `flask seed` first, on an empty bookings table."

    now = utcnow().replace(minute=0, second=0, microsecond=0)
    made = 0
    for day in range(days, 0, -1):
        for _ in range(rng.randint(3, 8)):
            resource = rng.choice(resources)
            student = rng.choice(students)
            hour = rng.choices(range(8, 19), weights=[2, 4, 6, 5, 3, 5, 7, 8, 6, 3, 2])[0]
            start = (now - timedelta(days=day)).replace(hour=hour)
            end = start + timedelta(hours=rng.randint(1, min(3, resource.max_hours)))
            clash = Booking.query.filter(Booking.resource_id == resource.id,
                                         Booking.start_time < end, Booking.end_time > start).first()
            if clash:
                continue
            booking = Booking(user_id=student.id, resource_id=resource.id, start_time=start,
                              end_time=end, created_at=start - timedelta(days=1),
                              purpose=rng.choice(["Group project", "Revision", "Lab practical",
                                                  "Final-year project", None]))
            roll = rng.random()
            if roll < 0.06:
                booking.status = "cancelled"
            elif resource.requires_approval and roll < 0.1:
                booking.status = "rejected"
                booking.decided_by = staff.id
            elif resource.is_equipment and roll < 0.17:
                booking.status = "no_show"
            else:
                booking.status = "completed"
                booking.decided_by = staff.id if resource.requires_approval else None
            db.session.add(booking)
            db.session.flush()
            if booking.status == "no_show":
                apply_score(student, -5, f"No-show: {resource.name} was not collected", booking, end)
            if booking.status == "completed" and resource.is_equipment:
                late = rng.choice([0] * 8 + [25, 70, 190])
                returned = end + timedelta(minutes=late) if late else end - timedelta(minutes=rng.randint(5, 30))
                db.session.add(UsageLog(booking_id=booking.id, checked_out_at=start + timedelta(minutes=5),
                                        checked_out_by=staff.id, returned_at=returned,
                                        returned_to=staff.id, minutes_late=late))
                if late:
                    apply_score(student, late_penalty(late), f"Returned {resource.name} {late} min late",
                                booking, returned)
                else:
                    apply_score(student, 2, f"Returned {resource.name} on time", booking, returned)
                resource.uses_since_service += 1
            made += 1
    db.session.commit()
    return f"Added {made} past bookings over {days} days."
