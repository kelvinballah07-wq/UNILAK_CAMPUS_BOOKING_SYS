"""Announcements: general messages from library or laboratory staff to students."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import current_user

from .. import rules
from ..extensions import db
from ..models import Announcement, Notification, User
from ..services.hours import local_to_utc
from ..services.mailer import send_announcement_emails
from ..utils import ApiError, utcnow
from ..auth_utils import login_required, staff_required

bp = Blueprint("announcements", __name__, url_prefix="/api/announcements")

AUDIENCE_LABELS = {"library": "Library", "laboratory": "Laboratory", "all": "Library and laboratory"}


def _current():
    return Announcement.query.filter(Announcement.ends_at > utcnow())


@bp.get("")
@login_required
def list_announcements():
    """Announcements still running, newest first. Staff add ?mine=1 to include their ended ones."""
    staff = current_user.is_staff
    query = Announcement.query if (staff and request.args.get("all")) else _current()
    area = request.args.get("area")
    if area in ("library", "laboratory"):
        query = query.filter(Announcement.audience.in_((area, "all")))
    limit = min(max(int(request.args.get("limit", 50) or 50), 1), 100)
    items = query.order_by(Announcement.created_at.desc()).limit(limit).all()
    return jsonify([a.to_dict(staff_view=staff) for a in items])


def _audience_for(user, wanted):
    """Staff announce for their own desk; admins and staff without a department may choose."""
    if user.area_scope:  # a librarian or a lab technician
        return user.area_scope
    if wanted not in ("all", "library", "laboratory"):
        raise ApiError("Choose who the announcement is from: library, laboratory, or both.")
    return wanted


def _ends_at(value, now):
    if not value:
        return now + timedelta(days=rules.ANNOUNCEMENT_SHOWN_DAYS)
    try:
        day = datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError as err:
        raise ApiError("The end date must look like 2026-12-31.") from err
    # Runs to the end of that day at the desk (Kigali time), stored in UTC like other times
    ends = local_to_utc(datetime.combine(day, time(23, 59), tzinfo=ZoneInfo(rules.LOCAL_TIMEZONE)))
    if ends <= now:
        raise ApiError("The end date must be in the future.")
    if ends > now + timedelta(days=365):
        raise ApiError("An announcement can run for at most a year.")
    return ends


@bp.post("")
@staff_required
def create_announcement():
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    message = (data.get("message") or "").strip()
    if not title:
        raise ApiError("Give the announcement a title.")
    if len(title) > rules.ANNOUNCEMENT_TITLE_MAX:
        raise ApiError(f"Keep the title under {rules.ANNOUNCEMENT_TITLE_MAX} characters.")
    if not message:
        raise ApiError("Write the message.")
    if len(message) > rules.ANNOUNCEMENT_MAX_CHARS:
        raise ApiError(f"Keep the message under {rules.ANNOUNCEMENT_MAX_CHARS} characters.")
    now = utcnow()
    audience = _audience_for(current_user, data.get("audience", "all"))
    announcement = Announcement(title=title, message=message, audience=audience,
                                sender_id=current_user.id, created_at=now,
                                ends_at=_ends_at(data.get("ends_on"), now),
                                emailed=bool(data.get("send_email")))
    db.session.add(announcement)
    db.session.flush()

    # Every student gets it in the notification bar, with the sender's name and photo
    students = User.query.filter(User.role == "student", User.deactivated_at.is_(None)).all()
    label = AUDIENCE_LABELS[audience]
    db.session.bulk_save_objects([
        Notification(user_id=s.id, kind="announcement", message=f"{label}: {title}"[:255],
                     feedback=message, sender_id=current_user.id, link="/announcements")
        for s in students
    ])
    announcement.recipients = len(students)
    db.session.commit()

    if announcement.emailed:
        # Students who turned reminder emails off in Settings are left out, as with reminders
        to = [(s.email, s.full_name) for s in students if s.email_verified and s.email_reminders]
        send_announcement_emails(current_app._get_current_object(), to, title, message,
                                 f"{current_user.full_name}, {label}")
    return jsonify(announcement.to_dict(staff_view=True)), 201


@bp.delete("/<int:announcement_id>")
@staff_required
def end_announcement(announcement_id):
    """Take an announcement off the list now. Notifications already sent stay with students."""
    announcement = db.session.get(Announcement, announcement_id)
    if announcement is None:
        raise ApiError("Announcement not found.", 404)
    if current_user.role != "admin" and announcement.sender_id != current_user.id:
        raise ApiError("Only the person who posted it, or an administrator, can end it.", 403)
    announcement.ends_at = min(announcement.ends_at, utcnow())
    db.session.commit()
    return jsonify(announcement.to_dict(staff_view=True))
