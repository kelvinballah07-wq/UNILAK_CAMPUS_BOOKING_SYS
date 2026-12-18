"""Scheduled checks (Chapter 4, section 4.6.6).

Run by `flask run-checks` (for a cron job), by staff from the app, and
automatically at most once a minute when the API receives requests.
"""
from datetime import timedelta

from .. import rules
from ..extensions import db
from ..models import Booking, Resource, User
from ..utils import utcnow
from flask import current_app

from ..utils import local_str
from .maintenance import check_and_flag
from .notify import notify, notify_staff
from .scoring import apply_score, end_suspension_if_expired
from . import waitlist


def _remind(booking, message, subject):
    """In-app reminder, plus an email unless the student switched reminder emails off."""
    notify(booking.user_id, message, "reminder", link="/my-bookings")
    if booking.user.email_reminders:
        from .mailer import send_plain_notice
        try:
            send_plain_notice(booking.user, subject, message, "/my-bookings", "See my bookings")
        except Exception:  # noqa: BLE001 - a mail problem must not stop the checks
            current_app.logger.exception("Reminder email to %s failed", booking.user.email)


def send_reminders(now):
    """Remind students shortly before a booking starts and before equipment is due back."""
    sent = 0
    if not rules.REMINDERS_ENABLED:
        return sent
    soon = now + timedelta(minutes=rules.REMIND_BEFORE_START_MINUTES)
    for booking in Booking.query.filter(Booking.status == "approved",
                                        Booking.start_reminder_sent.is_(False),
                                        Booking.start_time > now, Booking.start_time <= soon).all():
        booking.start_reminder_sent = True
        # Booked only minutes ago: the student already knows, so no reminder
        if booking.created_at and booking.created_at > booking.start_time - timedelta(
                minutes=rules.REMIND_BEFORE_START_MINUTES):
            continue
        resource = booking.resource
        if resource.is_equipment:
            desk = "laboratory" if resource.area == "laboratory" else "library"
            message = (f"Reminder: collect {resource.name} at the {desk} desk from "
                       f"{local_str(booking.start_time - timedelta(minutes=rules.CHECKOUT_EARLY_MINUTES), '%H:%M')}. "
                       f"Not collected by {local_str(booking.start_time + timedelta(minutes=rules.NO_SHOW_AFTER_MINUTES), '%H:%M')} "
                       f"counts as a no-show.")
            subject = f"Reminder: collect {resource.name} today"
        else:
            message = (f"Reminder: your booking of {resource.name} starts at "
                       f"{local_str(booking.start_time, '%H:%M')}. Cancel it from My bookings if "
                       f"you no longer need it.")
            subject = f"Reminder: {resource.name} at {local_str(booking.start_time, '%H:%M')}"
        _remind(booking, message, subject)
        sent += 1

    due = now + timedelta(minutes=rules.REMIND_BEFORE_DUE_MINUTES)
    for booking in Booking.query.filter(Booking.status == "checked_out",
                                        Booking.due_reminder_sent.is_(False),
                                        Booking.end_time > now, Booking.end_time <= due).all():
        booking.due_reminder_sent = True
        message = (f"Reminder: please return {booking.resource.name} by "
                   f"{local_str(booking.end_time, '%H:%M on %d %b')}. Late returns lose "
                   f"{rules.LATE_PENALTY} reliability points.")
        _remind(booking, message, f"Return {booking.resource.name} by {local_str(booking.end_time, '%H:%M')}")
        sent += 1
    return sent


def run_checks(now=None):
    now = now or utcnow()
    summary = {"suspensions_ended": 0, "no_shows": 0, "completed": 0, "expired": 0,
               "overdue_alerts": 0, "flagged": 0, "reminders": 0, "waitlist_notified": 0,
               "waitlist_expired": 0}

    for user in User.query.filter(User.suspended_until.isnot(None),
                                  User.suspended_until <= now).all():
        if end_suspension_if_expired(user, now):
            summary["suspensions_ended"] += 1

    # Equipment not collected within the window -> no-show
    no_show_cutoff = now - timedelta(minutes=rules.NO_SHOW_AFTER_MINUTES)
    late_pickups = (
        Booking.query.join(Resource)
        .filter(Booking.status == "approved", Resource.is_equipment.is_(True),
                Booking.start_time < no_show_cutoff)
        .all()
    )
    for booking in late_pickups:
        booking.status = "no_show"
        apply_score(booking.user, -rules.NO_SHOW_PENALTY,
                    f"No-show: {booking.resource.name} was not collected", booking, now)
        summary["no_shows"] += 1
        # The rest of the uncollected booking is free for someone on the waiting list
        summary["waitlist_notified"] += waitlist.slot_freed(booking.resource, now, booking.end_time, now)

    # Room and computer bookings simply finish when their time is over
    finished = (
        Booking.query.join(Resource)
        .filter(Booking.status == "approved", Resource.is_equipment.is_(False),
                Booking.end_time <= now)
        .all()
    )
    for booking in finished:
        booking.status = "completed"
        summary["completed"] += 1

    # Requests nobody approved in time
    for booking in Booking.query.filter(Booking.status == "pending", Booking.start_time <= now).all():
        booking.status = "cancelled"
        booking.decision_note = "Expired: not approved before the start time"
        notify(booking.user_id,
               f"Your request for {booking.resource.name} expired before it was approved.",
               "cancelled")
        summary["expired"] += 1
        if booking.end_time > now:
            summary["waitlist_notified"] += waitlist.slot_freed(booking.resource, now,
                                                                booking.end_time, now)

    # Overdue alerts, sent once per booking
    for booking in Booking.query.filter(Booking.status == "checked_out", Booking.end_time < now,
                                        Booking.overdue_notified.is_(False)).all():
        booking.overdue_notified = True
        notify(booking.user_id,
               f"{booking.resource.name} is overdue. Please return it to the desk now. "
               f"Late returns lose {rules.LATE_PENALTY} points, plus "
               f"{rules.LATE_PENALTY_PER_EXTRA_DAY} for each extra day.", "overdue")
        notify_staff(f"{booking.resource.name} is overdue from {booking.user.full_name}.", "overdue",
                     area=booking.resource.area)
        summary["overdue_alerts"] += 1

    summary["reminders"] = send_reminders(now)
    summary["waitlist_expired"] = waitlist.expire(now)

    # Time-based maintenance flags
    for resource in Resource.query.filter_by(is_equipment=True, status="available").all():
        if check_and_flag(resource, now):
            summary["flagged"] += 1

    db.session.commit()
    return summary
