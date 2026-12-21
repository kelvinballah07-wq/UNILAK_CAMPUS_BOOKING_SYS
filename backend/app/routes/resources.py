from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user

from .. import rules
from ..auth_utils import login_required, staff_required
from ..extensions import db
from ..models import AREAS, RESOURCE_TYPES, Booking, MaintenanceRecord, Resource
from ..services import maintenance
from ..services.booking import check_area
from ..utils import ApiError, parse_dt

bp = Blueprint("resources", __name__, url_prefix="/api/resources")


def _get(resource_id):
    resource = db.session.get(Resource, resource_id)
    if resource is None:
        raise ApiError("Resource not found.", 404)
    return resource


def _int(value, field, minimum=1):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ApiError(f"{field} must be a whole number.")
    if number < minimum:
        raise ApiError(f"{field} must be at least {minimum}.")
    return number


def _apply_fields(resource, data, creating=False):
    if creating or "name" in data:
        name = (data.get("name") or "").strip()
        if not name:
            raise ApiError("Name is required.")
        resource.name = name[:120]
    if creating or "area" in data:
        if data.get("area") not in AREAS:
            raise ApiError("Area must be library or laboratory.")
        resource.area = data["area"]
    if creating or "resource_type" in data:
        if data.get("resource_type") not in RESOURCE_TYPES:
            raise ApiError("Type must be room, computer, equipment or book.")
        resource.resource_type = data["resource_type"]
    for field in ("location", "description"):
        if field in data:
            setattr(resource, field, (data.get(field) or "").strip() or None)
    for field in ("is_equipment", "requires_approval"):
        if field in data:
            setattr(resource, field, bool(data[field]))
    if "max_hours" in data:
        resource.max_hours = _int(data["max_hours"], "Longest booking")
    if "max_uses_before_service" in data:
        resource.max_uses_before_service = _int(data["max_uses_before_service"], "Uses before service")
    if "service_interval_days" in data:
        resource.service_interval_days = _int(data["service_interval_days"], "Service interval")
    # Equipment can be lent for days; rooms and computers are booked by the hour.
    longest = rules.MAX_LOAN_DAYS * 24 if resource.is_equipment else rules.MAX_ROOM_HOURS
    if (resource.max_hours or 0) > longest:
        raise ApiError(f"Equipment can be lent for at most {rules.MAX_LOAN_DAYS} days."
                       if resource.is_equipment else
                       f"Rooms and computers can be booked for at most {rules.MAX_ROOM_HOURS} hours. "
                       "Only equipment can be lent for days.")
    if "status" in data and not creating:
        if data["status"] not in ("available", "retired"):
            raise ApiError("Use the maintenance actions to flag or clear an item.")
        if resource.status == "flagged":
            raise ApiError("Clear the maintenance flag before changing the status.", 409)
        resource.status = data["status"]


@bp.get("")
@login_required
def list_resources():
    query = Resource.query
    if request.args.get("area") in AREAS:
        query = query.filter_by(area=request.args["area"])
    if request.args.get("type") in RESOURCE_TYPES:
        query = query.filter_by(resource_type=request.args["type"])
    if not (current_user.is_staff and request.args.get("all") == "1"):
        query = query.filter(Resource.status != "retired")
    search = (request.args.get("q") or "").strip()
    if search:
        query = query.filter(Resource.name.ilike(f"%{search}%") | Resource.description.ilike(f"%{search}%"))
    resources = query.order_by(Resource.area, Resource.name).all()
    return jsonify([r.to_dict(staff_view=current_user.is_staff) for r in resources])


@bp.get("/<int:resource_id>")
@login_required
def get_resource(resource_id):
    return jsonify(_get(resource_id).to_dict(staff_view=current_user.is_staff))


@bp.post("")
@staff_required
def create_resource():
    data = request.get_json(silent=True) or {}
    resource = Resource(max_hours=rules.DEFAULT_MAX_HOURS)
    _apply_fields(resource, data, creating=True)
    check_area(current_user, resource)
    db.session.add(resource)
    db.session.commit()
    return jsonify(resource.to_dict(staff_view=True)), 201


@bp.put("/<int:resource_id>")
@staff_required
def update_resource(resource_id):
    resource = _get(resource_id)
    check_area(current_user, resource)
    _apply_fields(resource, request.get_json(silent=True) or {})
    check_area(current_user, resource)  # also blocks moving it to the other area
    db.session.commit()
    return jsonify(resource.to_dict(staff_view=True))


@bp.get("/<int:resource_id>/bookings")
@login_required
def resource_bookings(resource_id):
    """Bookings shown on the calendar. Students see other people's slots as just 'Booked'."""
    resource = _get(resource_id)
    query = Booking.query.filter(
        Booking.resource_id == resource.id,
        Booking.status.in_(("pending", "approved", "checked_out", "completed")),
    )
    if request.args.get("start"):
        query = query.filter(Booking.end_time > parse_dt(request.args["start"], "start"))
    if request.args.get("end"):
        query = query.filter(Booking.start_time < parse_dt(request.args["end"], "end"))
    events = []
    for booking in query.order_by(Booking.start_time).all():
        mine = booking.user_id == current_user.id
        if current_user.is_staff or mine:
            events.append({**booking.to_dict(), "mine": mine})
        else:
            events.append({
                "id": booking.id,
                "start_time": booking.to_dict(include_user=False)["start_time"],
                "end_time": booking.to_dict(include_user=False)["end_time"],
                # "done": returned early, so the rest of the slot no longer blocks anyone
                "status": {"pending": "pending", "completed": "done"}.get(booking.status, "booked"),
                "mine": False,
            })
    return jsonify(events)


@bp.post("/<int:resource_id>/flag")
@staff_required
def flag(resource_id):
    resource = _get(resource_id)
    check_area(current_user, resource)
    notes = (request.get_json(silent=True) or {}).get("notes")
    record = maintenance.flag_resource(resource, "manual", notes=notes)
    db.session.commit()
    return jsonify(record.to_dict())


@bp.post("/<int:resource_id>/clear-flag")
@staff_required
def clear(resource_id):
    resource = _get(resource_id)
    check_area(current_user, resource)
    notes = (request.get_json(silent=True) or {}).get("notes")
    record = maintenance.clear_flag(resource, current_user, notes=notes)
    db.session.commit()
    return jsonify({"resource": resource.to_dict(staff_view=True),
                    "record": record.to_dict() if record else None})


@bp.get("/maintenance")
@staff_required
def maintenance_records():
    query = MaintenanceRecord.query
    if current_user.area_scope:
        query = query.join(Resource, MaintenanceRecord.resource_id == Resource.id).filter(
            Resource.area == current_user.area_scope)
    records = query.order_by(MaintenanceRecord.flagged_at.desc()).limit(200).all()
    return jsonify([r.to_dict() for r in records])
