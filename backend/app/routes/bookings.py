from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user

from ..auth_utils import login_required, roles_required, staff_required
from ..extensions import db
from ..models import BOOKING_STATUSES, Booking, Resource
from ..services import booking as booking_service
from ..services.scan import find_scan_target, scan
from ..utils import ApiError, parse_dt, utcnow

bp = Blueprint("bookings", __name__, url_prefix="/api")


def _in_my_area(query):
    """Limit a booking query to the area (library or laboratory) the staff member handles."""
    area = current_user.area_scope
    query = query.join(Resource, Booking.resource_id == Resource.id)
    return query.filter(Resource.area == area) if area else query


def _get(booking_id):
    booking = db.session.get(Booking, booking_id)
    if booking is None:
        raise ApiError("Booking not found.", 404)
    return booking


@bp.post("/bookings")
@login_required
def create():
    if current_user.role != "student":
        raise ApiError("Only students make bookings. Staff manage bookings from the "
                       "Approvals and Service desk pages.", 403)
    data = request.get_json(silent=True) or {}
    try:
        resource_id = int(data.get("resource_id"))
    except (TypeError, ValueError):
        raise ApiError("resource_id is required.")
    booking = booking_service.create_booking(
        current_user,
        resource_id,
        parse_dt(data.get("start_time"), "Start time"),
        parse_dt(data.get("end_time"), "End time"),
        data.get("purpose"),
    )
    return jsonify(booking.to_dict()), 201


@bp.get("/bookings/mine")
@roles_required("student")
def mine():
    bookings = (Booking.query.filter_by(user_id=current_user.id)
                .order_by(Booking.start_time.desc()).limit(200).all())
    return jsonify([b.to_dict() for b in bookings])


@bp.put("/bookings/<int:booking_id>")
@login_required
def reschedule(booking_id):
    data = request.get_json(silent=True) or {}
    booking = booking_service.reschedule_booking(
        current_user,
        _get(booking_id),
        parse_dt(data.get("start_time"), "Start time"),
        parse_dt(data.get("end_time"), "End time"),
    )
    return jsonify(booking.to_dict())


@bp.post("/bookings/<int:booking_id>/cancel")
@login_required
def cancel(booking_id):
    return jsonify(booking_service.cancel_booking(current_user, _get(booking_id)).to_dict())


@bp.get("/bookings/pending")
@staff_required
def pending():
    bookings = (_in_my_area(Booking.query.filter(Booking.status == "pending"))
                .order_by(Booking.start_time).all())
    return jsonify([b.to_dict() for b in bookings])


@bp.post("/bookings/<int:booking_id>/decide")
@staff_required
def decide(booking_id):
    data = request.get_json(silent=True) or {}
    if "approve" not in data:
        raise ApiError("approve must be true or false.")
    booking = booking_service.decide_booking(current_user, _get(booking_id),
                                             bool(data["approve"]), data.get("note"))
    return jsonify(booking.to_dict())


@bp.get("/bookings/out")
@staff_required
def items_out():
    """Equipment currently checked out, overdue first, plus today's collections."""
    now = utcnow()
    out = _in_my_area(Booking.query.filter(Booking.status == "checked_out")).order_by(Booking.end_time).all()
    upcoming = (_in_my_area(Booking.query).filter(Booking.status == "approved",
                                     Booking.start_time >= now.replace(hour=0, minute=0, second=0),
                                     Booking.start_time <= now.replace(hour=23, minute=59))
                .order_by(Booking.start_time).all())
    upcoming = [b for b in upcoming if b.resource.is_equipment]
    return jsonify({"out": [b.to_dict() for b in out],
                    "to_collect": [b.to_dict() for b in upcoming]})


@bp.get("/bookings")
@staff_required
def all_bookings():
    query = _in_my_area(Booking.query)
    if request.args.get("status") in BOOKING_STATUSES:
        query = query.filter_by(status=request.args["status"])
    bookings = query.order_by(Booking.start_time.desc()).limit(300).all()
    return jsonify([b.to_dict() for b in bookings])


@bp.post("/scan")
@staff_required
def scan_code():
    """Check an item out, or back in with its condition: {"code", "condition", "note"}."""
    data = request.get_json(silent=True) or {}
    return jsonify(scan(current_user, data.get("code"), condition=data.get("condition"),
                        note=data.get("note")))


@bp.get("/scan/lookup")
@staff_required
def scan_lookup():
    """What a scan of this code would do, so the desk can ask for the condition on returns."""
    action, booking = find_scan_target(current_user, request.args.get("code"))
    return jsonify({"action": action, "booking": booking.to_dict()})
