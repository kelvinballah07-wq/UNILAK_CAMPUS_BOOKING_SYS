"""Usage analytics for staff (FR13)."""
from collections import Counter
from datetime import timedelta

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user
from sqlalchemy import true

from .. import rules
from ..auth_utils import staff_required
from ..models import Booking, MaintenanceRecord, Resource, UsageLog, User, WaitlistEntry
from ..services.hours import open_hours_between
from ..utils import ApiError, utcnow

bp = Blueprint("analytics", __name__, url_prefix="/api/analytics")

USED_STATUSES = ("approved", "checked_out", "completed")
HOUR_STATUSES = USED_STATUSES + ("no_show",)  # what the "bookings by hour" chart counts
UPCOMING_STATUSES = ("pending", "approved")  # future bookings that are still going ahead
UPCOMING_DAYS = 7


def _upcoming_query(now, area):
    """Bookings starting in the next UPCOMING_DAYS days that are approved or waiting for approval."""
    query = (Booking.query.join(Resource, Booking.resource_id == Resource.id)
             .filter(Booking.start_time >= now,
                     Booking.start_time < now + timedelta(days=UPCOMING_DAYS),
                     Booking.status.in_(UPCOMING_STATUSES)))
    return query.filter(Resource.area == area) if area else query


def _period():
    """Days covered and the browser's time-zone offset, from the query string."""
    try:
        days = max(1, min(365, int(request.args.get("days", 30))))
        # Browser's getTimezoneOffset(): minutes to ADD to local time to get UTC (Kigali: -120)
        tz_offset = int(request.args.get("tz_offset", 0))
    except ValueError:
        days, tz_offset = 30, 0
    return days, tz_offset


def _area():
    """Library staff see library figures, laboratory staff laboratory figures, admins both."""
    return current_user.area_scope


def _hours(start, end):
    return max(0.0, (end - start).total_seconds() / 3600)


@bp.get("/summary")
@staff_required
def summary():
    return jsonify(summary_data())


def summary_data():
    now = utcnow()
    days, tz_offset = _period()
    since = now - timedelta(days=days)
    area = _area()

    # Inner join: skip bookings whose resource row no longer exists (e.g. deleted by hand).
    query = (Booking.query.join(Resource, Booking.resource_id == Resource.id)
             .filter(Booking.start_time >= since, Booking.start_time < now))
    if area:
        query = query.filter(Resource.area == area)
    bookings = query.all()
    by_status = Counter(b.status for b in bookings)

    by_hour = [0] * 24
    for b in bookings:
        if b.status in HOUR_STATUSES:
            local = b.start_time - timedelta(minutes=tz_offset)
            by_hour[local.hour] += 1

    by_area = Counter(b.resource.area for b in bookings)

    # Utilization: booked hours inside the period / the desk's real opening hours in the period
    capacity_by_area = {a: open_hours_between(a, since, now) for a in ("library", "laboratory")}
    booked = Counter()
    used = Counter()
    for b in Booking.query.filter(Booking.status.in_(USED_STATUSES),
                                  Booking.end_time > since, Booking.start_time < now).all():
        booked[b.resource_id] += _hours(max(b.start_time, since), min(b.end_time, now))
    logs = UsageLog.query.filter(UsageLog.checked_out_at < now).all()
    logs = [log for log in logs if log.booking is not None and log.booking.resource is not None
            and (area is None or log.booking.resource.area == area)]
    for log in logs:
        end = log.returned_at or now
        if end > since:
            used[log.booking.resource_id] += _hours(max(log.checked_out_at, since), min(end, now))

    # Per-resource counts for the table and the report
    no_shows = Counter(b.resource_id for b in bookings if b.status == "no_show")
    waits = Counter(w.resource_id for w in WaitlistEntry.query.filter(WaitlistEntry.created_at >= since))
    late_by = Counter()
    damaged_by = Counter()
    for log in logs:
        if log.returned_at and log.returned_at >= since:
            if log.minutes_late > 0:
                late_by[log.booking.resource_id] += 1
            if log.return_condition in ("damaged", "missing_parts"):
                damaged_by[log.booking.resource_id] += 1
    count_by = Counter(b.resource_id for b in bookings)

    utilization = []
    resources = Resource.query.filter(Resource.status != "retired")
    if area:
        resources = resources.filter(Resource.area == area)
    for r in resources.all():
        utilization.append({
            "resource_id": r.id,
            "name": r.name,
            "area": r.area,
            "booked_hours": round(booked[r.id], 1),
            "used_hours": round(used[r.id], 1) if r.is_equipment else None,
            # Multi-day equipment loans run outside opening hours, so cap at 100 %.
            "utilization_pct": (min(100.0, round(100 * booked[r.id] / capacity_by_area[r.area], 1))
                                if capacity_by_area[r.area] else 0),
            "status": r.status,
            "type": r.resource_type,
            "bookings": count_by[r.id],
            "no_shows": no_shows[r.id],
            "late_returns": late_by[r.id],
            "damaged_returns": damaged_by[r.id],
            "waitlist_requests": waits[r.id],
        })
    utilization.sort(key=lambda row: row["utilization_pct"], reverse=True)

    returns = [log for log in logs if log.returned_at and log.returned_at >= since]
    late = [log for log in returns if log.minutes_late > 0]

    records = MaintenanceRecord.query.filter(
        (MaintenanceRecord.cleared_at.is_(None)) | (MaintenanceRecord.cleared_at >= since)
    ).all()
    if area:
        records = [rec for rec in records if rec.resource is not None and rec.resource.area == area]
    downtime = 0
    for rec in records:
        start = max(rec.flagged_at, since)
        end = rec.cleared_at or now
        downtime += max(0, int((end - start).total_seconds() // 60))

    students = User.query.filter_by(role="student").all()

    upcoming = _upcoming_query(now, area).with_entities(Booking.status).all()
    upcoming_total = len(upcoming)
    upcoming_pending = sum(1 for (status,) in upcoming if status == "pending")

    return {
        "period_days": days,
        "area": area,
        "totals": {
            "bookings": len(bookings),
            "no_shows": by_status.get("no_show", 0),
            "returns": len(returns),
            "late_returns": len(late),
            "on_time_rate_pct": round(100 * (len(returns) - len(late)) / len(returns), 1)
            if returns else None,
            "avg_minutes_late": round(sum(l.minutes_late for l in late) / len(late)) if late else 0,
            "items_out_now": sum(1 for b in Booking.query.filter_by(status="checked_out")
                                 if b.resource and (area is None or b.resource.area == area)),
            "flagged_now": Resource.query.filter_by(status="flagged").filter(
                Resource.area == area if area else true()).count(),
            "downtime_hours": round(downtime / 60, 1),
            "suspended_students": sum(1 for s in students if s.is_suspended(now)),
            "low_score_students": sum(1 for s in students if s.reliability_score < 70),
            "damaged_returns": sum(1 for log in returns if log.return_condition in ("damaged", "missing_parts")),
            "waitlist_requests": sum(row["waitlist_requests"] for row in utilization),
            "upcoming": upcoming_total,
            "upcoming_pending": upcoming_pending,
            "upcoming_days": UPCOMING_DAYS,
        },
        "by_status": dict(by_status),
        "by_hour": [{"hour": h, "bookings": c} for h, c in enumerate(by_hour)],
        "by_area": dict(by_area),
        "utilization": utilization,
        "open_hours_per_day": rules.OPEN_HOURS_PER_DAY,
        "open_hours_in_period": {a: round(h, 1) for a, h in capacity_by_area.items()},
    }


@bp.get("/bookings")
@staff_required
def bookings_for_chart():
    """The bookings behind one bar of a chart, e.g. ?hour=6 for those that started 06:00-06:59.

    Uses exactly the same rules as /summary, so the list matches the height of the bar.
    """
    now = utcnow()
    days, tz_offset = _period()
    since = now - timedelta(days=days)
    area = _area()
    if request.args.get("upcoming"):
        rows = [b.to_dict() for b in _upcoming_query(now, area).order_by(Booking.start_time).all()]
        return jsonify({"count": len(rows), "items": rows[:500]})
    query = (Booking.query.join(Resource, Booking.resource_id == Resource.id)
             .filter(Booking.start_time >= since, Booking.start_time < now))
    if area:
        query = query.filter(Resource.area == area)

    hour = request.args.get("hour")
    if hour is not None:
        try:
            hour = int(hour)
        except ValueError:
            raise ApiError("hour must be a number from 0 to 23.")
        if not 0 <= hour <= 23:
            raise ApiError("hour must be a number from 0 to 23.")
        query = query.filter(Booking.status.in_(HOUR_STATUSES))
    if request.args.get("status"):
        query = query.filter(Booking.status == request.args["status"])
    if request.args.get("resource_id"):
        query = query.filter(Booking.resource_id == request.args.get("resource_id", type=int))

    rows = []
    for b in query.order_by(Booking.start_time.desc()).all():
        if hour is not None and (b.start_time - timedelta(minutes=tz_offset)).hour != hour:
            continue
        rows.append(b.to_dict())
    return jsonify({"count": len(rows), "items": rows[:500]})


def _csv_response(header, rows, filename):
    """A CSV download that opens correctly in Excel (UTF-8 with BOM)."""
    import csv
    import io
    from flask import Response
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows(rows)
    response = Response("\ufeff" + out.getvalue(), mimetype="text/csv; charset=utf-8")
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@bp.get("/report.csv")
@staff_required
def report_csv():
    """Download a report: ?kind=bookings (one row per booking) or ?kind=resources (summary)."""
    now = utcnow()
    days, tz_offset = _period()
    since = now - timedelta(days=days)
    area = _area()
    kind = request.args.get("kind", "bookings")
    stamp = (now - timedelta(minutes=tz_offset)).strftime("%Y-%m-%d")
    scope = area or "all"

    def local(dt):
        return (dt - timedelta(minutes=tz_offset)).strftime("%Y-%m-%d %H:%M") if dt else ""

    if kind == "resources":
        data = summary_data()
        header = ["Resource", "Area", "Type", "Status", "Bookings", "Booked hours",
                  "Actually used hours", "Utilization %", "No-shows", "Late returns",
                  "Damaged returns", "Waiting-list requests"]
        rows = [[u["name"], u["area"], u["type"], u["status"], u["bookings"], u["booked_hours"],
                 u["used_hours"] if u["used_hours"] is not None else "", u["utilization_pct"],
                 u["no_shows"], u["late_returns"], u["damaged_returns"], u["waitlist_requests"]]
                for u in data["utilization"]]
        return _csv_response(header, rows, f"resource-summary-{scope}-{days}d-{stamp}.csv")
    if kind != "bookings":
        raise ApiError("kind must be bookings or resources.")

    query = (Booking.query.join(Resource, Booking.resource_id == Resource.id)
             .filter(Booking.start_time >= since, Booking.start_time < now))
    if area:
        query = query.filter(Resource.area == area)
    header = ["Booking no.", "Student", "Registration number", "Resource", "Area", "Start", "End",
              "Length (hours)", "Status", "Purpose", "Decided by", "Feedback", "Collected",
              "Returned", "Minutes late", "Return condition", "Return note"]
    rows = []
    for b in query.order_by(Booking.start_time).all():
        log = b.usage_log
        rows.append([
            b.id, b.user.full_name if b.user else "", (b.user.reg_number or "") if b.user else "",
            b.resource.name, b.resource.area, local(b.start_time), local(b.end_time),
            round((b.end_time - b.start_time).total_seconds() / 3600, 2), b.status, b.purpose or "",
            b.decider.full_name if b.decider else "", b.decision_note or "",
            local(log.checked_out_at) if log else "", local(log.returned_at) if log else "",
            log.minutes_late if log and log.returned_at else "",
            (log.return_condition or "") if log else "", (log.return_note or "") if log else "",
        ])
    return _csv_response(header, rows, f"bookings-{scope}-{days}d-{stamp}.csv")
