"""Opening hours, closed days and the waiting list (Chapter 4, FR on opening hours and waiting list)."""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user

from ..auth_utils import login_required, staff_required
from ..extensions import db
from ..models import AREAS, Booking, Closure, OpeningHours, Resource, WaitlistEntry
from ..services import waitlist
from ..services.hours import all_schedules, parse_date, parse_hhmm, schedule, to_local
from ..services.notify import notify
from ..utils import ApiError, parse_dt

bp = Blueprint("schedule", __name__, url_prefix="/api")


def _check_area_rights(area):
    if area not in AREAS:
        raise ApiError("Area must be library or laboratory.", 404)
    if current_user.area_scope and current_user.area_scope != area:
        raise ApiError(f"Only {area} staff can change the {area}'s opening hours.", 403)


@bp.get("/hours")
@login_required
def get_hours():
    return jsonify(all_schedules())


@bp.put("/hours/<area>")
@staff_required
def set_hours(area):
    """Body: {"weekly": [{"weekday": 0, "closed": false, "opens": "08:00", "closes": "18:00"}, ...]}"""
    _check_area_rights(area)
    days = (request.get_json(silent=True) or {}).get("weekly")
    if not isinstance(days, list) or len(days) != 7:
        raise ApiError("Send the hours for all seven days of the week.")
    rows = {r.weekday: r for r in OpeningHours.query.filter_by(area=area).all()}
    for day in days:
        weekday = int(day.get("weekday", -1))
        if weekday not in range(7):
            raise ApiError("weekday must be 0 (Monday) to 6 (Sunday).")
        row = rows.get(weekday) or OpeningHours(area=area, weekday=weekday)
        if day.get("closed"):
            row.opens = row.closes = None
        else:
            row.opens = parse_hhmm(day.get("opens"), "Opening time")
            row.closes = parse_hhmm(day.get("closes"), "Closing time")
            if row.closes <= row.opens:
                raise ApiError("The closing time must be after the opening time.")
        db.session.add(row)
    db.session.commit()
    return jsonify(schedule(area))


@bp.post("/closures")
@staff_required
def add_closure():
    """Close a desk for some days. Active bookings that start or end then are cancelled."""
    data = request.get_json(silent=True) or {}
    area = data.get("area") or current_user.area_scope  # staff close their own desk
    if area is None and current_user.area_scope:
        raise ApiError("Choose the area.")
    if area is not None:
        _check_area_rights(area)
    start = parse_date(data.get("start_date"), "First day")
    end = parse_date(data.get("end_date") or data.get("start_date"), "Last day")
    if end < start:
        raise ApiError("The last day must be on or after the first day.")
    reason = (data.get("reason") or "").strip()[:120]
    if not reason:
        raise ApiError("Give a reason, for example 'Public holiday'.")
    closure = Closure(area=area, start_date=start, end_date=end, reason=reason,
                      created_by=current_user.id)
    db.session.add(closure)
    db.session.flush()

    # Cancel active bookings that would start or end while the desk is closed
    cancelled = 0
    query = Booking.query.join(Resource).filter(Booking.status.in_(("pending", "approved")))
    if area:
        query = query.filter(Resource.area == area)
    for booking in query.all():
        days = {to_local(booking.start_time).date(), to_local(booking.end_time).date()}
        if any(start <= d <= end for d in days):
            booking.status = "cancelled"
            booking.decision_note = f"Cancelled: closed ({reason})"
            notify(booking.user_id, f"Your booking of {booking.resource.name} was cancelled because "
                                    f"the {booking.resource.area} is closed then ({reason}). "
                                    f"Please book another day.", "cancelled", link="/my-bookings")
            cancelled += 1
    db.session.commit()
    return jsonify({"closure": closure.to_dict(), "bookings_cancelled": cancelled}), 201


@bp.delete("/closures/<int:closure_id>")
@staff_required
def delete_closure(closure_id):
    closure = db.session.get(Closure, closure_id)
    if closure is None:
        raise ApiError("Closed day not found.", 404)
    if closure.area is None and current_user.area_scope:
        raise ApiError("Only an administrator can remove a closure for both areas.", 403)
    if closure.area:
        _check_area_rights(closure.area)
    db.session.delete(closure)
    db.session.commit()
    return jsonify({"ok": True})


@bp.post("/waitlist")
@login_required
def join_waitlist():
    data = request.get_json(silent=True) or {}
    resource = db.session.get(Resource, int(data.get("resource_id") or 0))
    if resource is None:
        raise ApiError("Resource not found.", 404)
    start = parse_dt(data.get("start_time"), "start_time")
    end = parse_dt(data.get("end_time"), "end_time")
    entry = waitlist.join(current_user, resource, start, end)
    return jsonify(entry.to_dict()), 201


@bp.get("/waitlist/mine")
@login_required
def my_waitlist():
    entries = (WaitlistEntry.query.filter_by(user_id=current_user.id)
               .order_by(WaitlistEntry.start_time.desc()).limit(50).all())
    return jsonify([e.to_dict() for e in entries])


@bp.delete("/waitlist/<int:entry_id>")
@login_required
def leave_waitlist(entry_id):
    entry = db.session.get(WaitlistEntry, entry_id)
    if entry is None or entry.user_id != current_user.id:
        raise ApiError("Waiting-list entry not found.", 404)
    if entry.status in waitlist.ACTIVE:
        entry.status = "cancelled"
        db.session.commit()
    return jsonify(entry.to_dict())
