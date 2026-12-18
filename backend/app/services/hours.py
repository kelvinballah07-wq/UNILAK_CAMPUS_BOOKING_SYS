"""Opening hours and closed days for the library and laboratory desks.

Bookings must start and end while the desk is open, so students can actually collect
and return items. A multi-day equipment loan may run through closed days, but it must
start and end on open days. An area with no opening-hours rows is treated as always
open (this keeps the API usable before hours are set up, and in the tests).
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .. import rules
from ..extensions import db
from ..models import AREAS, Closure, OpeningHours
from ..utils import ApiError

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
AREA_NAMES = {"library": "library", "laboratory": "laboratory"}


def _tz():
    return ZoneInfo(rules.LOCAL_TIMEZONE)


def to_local(dt_utc):
    """A stored (naive UTC) time as a time-zone-aware local time."""
    return dt_utc.replace(tzinfo=timezone.utc).astimezone(_tz())


def local_to_utc(local_dt):
    return local_dt.astimezone(timezone.utc).replace(tzinfo=None)


def parse_hhmm(value, field):
    try:
        hours, minutes = str(value).split(":")[:2]
        return time(int(hours), int(minutes))
    except (ValueError, TypeError):
        raise ApiError(f"{field} must be a time like 08:00.")


def ensure_default_hours():
    """Fill in the default weekly hours for any area that has none. Returns areas filled."""
    filled = []
    for area, week in rules.DEFAULT_OPENING_HOURS.items():
        if OpeningHours.query.filter_by(area=area).first():
            continue
        for weekday in range(7):
            span = week.get(weekday)
            db.session.add(OpeningHours(
                area=area, weekday=weekday,
                opens=parse_hhmm(span[0], "Opening time") if span else None,
                closes=parse_hhmm(span[1], "Closing time") if span else None))
        filled.append(area)
    db.session.commit()
    return filled


def weekly(area):
    """{weekday: (opens, closes) or None}, or None when the area has no hours (always open)."""
    rows = OpeningHours.query.filter_by(area=area).all()
    if not rows:
        return None
    week = {d: None for d in range(7)}
    for row in rows:
        if row.opens and row.closes:
            week[row.weekday] = (row.opens, row.closes)
    return week


def closure_on(area, day):
    """The closure covering this date for this area (or for both areas), if any."""
    return (Closure.query
            .filter(Closure.start_date <= day, Closure.end_date >= day)
            .filter((Closure.area == area) | (Closure.area.is_(None)))
            .first())


def _fmt(t):
    return t.strftime("%H:%M")


def check_booking_hours(resource, start, end):
    """Refuse a booking that starts or ends while the resource's desk is closed."""
    week = weekly(resource.area)
    place = AREA_NAMES[resource.area]
    ls, le = to_local(start), to_local(end)

    for moment, label in ((ls, "start"), (le, "end")):
        closed = closure_on(resource.area, moment.date())
        if closed:
            raise ApiError(f"The {place} is closed on {moment.strftime('%a %d %b')} "
                           f"({closed.reason}). Choose another day.")

    if week is None:
        return
    multi_day = ls.date() != le.date()

    span = week[ls.weekday()]
    if span is None:
        raise ApiError(f"The {place} is closed on {DAY_NAMES[ls.weekday()]}s. Choose another day.")
    opens, closes = span
    if not (opens <= ls.time() < closes):
        raise ApiError(f"The {place} is open {_fmt(opens)}–{_fmt(closes)} on "
                       f"{DAY_NAMES[ls.weekday()]}s. Start inside opening hours.")

    span = week[le.weekday()]
    if span is None:
        raise ApiError(f"The {place} is closed on {DAY_NAMES[le.weekday()]}s, so the item could not "
                       f"be returned then. Choose a different length.")
    opens, closes = span
    if not (opens < le.time() <= closes):
        if multi_day:
            raise ApiError(f"Items must be returned while the {place} is open "
                           f"({_fmt(opens)}–{_fmt(closes)} on {DAY_NAMES[le.weekday()]}s). "
                           f"Choose a different start time or length.")
        raise ApiError(f"The {place} closes at {_fmt(closes)} on {DAY_NAMES[le.weekday()]}s. "
                       f"Choose a shorter time.")


def open_hours_between(area, since, until):
    """Hours the desk is open between two UTC times (for utilization). Falls back to
    OPEN_HOURS_PER_DAY a day when no opening hours are set."""
    week = weekly(area)
    if week is None:
        return (until - since).total_seconds() / 86400 * rules.OPEN_HOURS_PER_DAY
    total = 0.0
    day = to_local(since).date()
    last = to_local(until).date()
    tz = _tz()
    while day <= last:
        span = week[day.weekday()]
        if span and not closure_on(area, day):
            o = local_to_utc(datetime.combine(day, span[0], tz))
            c = local_to_utc(datetime.combine(day, span[1], tz))
            lo, hi = max(o, since), min(c, until)
            if hi > lo:
                total += (hi - lo).total_seconds() / 3600
        day += timedelta(days=1)
    return total


def schedule(area):
    """Weekly hours and upcoming closures, for the calendar and the staff page."""
    rows = {r.weekday: r for r in OpeningHours.query.filter_by(area=area).all()}
    week = [rows[d].to_dict() if d in rows else {"weekday": d, "closed": False, "opens": None,
                                                    "closes": None, "always_open": True}
            for d in range(7)]
    today = datetime.now(_tz()).date()
    closures = (Closure.query.filter(Closure.end_date >= today)
                .filter((Closure.area == area) | (Closure.area.is_(None)))
                .order_by(Closure.start_date).all())
    return {"set": bool(rows), "weekly": week, "closures": [c.to_dict() for c in closures]}


def all_schedules():
    return {area: schedule(area) for area in AREAS}


def parse_date(value, field):
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ApiError(f"{field} must be a date like 2026-12-25.")
