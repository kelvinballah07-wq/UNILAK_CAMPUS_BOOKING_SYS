import csv
import io
import secrets

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import current_user

from ..auth_utils import admin_required, login_required, staff_required
from ..extensions import db
from ..models import AREAS, ROLES, Notification, ScoreEvent, User
from ..services.checks import run_checks
from ..services.scoring import lift_suspension
from .. import rules
from ..utils import ApiError, utcnow

bp = Blueprint("admin", __name__, url_prefix="/api")


def _user(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        raise ApiError("User not found.", 404)
    return user


@bp.get("/users")
@staff_required
def list_users():
    users = User.query.order_by(User.role, User.full_name).all()
    return jsonify([u.to_dict() for u in users])


@bp.put("/users/<int:user_id>")
@admin_required
def update_user(user_id):
    user = _user(user_id)
    data = request.get_json(silent=True) or {}
    if "role" in data:
        if data["role"] not in ROLES:
            raise ApiError("Role must be student, staff or admin.")
        if user.id == current_user.id and data["role"] != "admin":
            raise ApiError("You cannot remove your own admin role.", 409)
        user.role = data["role"]
        if user.role != "staff":
            user.department = None
    if "department" in data:
        dept = data.get("department") or None
        if dept is not None and dept not in AREAS:
            raise ApiError("Department must be library or laboratory.")
        if dept and user.role != "staff":
            raise ApiError("Only staff accounts have a department.")
        user.department = dept
    if "reg_number" in data:
        reg = (data.get("reg_number") or "").strip()[:30] or None
        if reg and User.query.filter(User.reg_number == reg, User.id != user.id).first():
            raise ApiError("Another account already uses this registration number.", 409)
        user.reg_number = reg
    db.session.commit()
    return jsonify(user.to_dict())


@bp.post("/users/<int:user_id>/lift-suspension")
@admin_required
def lift(user_id):
    user = _user(user_id)
    if not lift_suspension(user):
        raise ApiError("This user is not suspended.", 409)
    db.session.commit()
    return jsonify(user.to_dict())


@bp.get("/users/<int:user_id>/score-events")
@staff_required
def score_events(user_id):
    events = (ScoreEvent.query.filter_by(user_id=_user(user_id).id)
              .order_by(ScoreEvent.created_at.desc()).limit(100).all())
    return jsonify([e.to_dict() for e in events])


@bp.post("/admin/run-checks")
@staff_required
def run_checks_now():
    return jsonify(run_checks())


@bp.get("/notifications")
@login_required
def notifications():
    items = (Notification.query.filter_by(user_id=current_user.id)
             .order_by(Notification.created_at.desc()).limit(50).all())
    unread = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
    return jsonify({"unread": unread, "items": [n.to_dict() for n in items]})


@bp.post("/notifications/read-all")
@login_required
def read_all():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return jsonify({"ok": True})


# ---------- Student accounts: created by an administrator, never by the student ----------

def _norm_reg(value):
    return " ".join(str(value or "").split()).upper()[:30]


def _check_new_student(full_name, reg_number, email, seen_regs=None, seen_emails=None):
    """Return an error message, or None if the student can be added."""
    from .auth import EMAIL_RE
    if not full_name:
        return "The full name is missing."
    if not reg_number:
        return "The registration number is missing."
    if not EMAIL_RE.match(email or ""):
        return "The email address is not valid."
    if seen_regs is not None and reg_number in seen_regs:
        return f"Registration number {reg_number} appears twice in the file."
    if seen_emails is not None and email in seen_emails:
        return f"{email} appears twice in the file."
    if User.query.filter(db.func.upper(User.reg_number) == reg_number).first():
        return f"A student with registration number {reg_number} already exists."
    if User.query.filter(db.func.lower(User.email) == email).first():
        return f"An account with {email} already exists."
    return None


def _new_student(full_name, reg_number, email):
    user = User(full_name=full_name[:120], reg_number=reg_number, email=email, role="student",
                activated=False, email_verified=False)
    # A long random password nobody knows: the account cannot be used until the student
    # sets their own from the invitation email.
    user.set_password(secrets.token_urlsafe(32))
    db.session.add(user)
    return user


def _invite_in_background(user_ids):
    """Email invitations after the response, so a large class list does not keep the admin waiting."""
    import threading
    from .auth import send_invitation
    app = current_app._get_current_object()

    def run():
        with app.app_context():
            for user_id in user_ids:
                user = db.session.get(User, user_id)
                if user is not None and not user.activated:
                    send_invitation(user)
                    db.session.commit()

    if app.config.get("TESTING"):
        run()
    else:
        threading.Thread(target=run, daemon=True).start()


@bp.post("/admin/students")
@admin_required
def add_student():
    data = request.get_json(silent=True) or {}
    full_name = " ".join((data.get("full_name") or "").split())
    reg_number = _norm_reg(data.get("reg_number"))
    email = (data.get("email") or "").strip().lower()
    problem = _check_new_student(full_name, reg_number, email)
    if problem:
        raise ApiError(problem, 409 if "already exists" in problem else 400)
    user = _new_student(full_name, reg_number, email)
    db.session.commit()
    sent = False
    if data.get("send_invite", True):
        from .auth import send_invitation
        sent = send_invitation(user)
        db.session.commit()
    return jsonify({"user": user.to_dict(), "invite_sent": sent}), 201


COLUMN_NAMES = {
    "full_name": ("full_name", "full name", "name", "student name", "names"),
    "reg_number": ("reg_number", "reg number", "registration number", "reg no", "reg. no", "regno",
                   "student id", "id"),
    "email": ("email", "email address", "e-mail", "university email"),
}


@bp.post("/admin/students/import")
@admin_required
def import_students():
    """Add students from a class list (CSV with columns: full name, registration number, email)."""
    upload = request.files.get("file")
    if upload is not None:
        raw = upload.read()
    else:
        raw = ((request.get_json(silent=True) or {}).get("csv") or "").encode()
    if not raw.strip():
        raise ApiError("Choose a CSV file with the class list.")
    if len(raw) > 2 * 1024 * 1024:
        raise ApiError("The file is too large. Split the class list into smaller files.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    sample = text[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    rows = [r for r in reader if any(cell.strip() for cell in r)]
    if not rows:
        raise ApiError("The file is empty.")

    header = [h.strip().lower() for h in rows[0]]
    index = {}
    for key, names in COLUMN_NAMES.items():
        for i, h in enumerate(header):
            if h in names:
                index[key] = i
                break
    if len(index) < 3:
        missing = [k.replace("_", " ") for k in COLUMN_NAMES if k not in index]
        raise ApiError("The first row must name the columns: full name, registration number and "
                       f"email. Missing: {', '.join(missing)}.")
    body = rows[1:]
    if len(body) > rules.IMPORT_MAX_ROWS:
        raise ApiError(f"A file can hold at most {rules.IMPORT_MAX_ROWS} students.")

    created, skipped = [], []
    seen_regs, seen_emails = set(), set()
    for line, row in enumerate(body, start=2):
        cell = lambda key: row[index[key]].strip() if index[key] < len(row) else ""  # noqa: E731
        full_name = " ".join(cell("full_name").split())
        reg_number = _norm_reg(cell("reg_number"))
        email = cell("email").lower()
        problem = _check_new_student(full_name, reg_number, email, seen_regs, seen_emails)
        if problem:
            skipped.append({"line": line, "reason": problem})
            continue
        seen_regs.add(reg_number)
        seen_emails.add(email)
        created.append(_new_student(full_name, reg_number, email))
    db.session.commit()

    send = request.form.get("send_invites", "1") if upload is not None else \
        str((request.get_json(silent=True) or {}).get("send_invites", "1"))
    if created and send not in ("0", "false", "False"):
        _invite_in_background([u.id for u in created])
    return jsonify({"created": len(created), "skipped": skipped,
                    "invites": bool(created) and send not in ("0", "false", "False")}), 201


@bp.post("/admin/users/<int:user_id>/invite")
@admin_required
def resend_invite(user_id):
    user = _user(user_id)
    if user.activated:
        raise ApiError("This account is already set up.", 409)
    from .auth import send_invitation
    if not send_invitation(user):
        raise ApiError("The invitation email could not be sent. Try again later.", 503)
    db.session.commit()
    return jsonify({"message": f"Invitation sent to {user.email}.", "user": user.to_dict()})
