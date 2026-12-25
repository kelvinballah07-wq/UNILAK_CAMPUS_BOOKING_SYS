"""Database models. They follow the ERD and data dictionary in Chapter 4 (4.5)."""
import secrets

from sqlalchemy.dialects.mysql import MEDIUMBLOB

from werkzeug.security import check_password_hash, generate_password_hash

from . import rules
from .extensions import db
from .utils import iso, utcnow

ROLES = ("student", "staff", "admin")
AREAS = ("library", "laboratory")
RESOURCE_TYPES = ("room", "computer", "equipment", "book")
RESOURCE_STATUSES = ("available", "flagged", "retired")
BOOKING_STATUSES = (
    "pending", "approved", "rejected", "cancelled", "checked_out", "completed", "no_show",
)
FLAG_REASONS = ("usage_count", "time_interval", "manual", "damage")
RETURN_CONDITIONS = ("ok", "damaged", "missing_parts")
WAITLIST_STATUSES = ("waiting", "notified", "booked", "cancelled", "expired")
ANNOUNCEMENT_AUDIENCES = ("all", "library", "laboratory")


def new_qr_token():
    return "RES-" + secrets.token_hex(4).upper()


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.Enum(*ROLES, name="user_role"), nullable=False, default="student")
    reg_number = db.Column(db.String(30))
    reliability_score = db.Column(db.Integer, nullable=False, default=rules.START_SCORE)
    # Staff only: the area they run. Library staff handle library bookings, laboratory staff
    # handle laboratory bookings. Empty means both (admins, or staff not yet assigned).
    department = db.Column(db.Enum(*AREAS, name="user_department"))
    # Students can switch off reminder emails (the in-app notifications still arrive)
    email_reminders = db.Column(db.Boolean, nullable=False, default=True)
    # Sign-in protection: wrong passwords in a row, and the lock that follows too many
    failed_logins = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime)
    suspended_until = db.Column(db.DateTime)
    # Accounts are created by an administrator; a student can sign in only after setting a
    # password from the invitation email, which also proves the email address.
    activated = db.Column(db.Boolean, nullable=False, default=True)
    invited_at = db.Column(db.DateTime)
    # Set by an administrator when the account is turned off (student left, account misused).
    # The account and its history stay; it cannot sign in or book until reactivated.
    deactivated_at = db.Column(db.DateTime)
    thesis_terms_at = db.Column(db.DateTime)  # when the student accepted the thesis reading agreement
    email_verified = db.Column(db.Boolean, nullable=False, default=False)
    email_verified_at = db.Column(db.DateTime)
    # Changes every time a new photo is uploaded, so browsers never show an old one.
    photo_key = db.Column(db.String(40))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    photo = db.relationship("ProfilePhoto", uselist=False, cascade="all, delete-orphan",
                            lazy="select")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_staff(self):
        return self.role in ("staff", "admin")

    @property
    def area_scope(self):
        """The one area this user handles, or None when they handle both."""
        if self.role == "staff" and self.department in AREAS:
            return self.department
        return None

    def handles(self, area):
        return self.is_staff and (self.area_scope is None or self.area_scope == area)

    def is_suspended(self, now=None):
        return self.suspended_until is not None and self.suspended_until > (now or utcnow())

    def to_dict(self):
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "role": self.role,
            "department": self.department if self.role == "staff" else None,
            "email_reminders": self.email_reminders,
            "reg_number": self.reg_number,
            "reliability_score": self.reliability_score,
            "suspended_until": iso(self.suspended_until),
            "is_suspended": self.is_suspended(),
            "email_verified": self.email_verified,
            "activated": self.activated,
            "invited_at": iso(self.invited_at),
            "deactivated_at": iso(self.deactivated_at),
            "photo_url": f"/api/photos/{self.photo_key}" if self.photo_key else None,
            "created_at": iso(self.created_at),
        }


class ProfilePhoto(db.Model):
    """A user's profile photo, kept apart from users so user lists stay light."""
    __tablename__ = "profile_photos"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    mime_type = db.Column(db.String(20), nullable=False)
    data = db.Column(db.LargeBinary().with_variant(MEDIUMBLOB(), "mysql"), nullable=False)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class Resource(db.Model):
    __tablename__ = "resources"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    area = db.Column(db.Enum(*AREAS, name="resource_area"), nullable=False)
    resource_type = db.Column(db.Enum(*RESOURCE_TYPES, name="resource_type"), nullable=False)
    location = db.Column(db.String(120))
    description = db.Column(db.Text)
    is_equipment = db.Column(db.Boolean, nullable=False, default=False)
    requires_approval = db.Column(db.Boolean, nullable=False, default=False)
    max_hours = db.Column(db.Integer, nullable=False, default=rules.DEFAULT_MAX_HOURS)
    status = db.Column(
        db.Enum(*RESOURCE_STATUSES, name="resource_status"), nullable=False, default="available"
    )
    qr_token = db.Column(db.String(64), unique=True, nullable=False, default=new_qr_token)
    max_uses_before_service = db.Column(
        db.Integer, nullable=False, default=rules.DEFAULT_MAX_USES_BEFORE_SERVICE
    )
    service_interval_days = db.Column(
        db.Integer, nullable=False, default=rules.DEFAULT_SERVICE_INTERVAL_DAYS
    )
    uses_since_service = db.Column(db.Integer, nullable=False, default=0)
    last_service_at = db.Column(db.DateTime, default=utcnow)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    def to_dict(self, staff_view=False):
        data = {
            "id": self.id,
            "name": self.name,
            "area": self.area,
            "resource_type": self.resource_type,
            "location": self.location,
            "description": self.description,
            "is_equipment": self.is_equipment,
            "requires_approval": self.requires_approval,
            "max_hours": self.max_hours,
            "status": self.status,
        }
        if staff_view:
            data.update({
                "qr_token": self.qr_token,
                "max_uses_before_service": self.max_uses_before_service,
                "service_interval_days": self.service_interval_days,
                "uses_since_service": self.uses_since_service,
                "last_service_at": iso(self.last_service_at),
            })
        return data


class Booking(db.Model):
    __tablename__ = "bookings"
    __table_args__ = (db.Index("ix_bookings_resource_time", "resource_id", "start_time", "end_time"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    resource_id = db.Column(db.Integer, db.ForeignKey("resources.id"), nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    purpose = db.Column(db.String(255))
    status = db.Column(
        db.Enum(*BOOKING_STATUSES, name="booking_status"), nullable=False, default="pending"
    )
    decided_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    decided_at = db.Column(db.DateTime)
    decision_note = db.Column(db.Text)  # staff feedback sent with the decision
    overdue_notified = db.Column(db.Boolean, nullable=False, default=False)
    start_reminder_sent = db.Column(db.Boolean, nullable=False, default=False)
    due_reminder_sent = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", foreign_keys=[user_id])
    resource = db.relationship("Resource")
    decider = db.relationship("User", foreign_keys=[decided_by])
    usage_log = db.relationship("UsageLog", uselist=False, back_populates="booking")

    def is_overdue(self, now=None):
        return self.status == "checked_out" and self.end_time < (now or utcnow())

    def to_dict(self, include_user=True):
        data = {
            "id": self.id,
            "resource_id": self.resource_id,
            "resource_name": self.resource.name if self.resource else None,
            "resource_area": self.resource.area if self.resource else None,
            "is_equipment": self.resource.is_equipment if self.resource else None,
            "start_time": iso(self.start_time),
            "end_time": iso(self.end_time),
            "purpose": self.purpose,
            "status": self.status,
            "is_overdue": self.is_overdue(),
            "decided_by": self.decider.full_name if self.decider else None,
            "decided_by_photo": (f"/api/photos/{self.decider.photo_key}"
                                 if self.decider and self.decider.photo_key else None),
            "decided_at": iso(self.decided_at),
            "decision_note": self.decision_note,
            "created_at": iso(self.created_at),
        }
        if include_user and self.user:
            data["user"] = {
                "id": self.user.id,
                "full_name": self.user.full_name,
                "reg_number": self.user.reg_number,
                "reliability_score": self.user.reliability_score,
                "photo_url": f"/api/photos/{self.user.photo_key}" if self.user.photo_key else None,
            }
        if self.usage_log:
            data["usage"] = self.usage_log.to_dict()
        return data


class UsageLog(db.Model):
    __tablename__ = "usage_logs"

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), unique=True, nullable=False)
    checked_out_at = db.Column(db.DateTime, nullable=False)
    checked_out_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    returned_at = db.Column(db.DateTime)
    returned_to = db.Column(db.Integer, db.ForeignKey("users.id"))
    minutes_late = db.Column(db.Integer, nullable=False, default=0)
    # Recorded by staff when the item comes back (Chapter 4, condition check at return)
    return_condition = db.Column(db.Enum(*RETURN_CONDITIONS, name="return_condition"))
    return_note = db.Column(db.Text)

    booking = db.relationship("Booking", back_populates="usage_log")

    def to_dict(self):
        return {
            "checked_out_at": iso(self.checked_out_at),
            "returned_at": iso(self.returned_at),
            "minutes_late": self.minutes_late,
            "return_condition": self.return_condition,
            "return_note": self.return_note,
        }


class MaintenanceRecord(db.Model):
    __tablename__ = "maintenance_records"

    id = db.Column(db.Integer, primary_key=True)
    resource_id = db.Column(db.Integer, db.ForeignKey("resources.id"), nullable=False, index=True)
    reason = db.Column(db.Enum(*FLAG_REASONS, name="flag_reason"), nullable=False)
    flagged_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    uses_at_flag = db.Column(db.Integer, nullable=False, default=0)
    cleared_at = db.Column(db.DateTime)
    cleared_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    notes = db.Column(db.Text)
    downtime_minutes = db.Column(db.Integer)

    resource = db.relationship("Resource")
    clearer = db.relationship("User")

    def to_dict(self):
        return {
            "id": self.id,
            "resource_id": self.resource_id,
            "resource_name": self.resource.name if self.resource else None,
            "reason": self.reason,
            "flagged_at": iso(self.flagged_at),
            "uses_at_flag": self.uses_at_flag,
            "cleared_at": iso(self.cleared_at),
            "cleared_by": self.clearer.full_name if self.clearer else None,
            "notes": self.notes,
            "downtime_minutes": self.downtime_minutes,
        }


class ScoreEvent(db.Model):
    __tablename__ = "score_events"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"))
    change = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    score_after = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "booking_id": self.booking_id,
            "change": self.change,
            "reason": self.reason,
            "score_after": self.score_after,
            "created_at": iso(self.created_at),
        }


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    message = db.Column(db.String(255), nullable=False)
    kind = db.Column(db.String(30), nullable=False, default="info")
    # A personal message from a staff member, e.g. feedback on an approved or rejected request
    feedback = db.Column(db.Text)
    link = db.Column(db.String(255))  # a page in the app the notification points to
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    sender = db.relationship("User", foreign_keys=[sender_id])

    def to_dict(self):
        data = {
            "id": self.id,
            "message": self.message,
            "kind": self.kind,
            "feedback": self.feedback,
            "link": self.link,
            "sender": None,
            "is_read": self.is_read,
            "created_at": iso(self.created_at),
        }
        if self.sender:
            data["sender"] = {
                "id": self.sender.id,
                "full_name": self.sender.full_name,
                "photo_url": f"/api/photos/{self.sender.photo_key}" if self.sender.photo_key else None,
            }
        return data


class OpeningHours(db.Model):
    """When a desk is open on each day of the week. No rows for an area means always open."""
    __tablename__ = "opening_hours"
    __table_args__ = (db.UniqueConstraint("area", "weekday", name="uq_opening_hours_area_day"),)

    id = db.Column(db.Integer, primary_key=True)
    area = db.Column(db.Enum(*AREAS, name="hours_area"), nullable=False)
    weekday = db.Column(db.Integer, nullable=False)  # 0 = Monday ... 6 = Sunday
    opens = db.Column(db.Time)   # both empty = closed all day
    closes = db.Column(db.Time)

    def to_dict(self):
        return {
            "weekday": self.weekday,
            "closed": self.opens is None or self.closes is None,
            "opens": self.opens.strftime("%H:%M") if self.opens else None,
            "closes": self.closes.strftime("%H:%M") if self.closes else None,
        }


class Closure(db.Model):
    """Days a desk is closed (public holidays, exam weeks). Empty area = both desks."""
    __tablename__ = "closures"

    id = db.Column(db.Integer, primary_key=True)
    area = db.Column(db.Enum(*AREAS, name="closure_area"))
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(120), nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "area": self.area,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "reason": self.reason,
        }


class WaitlistEntry(db.Model):
    """A student waiting for a time that is taken; told if it becomes free."""
    __tablename__ = "waitlist_entries"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    resource_id = db.Column(db.Integer, db.ForeignKey("resources.id"), nullable=False, index=True)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.Enum(*WAITLIST_STATUSES, name="waitlist_status"),
                       nullable=False, default="waiting")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    notified_at = db.Column(db.DateTime)

    user = db.relationship("User")
    resource = db.relationship("Resource")

    def to_dict(self):
        return {
            "id": self.id,
            "resource_id": self.resource_id,
            "resource_name": self.resource.name if self.resource else None,
            "resource_area": self.resource.area if self.resource else None,
            "start_time": iso(self.start_time),
            "end_time": iso(self.end_time),
            "status": self.status,
            "created_at": iso(self.created_at),
            "notified_at": iso(self.notified_at),
        }


class Announcement(db.Model):
    """A general message from library or laboratory staff to students.

    Every student receives it in the notification bar (and by email if the sender chose so);
    it is also listed on the Announcements page until it ends.
    """
    __tablename__ = "announcements"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(rules.ANNOUNCEMENT_TITLE_MAX), nullable=False)
    message = db.Column(db.Text, nullable=False)
    # Which desk it is from: library, laboratory, or all (an administrator, for both)
    audience = db.Column(db.Enum(*ANNOUNCEMENT_AUDIENCES, name="announcement_audience"),
                         nullable=False, default="all")
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    emailed = db.Column(db.Boolean, nullable=False, default=False)
    recipients = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    ends_at = db.Column(db.DateTime, nullable=False)  # no longer listed after this

    sender = db.relationship("User")

    def to_dict(self, staff_view=False):
        data = {
            "id": self.id,
            "title": self.title,
            "message": self.message,
            "audience": self.audience,
            "created_at": iso(self.created_at),
            "ends_at": iso(self.ends_at),
            "sender": None,
        }
        if self.sender:
            data["sender"] = {
                "id": self.sender.id,
                "full_name": self.sender.full_name,
                "photo_url": f"/api/photos/{self.sender.photo_key}" if self.sender.photo_key else None,
            }
        if staff_view:
            data.update({"emailed": self.emailed, "recipients": self.recipients,
                         "sender_id": self.sender_id})
        return data


class Thesis(db.Model):
    """A past student's final-year project, added by library staff for students to read."""
    __tablename__ = "theses"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    author_name = db.Column(db.String(120), nullable=False)
    supervisor = db.Column(db.String(120))
    department = db.Column(db.String(60), nullable=False)
    year = db.Column(db.Integer, nullable=False, index=True)
    abstract = db.Column(db.Text, nullable=False)
    keywords = db.Column(db.String(255))
    # Kept for the record and checked on entry (rules.THESIS_MIN_MARK); never shown to students
    final_mark = db.Column(db.Float, nullable=False)
    allow_download = db.Column(db.Boolean, nullable=False, default=False)
    consent_confirmed = db.Column(db.Boolean, nullable=False, default=False)
    file_name = db.Column(db.String(255))
    file_size = db.Column(db.Integer, nullable=False, default=0)
    page_count = db.Column(db.Integer, nullable=False, default=0)
    views = db.Column(db.Integer, nullable=False, default=0)
    downloads = db.Column(db.Integer, nullable=False, default=0)
    added_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    adder = db.relationship("User")
    chunks = db.relationship("ThesisChunk", cascade="all, delete-orphan", lazy="dynamic",
                             order_by="ThesisChunk.seq")

    def citation(self):
        return (f"{self.author_name} ({self.year}). {self.title} "
                "[Final-year project, University of Lay Adventists of Kigali].")

    def to_dict(self, staff_view=False):
        data = {
            "id": self.id,
            "title": self.title,
            "author_name": self.author_name,
            "supervisor": self.supervisor,
            "department": self.department,
            "year": self.year,
            "abstract": self.abstract,
            "keywords": [k.strip() for k in (self.keywords or "").split(",") if k.strip()],
            "allow_download": self.allow_download,
            "page_count": self.page_count,
            "citation": self.citation(),
            "created_at": iso(self.created_at),
        }
        if staff_view:
            data.update({
                "final_mark": self.final_mark,
                "file_name": self.file_name,
                "file_size": self.file_size,
                "views": self.views,
                "downloads": self.downloads,
                "added_by": self.adder.full_name if self.adder else None,
            })
        return data


class ThesisChunk(db.Model):
    """One piece of a thesis PDF. Files live in the database, not on the server's disk,
    because the host's disk is wiped on every deploy."""
    __tablename__ = "thesis_chunks"
    __table_args__ = (db.UniqueConstraint("thesis_id", "seq", name="uq_thesis_chunk"),)

    id = db.Column(db.Integer, primary_key=True)
    thesis_id = db.Column(db.Integer, db.ForeignKey("theses.id", ondelete="CASCADE"), nullable=False,
                          index=True)
    seq = db.Column(db.Integer, nullable=False)
    data = db.Column(db.LargeBinary().with_variant(MEDIUMBLOB(), "mysql"), nullable=False)
