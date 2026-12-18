"""Maintenance auto-flag and downtime tracking (Chapter 4, section 4.6.5)."""
from datetime import timedelta

from ..extensions import db
from ..models import Booking, MaintenanceRecord
from ..utils import ApiError, utcnow
from .notify import notify, notify_staff


def due_reason(resource, now=None):
    """Return why an item is due for service, or None if it is not due."""
    now = now or utcnow()
    if not resource.is_equipment or resource.status != "available":
        return None
    if resource.uses_since_service >= resource.max_uses_before_service:
        return "usage_count"
    if resource.last_service_at and (
        now - resource.last_service_at >= timedelta(days=resource.service_interval_days)
    ):
        return "time_interval"
    return None


def check_and_flag(resource, now=None):
    reason = due_reason(resource, now)
    if reason:
        return flag_resource(resource, reason, now=now)
    return None


def flag_resource(resource, reason, notes=None, now=None):
    """Take an item out of service: block bookings, cancel future ones, log downtime."""
    now = now or utcnow()
    if resource.status == "flagged":
        raise ApiError("This resource is already flagged for maintenance.", 409)
    if resource.status == "retired":
        raise ApiError("A retired resource cannot be flagged.", 409)

    resource.status = "flagged"
    record = MaintenanceRecord(
        resource_id=resource.id,
        reason=reason,
        flagged_at=now,
        uses_at_flag=resource.uses_since_service,
        notes=notes,
    )
    db.session.add(record)

    upcoming = Booking.query.filter(
        Booking.resource_id == resource.id,
        Booking.status.in_(("pending", "approved")),
        Booking.end_time > now,
    ).all()
    for booking in upcoming:
        booking.status = "cancelled"
        booking.decision_note = "Cancelled: item flagged for maintenance"
        notify(
            booking.user_id,
            f"Your booking of {resource.name} was cancelled because the item needs maintenance.",
            "cancelled",
        )

    why = {
        "usage_count": f"reached {resource.uses_since_service} uses",
        "time_interval": f"passed {resource.service_interval_days} days since its last service",
        "manual": "was flagged by staff",
        "damage": "was returned damaged or with missing parts",
    }[reason]
    notify_staff(f"{resource.name} {why} and is flagged for maintenance.", "maintenance",
                 area=resource.area)
    return record


def clear_flag(resource, staff_user, notes=None, now=None):
    """Return an item to service after maintenance and record the downtime."""
    now = now or utcnow()
    if resource.status != "flagged":
        raise ApiError("This resource is not flagged.", 409)
    record = (
        MaintenanceRecord.query.filter_by(resource_id=resource.id, cleared_at=None)
        .order_by(MaintenanceRecord.flagged_at.desc())
        .first()
    )
    if record:
        record.cleared_at = now
        record.cleared_by = staff_user.id
        record.downtime_minutes = int((now - record.flagged_at).total_seconds() // 60)
        if notes:
            record.notes = (record.notes + "\n" if record.notes else "") + notes
    resource.status = "available"
    resource.uses_since_service = 0
    resource.last_service_at = now
    return record
