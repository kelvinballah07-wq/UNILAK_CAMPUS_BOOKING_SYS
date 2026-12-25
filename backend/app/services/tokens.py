"""Signed, time-limited tokens for email links.

The tokens are signed with SECRET_KEY, so they cannot be forged or edited, and
nothing has to be stored in the database. A password reset token also carries
a fingerprint of the current password hash: once the password changes, every
older reset link stops working, so each link can be used only once.
"""
import hashlib

from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from ..extensions import db
from ..models import User
from ..utils import ApiError

VERIFY_SALT = "email-verify"
RESET_SALT = "password-reset"
INVITE_SALT = "account-invite"


def _serializer(salt):
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=salt)


def _password_fingerprint(user):
    return hashlib.sha256(user.password_hash.encode()).hexdigest()[:16]


def make_verify_token(user):
    return _serializer(VERIFY_SALT).dumps({"uid": user.id, "email": user.email})


def make_reset_token(user):
    return _serializer(RESET_SALT).dumps({"uid": user.id, "pw": _password_fingerprint(user)})


def read_verify_token(token):
    max_age = current_app.config["VERIFY_TOKEN_HOURS"] * 3600
    try:
        data = _serializer(VERIFY_SALT).loads(token or "", max_age=max_age)
    except SignatureExpired:
        raise ApiError("This verification link has expired. Ask for a new one.", 400, "expired")
    except BadSignature:
        raise ApiError("This verification link is not valid.", 400, "invalid")
    user = db.session.get(User, data.get("uid"))
    if user is None or user.email != data.get("email"):
        raise ApiError("This verification link is not valid.", 400, "invalid")
    return user


def read_reset_token(token):
    max_age = current_app.config["RESET_TOKEN_MINUTES"] * 60
    try:
        data = _serializer(RESET_SALT).loads(token or "", max_age=max_age)
    except SignatureExpired:
        raise ApiError("This reset link has expired. Ask for a new one.", 400, "expired")
    except BadSignature:
        raise ApiError("This reset link is not valid.", 400, "invalid")
    user = db.session.get(User, data.get("uid"))
    if user is None or data.get("pw") != _password_fingerprint(user):
        raise ApiError("This reset link has already been used or is no longer valid.", 400, "used")
    return user


def make_invite_token(user):
    """An invitation link: works until the student sets a password (then the fingerprint changes)."""
    return _serializer(INVITE_SALT).dumps({"uid": user.id, "pw": _password_fingerprint(user)})


def read_invite_token(token):
    from .. import rules
    try:
        data = _serializer(INVITE_SALT).loads(token or "", max_age=rules.INVITE_LINK_HOURS * 3600)
    except SignatureExpired:
        raise ApiError("This invitation link has expired. Ask for a new one on the sign-in page.",
                       400, "expired")
    except BadSignature:
        raise ApiError("This invitation link is not valid.", 400, "invalid")
    user = db.session.get(User, data.get("uid"))
    if user is None:
        raise ApiError("This invitation link is not valid.", 400, "invalid")
    if user.activated or data.get("pw") != _password_fingerprint(user):
        raise ApiError("This account is already set up. Sign in with your email and password.",
                       400, "used")
    return user
