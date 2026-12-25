import re
from datetime import timedelta

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import create_access_token, current_user

from .. import rules
from ..auth_utils import login_required
from ..extensions import db
from ..models import ScoreEvent, User
from ..services import mailer, tokens
from ..security import limit
from ..utils import ApiError, utcnow

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 8

# Same answer whether or not the email exists, so the form cannot be used to
# find out who has an account.
GENERIC_RESEND = "If an unverified account uses this email, a new verification link is on its way."
GENERIC_FORGOT = "If an account uses this email, a password reset link is on its way."


def _check_password_strength(password):
    if len(password) < MIN_PASSWORD:
        raise ApiError(f"The password must be at least {MIN_PASSWORD} characters long.")
    if password.isdigit() or password.isalpha():
        raise ApiError("Use a mix of letters and numbers in the password.")


def _link(path, token):
    return f"{current_app.config['FRONTEND_URL']}{path}?token={token}"


def _send_verification(user):
    """Send the verification email; return False if the mail server failed."""
    try:
        mailer.send_verification_email(user, _link("/verify-email", tokens.make_verify_token(user)))
        return True
    except Exception:
        current_app.logger.exception("Could not send the verification email")
        return False


def _session(user, remember=False):
    """A sign-in token: 12 hours normally, REMEMBER_ME_DAYS days when "Remember me" is ticked."""
    expires = timedelta(days=rules.REMEMBER_ME_DAYS) if remember else None
    token = create_access_token(identity=str(user.id), expires_delta=expires) if expires \
        else create_access_token(identity=str(user.id))
    return {"token": token, "user": user.to_dict(), "remember": bool(remember)}


@bp.post("/register")
def register():
    """Students no longer create their own accounts (one account per student, so penalties stick)."""
    raise ApiError("Accounts are created by the university. Use the link in your invitation email, "
                   "or ask the library desk.", 403, "registration_closed")


def send_invitation(user):
    """Email a "set your password" link; return False if the mail server failed."""
    try:
        mailer.send_invitation_email(user, _link("/activate", tokens.make_invite_token(user)))
        user.invited_at = utcnow()
        return True
    except Exception:
        current_app.logger.exception("Could not send the invitation email")
        return False


@bp.get("/invite")
def invite_info():
    """Who the invitation is for, so the page can greet the student before they set a password."""
    user = tokens.read_invite_token(request.args.get("token"))
    return jsonify({"full_name": user.full_name, "email": user.email, "reg_number": user.reg_number})


@bp.post("/accept-invite")
def accept_invite():
    limit("login", rules.LOGIN_ATTEMPTS_PER_IP, rules.LOGIN_LOCK_MINUTES * 60)
    data = request.get_json(silent=True) or {}
    user = tokens.read_invite_token(data.get("token"))
    password = data.get("password") or ""
    _check_password_strength(password)
    user.set_password(password)
    now = utcnow()
    user.activated = True
    # The link came to the student's inbox, so it also proves the email address
    user.email_verified = True
    user.email_verified_at = user.email_verified_at or now
    user.failed_logins = 0
    user.locked_until = None
    db.session.commit()
    return jsonify({**_session(user), "message": f"Welcome, {user.full_name}. Your account is ready."})


@bp.post("/verify-email")
def verify_email():
    data = request.get_json(silent=True) or {}
    user = tokens.read_verify_token(data.get("token"))
    if not user.email_verified:
        user.email_verified = True
        user.email_verified_at = utcnow()
        db.session.commit()
    return jsonify({**_session(user), "message": "Your email is confirmed. Welcome!"})


@bp.post("/resend-verification")
def resend_verification():
    limit("email", rules.EMAIL_REQUESTS_PER_IP, 60 * 60)
    email = ((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
    user = User.query.filter_by(email=email).first()
    if user and user.deactivated_at:
        pass  # same answer as for an unknown address; no email
    elif user and not user.activated:
        send_invitation(user)
        db.session.commit()
    elif user and not user.email_verified:
        _send_verification(user)
    return jsonify({"message": GENERIC_RESEND})


@bp.post("/login")
def login():
    limit("login", rules.LOGIN_ATTEMPTS_PER_IP, 15 * 60)
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    user = User.query.filter_by(email=email).first()
    now = utcnow()
    if user is not None and user.locked_until and user.locked_until > now:
        minutes = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
        raise ApiError(f"This account is locked after too many wrong passwords. Try again in "
                       f"{minutes} minute{'s' if minutes != 1 else ''}, or reset your password.",
                       429, "account_locked")
    if user is not None and not user.activated:
        raise ApiError("Your account is not set up yet. Open the invitation email we sent you and "
                       "choose a password, or send the invitation again.", 403, "not_activated")
    if user is None or not user.check_password(data.get("password") or ""):
        if user is not None:
            user.failed_logins = (user.failed_logins or 0) + 1
            if user.failed_logins >= rules.LOGIN_MAX_FAILURES:
                user.locked_until = now + timedelta(minutes=rules.LOGIN_LOCK_MINUTES)
                user.failed_logins = 0
            db.session.commit()
        raise ApiError("Incorrect email or password.", 401)
    if user.deactivated_at:
        raise ApiError("This account has been deactivated. Please contact the library desk.",
                       403, "account_deactivated")
    if user.failed_logins or user.locked_until:
        user.failed_logins = 0
        user.locked_until = None
        db.session.commit()
    if not user.email_verified:
        raise ApiError("Confirm your email address first. Check your inbox for the link.",
                       403, "email_not_verified")
    return jsonify(_session(user, remember=data.get("remember") is True))


@bp.post("/forgot-password")
def forgot_password():
    limit("email", rules.EMAIL_REQUESTS_PER_IP, 60 * 60)
    email = ((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
    user = User.query.filter_by(email=email).first()
    if user and user.deactivated_at:
        user = None  # same answer as for an unknown address; no email
    if user and not user.activated:
        # Not set up yet: a fresh invitation does the same job as a reset link
        send_invitation(user)
        db.session.commit()
    elif user:
        try:
            mailer.send_password_reset_email(
                user, _link("/reset-password", tokens.make_reset_token(user)))
        except Exception:
            current_app.logger.exception("Could not send the password reset email")
            raise ApiError("The reset email could not be sent. Please try again later.", 503)
    return jsonify({"message": GENERIC_FORGOT})


@bp.post("/reset-password")
def reset_password():
    data = request.get_json(silent=True) or {}
    user = tokens.read_reset_token(data.get("token"))
    password = data.get("password") or ""
    _check_password_strength(password)
    user.set_password(password)
    user.failed_logins = 0      # a new password also unlocks the account
    user.locked_until = None
    # Opening a link sent to the inbox also proves the email address.
    if not user.email_verified:
        user.email_verified = True
        user.email_verified_at = utcnow()
    db.session.commit()
    return jsonify({"message": "Your password has been changed. You can now sign in."})


@bp.get("/me")
@login_required
def me():
    return jsonify(current_user.to_dict())


@bp.put("/me")
@login_required
def update_me():
    data = request.get_json(silent=True) or {}
    if "full_name" in data:
        name = (data.get("full_name") or "").strip()
        if not name:
            raise ApiError("Full name is required.")
        current_user.full_name = name[:120]
    if "reg_number" in data:
        new = (data.get("reg_number") or "").strip()[:30] or None
        if new != current_user.reg_number:
            # The registration number identifies the student, so only an administrator changes it.
            raise ApiError("Your registration number can only be changed by an administrator.", 403)
    if "email_reminders" in data:
        current_user.email_reminders = bool(data["email_reminders"])
    db.session.commit()
    return jsonify(current_user.to_dict())


@bp.post("/change-password")
@login_required
def change_password():
    data = request.get_json(silent=True) or {}
    if not current_user.check_password(data.get("current_password") or ""):
        raise ApiError("Your current password is not correct.", 400)
    new = data.get("new_password") or ""
    _check_password_strength(new)
    if current_user.check_password(new):
        raise ApiError("The new password must be different from the current one.")
    current_user.set_password(new)
    db.session.commit()
    return jsonify({"message": "Your password has been changed."})


@bp.get("/me/score-events")
@login_required
def my_score_events():
    events = (ScoreEvent.query.filter_by(user_id=current_user.id)
              .order_by(ScoreEvent.created_at.desc()).limit(50).all())
    return jsonify([e.to_dict() for e in events])
