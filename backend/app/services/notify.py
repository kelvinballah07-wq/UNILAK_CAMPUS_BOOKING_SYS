from ..extensions import db
from ..models import Notification, User


def notify(user_id, message, kind="info", feedback=None, sender=None, link=None):
    """Add a notification. `feedback` is an optional personal message from `sender` (a staff user);
    `link` is a page in the app it points to, e.g. "/my-bookings"."""
    db.session.add(Notification(user_id=user_id, message=message[:255], kind=kind,
                                feedback=feedback or None, link=link,
                                sender_id=sender.id if sender is not None else None))


def notify_staff(message, kind="info", area=None, include_admins=True):
    """Notify the staff who handle `area` (library or laboratory).

    Staff of the other area are left out. Staff with no department, and admins when
    include_admins is True, receive notices for both areas.
    """
    roles = ("staff", "admin") if include_admins else ("staff",)
    for user in User.query.filter(User.role.in_(roles), User.deactivated_at.is_(None)).all():
        if area is None or user.role == "admin" or user.area_scope in (None, area):
            notify(user.id, message, kind)
