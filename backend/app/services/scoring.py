"""Reliability score (Chapter 4, section 4.6.4)."""
from datetime import timedelta

from .. import rules
from ..extensions import db
from ..models import ScoreEvent
from ..utils import utcnow
from .notify import notify


def apply_score(user, change, reason, booking=None, now=None):
    """Change a student's score, log why, and suspend them if it drops too low."""
    if user.role != "student" or change == 0:
        return
    now = now or utcnow()
    old = user.reliability_score
    new = max(0, min(rules.MAX_SCORE, old + change))
    if new == old:  # e.g. an on-time bonus when the score is already 100
        return
    user.reliability_score = new
    db.session.add(ScoreEvent(
        user_id=user.id,
        booking_id=booking.id if booking else None,
        change=new - old,
        reason=reason,
        score_after=new,
        created_at=now,
    ))
    if new < old:  # every penalty is announced in the student's notifications
        notify(user.id, f"Penalty: {reason[0].lower() + reason[1:]}. You lost {old - new} points; your "
                        f"reliability score is now {new}.", "penalty")
    if new < rules.SUSPEND_BELOW and not user.is_suspended(now):
        user.suspended_until = now + timedelta(days=rules.SUSPENSION_DAYS)
        notify(
            user.id,
            f"Your reliability score fell to {new}. Booking is suspended for "
            f"{rules.SUSPENSION_DAYS} days.",
            "suspended",
        )


def late_penalty(minutes_late):
    extra_days = minutes_late // (24 * 60)
    return -(rules.LATE_PENALTY + rules.LATE_PENALTY_PER_EXTRA_DAY * extra_days)


def end_suspension_if_expired(user, now=None):
    now = now or utcnow()
    if user.suspended_until is not None and user.suspended_until <= now:
        user.suspended_until = None
        if user.reliability_score < rules.RESTORE_SCORE_AFTER_SUSPENSION:
            old = user.reliability_score
            user.reliability_score = rules.RESTORE_SCORE_AFTER_SUSPENSION
            db.session.add(ScoreEvent(
                user_id=user.id,
                change=user.reliability_score - old,
                reason="Suspension ended: score restored",
                score_after=user.reliability_score,
                created_at=now,
            ))
        notify(user.id, "Your suspension has ended. You can book again.", "info")
        return True
    return False


def lift_suspension(user, now=None):
    """Admin action: end a suspension early."""
    now = now or utcnow()
    if user.suspended_until is None:
        return False
    user.suspended_until = now
    return end_suspension_if_expired(user, now)
