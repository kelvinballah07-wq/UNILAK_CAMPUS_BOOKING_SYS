"""Booking service: rules, double-booking prevention and approval (Chapter 4, 4.6.1-4.6.2)."""
from datetime import timedelta

from sqlalchemy import select, text

from .. import rules
from ..extensions import db
from ..models import Booking, Resource
from ..utils import ApiError, duration_text, local_str, utcnow
from .hours import check_booking_hours
from .notify import notify, notify_staff
from . import waitlist
from .scoring import end_suspension_if_expired


def lock_resource(resource_id):
    """Lock the resource row until the transaction ends.

    MySQL: SELECT ... FOR UPDATE takes a row lock, so a second request for the
    same resource waits here until the first one commits or rolls back.
    SQLite ignores FOR UPDATE, so for local development we take SQLite's write
    lock first with a no-op UPDATE, which serializes requests the same way.
    """
    if db.engine.dialect.name == "sqlite":
        db.session.execute(text("UPDATE resources SET id = id WHERE id = :id"), {"id": resource_id})
    return db.session.execute(
        select(Resource).where(Resource.id == resource_id).with_for_update()
    ).scalar_one_or_none()


def find_overlap(resource_id, start, end, exclude_booking_id=None):
    """Return an active booking that overlaps [start, end), or None.

    Two slots overlap when one starts before the other ends and ends after it
    starts. This is a locking read (FOR UPDATE) so that, under MySQL's
    REPEATABLE READ isolation, it sees bookings committed by a request that
    held the lock before us rather than an older snapshot.
    """
    query = select(Booking.id).where(
        Booking.resource_id == resource_id,
        Booking.status.in_(rules.ACTIVE_STATUSES),
        Booking.start_time < end,
        Booking.end_time > start,
    )
    if exclude_booking_id is not None:
        query = query.where(Booking.id != exclude_booking_id)
    return db.session.execute(query.with_for_update()).first()


def check_rules(user, resource, start, end, now):
    end_suspension_if_expired(user, now)
    if user.is_suspended(now):
        raise ApiError(
            "Your booking rights are suspended because of a low reliability score.", 403
        )
    if resource is None:
        raise ApiError("Resource not found.", 404)
    if resource.status != "available":
        reason = "is flagged for maintenance" if resource.status == "flagged" else "is retired"
        raise ApiError(f"{resource.name} {reason} and cannot be booked.", 409)
    if end <= start:
        raise ApiError("The end time must be after the start time.")
    if start < now - timedelta(minutes=1):
        raise ApiError("You cannot book a time in the past.")
    if start > now + timedelta(days=rules.MAX_ADVANCE_DAYS):
        raise ApiError(f"Bookings can be made at most {rules.MAX_ADVANCE_DAYS} days ahead.")
    if end - start > timedelta(hours=resource.max_hours):
        raise ApiError(f"{resource.name} can be booked for at most {duration_text(resource.max_hours)}.")
    check_booking_hours(resource, start, end)


def create_booking(user, resource_id, start, end, purpose=None, now=None):
    now = now or utcnow()
    try:
        resource = lock_resource(resource_id)
        check_rules(user, resource, start, end, now)
        if find_overlap(resource.id, start, end):
            raise ApiError("This time slot overlaps an existing booking. Pick another slot.", 409)

        booking = Booking(
            user_id=user.id,
            resource_id=resource.id,
            start_time=start,
            end_time=end,
            purpose=(purpose or "")[:255] or None,
            status="pending" if resource.requires_approval else "approved",
            created_at=now,
        )
        if booking.status == "approved":
            booking.decided_at = now
            booking.decision_note = "Approved automatically"
        db.session.add(booking)
        waitlist.mark_booked(user, resource.id, start, end)
        if booking.status == "pending":
            # Only the staff of this resource's area (library or laboratory) receive the request.
            notify_staff(f"New request: {user.full_name} wants {resource.name} on "
                         f"{local_str(start)}.", "request", area=resource.area, include_admins=False)
        db.session.commit()
        return booking
    except Exception:
        db.session.rollback()
        raise


def check_area(staff_user, resource):
    """Library staff may only act on library resources, laboratory staff on laboratory ones."""
    if staff_user.is_staff and not staff_user.handles(resource.area):
        other = "laboratory" if resource.area == "laboratory" else "library"
        raise ApiError(f"{resource.name} belongs to the {other}. Only {other} staff can manage "
                       f"its bookings.", 403)


def reschedule_booking(user, booking, start, end, now=None):
    now = now or utcnow()
    if booking.user_id != user.id and not user.is_staff:
        raise ApiError("You can only change your own bookings.", 403)
    if booking.user_id != user.id:
        check_area(user, booking.resource)
    if booking.status not in ("pending", "approved"):
        raise ApiError("Only pending or approved bookings can be changed.", 409)
    try:
        resource = lock_resource(booking.resource_id)
        check_rules(booking.user, resource, start, end, now)
        if find_overlap(resource.id, start, end, exclude_booking_id=booking.id):
            raise ApiError("This time slot overlaps an existing booking. Pick another slot.", 409)
        old_start, old_end = booking.start_time, booking.end_time
        booking.start_time = start
        booking.end_time = end
        booking.start_reminder_sent = False
        db.session.flush()
        waitlist.slot_freed(resource, old_start, old_end, now)  # the old time may now be free
        if resource.requires_approval:
            booking.status = "pending"
            booking.decided_by = None
            booking.decided_at = None
            booking.decision_note = None
            notify_staff(f"Changed request: {booking.user.full_name} moved {resource.name} to "
                         f"{local_str(start)}.", "request", area=resource.area, include_admins=False)
        db.session.commit()
        return booking
    except Exception:
        db.session.rollback()
        raise


def cancel_booking(user, booking):
    if booking.user_id != user.id and not user.is_staff:
        raise ApiError("You can only cancel your own bookings.", 403)
    if booking.user_id != user.id:
        check_area(user, booking.resource)
    if booking.status not in ("pending", "approved"):
        raise ApiError("Only pending or approved bookings can be cancelled.", 409)
    booking.status = "cancelled"
    if user.id != booking.user_id:
        booking.decision_note = f"Cancelled by {user.full_name}"
        notify(booking.user_id, f"Your booking of {booking.resource.name} was cancelled by staff.",
               "cancelled")
    waitlist.slot_freed(booking.resource, booking.start_time, booking.end_time)
    db.session.commit()
    return booking


def decide_booking(staff_user, booking, approve, note=None, now=None):
    now = now or utcnow()
    note = " ".join((note or "").split())  # tidy spaces and line breaks
    if len(note) > rules.FEEDBACK_MAX_CHARS:
        raise ApiError(f"Keep the feedback under {rules.FEEDBACK_MAX_CHARS} characters.")
    check_area(staff_user, booking.resource)
    if booking.status != "pending":
        raise ApiError("Only pending bookings can be approved or rejected.", 409)
    if approve and booking.resource.status != "available":
        raise ApiError("The resource is not available, so the booking cannot be approved.", 409)
    booking.status = "approved" if approve else "rejected"
    booking.decided_by = staff_user.id
    booking.decided_at = now
    booking.decision_note = note or None
    when = local_str(booking.start_time)
    verb = "approved" if approve else "rejected"
    # The staff member's feedback travels with the notification as a message from them.
    notify(booking.user_id, f"Your booking of {booking.resource.name} on {when} was {verb}.",
           verb, feedback=note, sender=staff_user, link="/my-bookings")
    if not approve:
        waitlist.slot_freed(booking.resource, booking.start_time, booking.end_time, now)
    db.session.commit()
    return booking
