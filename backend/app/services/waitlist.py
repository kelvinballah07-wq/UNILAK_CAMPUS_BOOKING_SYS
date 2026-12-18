"""Waiting list: students ask to be told when a taken time becomes free.

When a booking is cancelled, rejected, expires, is not collected, or an item comes back
early, the students waiting for that time are notified if the whole time they asked for
is now free. Whoever books first gets it; the entry of a student who books is closed.
"""
from flask import current_app

from .. import rules
from ..extensions import db
from ..models import Booking, WaitlistEntry
from ..utils import ApiError, duration_text, local_str, utcnow
from .notify import notify

ACTIVE = ("waiting", "notified")


def _is_free(resource_id, start, end, exclude_booking_id=None):
    query = Booking.query.filter(Booking.resource_id == resource_id,
                                 Booking.status.in_(rules.ACTIVE_STATUSES),
                                 Booking.start_time < end, Booking.end_time > start)
    if exclude_booking_id:
        query = query.filter(Booking.id != exclude_booking_id)
    return query.first() is None


def join(user, resource, start, end, now=None):
    """Add a student to the waiting list for a taken time."""
    from .booking import check_rules  # avoid a circular import

    now = now or utcnow()
    if user.role != "student":
        raise ApiError("Only students join waiting lists.", 403)
    check_rules(user, resource, start, end, now)
    if _is_free(resource.id, start, end):
        raise ApiError("This time is free, so you can book it straight away.", 409)
    active = WaitlistEntry.query.filter(WaitlistEntry.user_id == user.id,
                                       WaitlistEntry.status.in_(ACTIVE))
    if active.filter(WaitlistEntry.resource_id == resource.id,
                     WaitlistEntry.start_time < end, WaitlistEntry.end_time > start).first():
        raise ApiError("You are already on the waiting list for this time.", 409)
    if active.count() >= rules.MAX_WAITLIST_ENTRIES:
        raise ApiError(f"You can wait for at most {rules.MAX_WAITLIST_ENTRIES} times at once. "
                       f"Leave one from My bookings first.", 409)
    entry = WaitlistEntry(user_id=user.id, resource_id=resource.id, start_time=start,
                          end_time=end, created_at=now)
    db.session.add(entry)
    db.session.commit()
    return entry


def slot_freed(resource, start, end, now=None, exclude_booking_id=None):
    """Tell waiting students when [start, end) of a resource has become free.

    Call after the change that freed it, before or after commit. Returns how many were told.
    """
    now = now or utcnow()
    if resource.status != "available":
        return 0
    entries = (WaitlistEntry.query
               .filter(WaitlistEntry.resource_id == resource.id, WaitlistEntry.status == "waiting",
                       WaitlistEntry.start_time < end, WaitlistEntry.end_time > start,
                       WaitlistEntry.start_time > now)
               .order_by(WaitlistEntry.created_at).all())
    told = 0
    for entry in entries:
        if not _is_free(resource.id, entry.start_time, entry.end_time, exclude_booking_id):
            continue
        entry.status = "notified"
        entry.notified_at = now
        length = duration_text((entry.end_time - entry.start_time).total_seconds() / 3600)
        message = (f"Good news: {resource.name} is now free on {local_str(entry.start_time)} "
                   f"for {length}, the time you were waiting for. Book it before someone else does.")
        notify(entry.user_id, message, "waitlist", link=f"/resources/{resource.id}")
        _email(entry.user, f"{resource.name} is free: book it now", message,
               f"/resources/{resource.id}", "Book it now")
        told += 1
    return told


def mark_booked(user, resource_id, start, end):
    """Close a student's waiting-list entries that their new booking covers."""
    for entry in WaitlistEntry.query.filter(
            WaitlistEntry.user_id == user.id, WaitlistEntry.resource_id == resource_id,
            WaitlistEntry.status.in_(ACTIVE),
            WaitlistEntry.start_time < end, WaitlistEntry.end_time > start).all():
        entry.status = "booked"


def expire(now=None):
    """Close entries whose time has started. Returns how many."""
    now = now or utcnow()
    entries = WaitlistEntry.query.filter(WaitlistEntry.status.in_(ACTIVE),
                                         WaitlistEntry.start_time <= now).all()
    for entry in entries:
        entry.status = "expired"
    return len(entries)


def _email(user, subject, text, path, button):
    """Best-effort email; a mail problem must never block the booking system."""
    from .mailer import send_plain_notice
    try:
        send_plain_notice(user, subject, text, path, button)
    except Exception:  # noqa: BLE001
        current_app.logger.exception("Could not send email to %s", user.email)
