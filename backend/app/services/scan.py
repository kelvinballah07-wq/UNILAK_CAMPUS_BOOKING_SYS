"""QR check-out and check-in of equipment (Chapter 4, UC3 and 4.6.3)."""
from datetime import timedelta

from .. import rules
from ..extensions import db
from ..models import Booking, Resource, UsageLog
from ..utils import ApiError, local_str, utcnow
from .maintenance import check_and_flag, flag_resource
from .notify import notify, notify_staff
from .scoring import apply_score, late_penalty
from . import waitlist

CONDITION_LABELS = {"ok": "in good condition", "damaged": "damaged",
                    "missing_parts": "with missing parts"}


def find_scan_target(staff_user, code, now=None):
    """Work out what a scan would do, without changing anything.

    Returns ("check_in", booking) if the item is out, else ("check_out", booking) for the
    approved booking whose collection window includes the current time.
    """
    now = now or utcnow()
    code = (code or "").strip().upper()
    resource = Resource.query.filter_by(qr_token=code).first()
    if resource is None:
        raise ApiError("No resource has this QR code.", 404)
    if not resource.is_equipment:
        raise ApiError(f"{resource.name} is not equipment that is checked out.", 400)
    if not staff_user.handles(resource.area):
        desk = "laboratory" if resource.area == "laboratory" else "library"
        raise ApiError(f"{resource.name} belongs to the {desk}. Scan it at the {desk} desk.", 403)

    out = Booking.query.filter_by(resource_id=resource.id, status="checked_out").first()
    if out:
        return "check_in", out

    window_start = now - timedelta(minutes=rules.NO_SHOW_AFTER_MINUTES)
    window_end = now + timedelta(minutes=rules.CHECKOUT_EARLY_MINUTES)
    booking = (
        Booking.query.filter(
            Booking.resource_id == resource.id,
            Booking.status == "approved",
            Booking.start_time >= window_start,
            Booking.start_time <= window_end,
        )
        .order_by(Booking.start_time)
        .first()
    )
    if booking is None:
        pending = Booking.query.filter(
            Booking.resource_id == resource.id,
            Booking.status == "pending",
            Booking.start_time >= window_start,
            Booking.start_time <= window_end,
        ).first()
        if pending:
            raise ApiError("The booking for this item is still waiting for approval.", 409)
        raise ApiError(
            f"No approved booking of {resource.name} is ready for collection now. "
            f"Items can be collected from {rules.CHECKOUT_EARLY_MINUTES} minutes before "
            f"to {rules.NO_SHOW_AFTER_MINUTES} minutes after the booking starts.",
            409,
        )
    return "check_out", booking


def scan(staff_user, code, now=None, condition=None, note=None):
    """Handle one scan of an item's QR code at the service desk.

    If the item is out, the scan checks it in, recording its condition (default: OK).
    Otherwise it checks out the booking that is due for collection.
    """
    now = now or utcnow()
    action, booking = find_scan_target(staff_user, code, now)
    if action == "check_in":
        return check_in(staff_user, booking, now, condition, note)
    return check_out(staff_user, booking, now)


def check_out(staff_user, booking, now=None):
    now = now or utcnow()
    booking.status = "checked_out"
    db.session.add(UsageLog(booking_id=booking.id, checked_out_at=now, checked_out_by=staff_user.id))
    db.session.commit()
    return {
        "action": "checked_out",
        "message": f"{booking.resource.name} checked out to {booking.user.full_name}. "
                   f"Due back {local_str(booking.end_time)}.",
        "booking": booking.to_dict(),
    }


def check_in(staff_user, booking, now=None, condition=None, note=None):
    now = now or utcnow()
    condition = condition or "ok"
    if condition not in CONDITION_LABELS:
        raise ApiError("Condition must be ok, damaged or missing_parts.")
    note = " ".join((note or "").split())[:500] or None
    if condition != "ok" and not note:
        raise ApiError("Describe the damage or what is missing, so the item can be repaired.")
    log = booking.usage_log
    if log is None:  # should not happen, but keep the record consistent
        log = UsageLog(booking_id=booking.id, checked_out_at=booking.start_time,
                       checked_out_by=staff_user.id)
        db.session.add(log)
    log.returned_at = now
    log.returned_to = staff_user.id
    minutes_late = max(0, int((now - booking.end_time).total_seconds() // 60))
    log.minutes_late = minutes_late
    log.return_condition = condition
    log.return_note = note
    booking.status = "completed"
    returned_early = now < booking.end_time

    student = booking.user
    if minutes_late > 0:
        change = late_penalty(minutes_late)
        apply_score(student, change, f"Returned {booking.resource.name} {minutes_late} min late",
                    booking, now)
    elif condition == "ok":
        # On time and in good condition earns the bonus; a damaged return earns nothing
        apply_score(student, rules.ON_TIME_BONUS, f"Returned {booking.resource.name} on time",
                    booking, now)

    resource = booking.resource
    resource.uses_since_service += 1
    damage = None
    if condition != "ok":
        # A damaged item is taken out of service straight away
        damage = f"Returned {CONDITION_LABELS[condition]} by {student.full_name}: {note}"
        notify(student.id, f"Staff recorded {resource.name} as {CONDITION_LABELS[condition]} when you "
                           f"returned it. Note: {note}", "damage", link="/my-bookings")
    if damage:
        open_record = None
        if resource.status == "flagged":
            from ..models import MaintenanceRecord
            open_record = (MaintenanceRecord.query.filter_by(resource_id=resource.id, cleared_at=None)
                           .order_by(MaintenanceRecord.flagged_at.desc()).first())
        if open_record:
            open_record.notes = f"{open_record.notes}\n{damage}" if open_record.notes else damage
            flagged = open_record
        else:
            flagged = flag_resource(resource, "damage", notes=damage, now=now)
    else:
        flagged = check_and_flag(resource, now)
    if returned_early and not flagged:
        waitlist.slot_freed(resource, now, booking.end_time, now)
    db.session.commit()

    message = f"{resource.name} returned by {student.full_name}"
    message += f", {minutes_late} min late" if minutes_late else " on time"
    message += "." if condition == "ok" else f", {CONDITION_LABELS[condition]}."
    if flagged:
        message += " The item has now been flagged for maintenance."
    return {"action": "checked_in", "message": message, "booking": booking.to_dict(),
            "flagged": bool(flagged)}
