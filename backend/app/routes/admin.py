from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user

from ..auth_utils import admin_required, login_required, staff_required
from ..extensions import db
from ..models import AREAS, ROLES, Notification, ScoreEvent, User
from ..services.checks import run_checks
from ..services.scoring import lift_suspension
from ..utils import ApiError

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
