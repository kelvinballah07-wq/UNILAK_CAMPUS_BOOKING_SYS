from datetime import datetime, timezone

from flask import jsonify


class ApiError(Exception):
    """An error returned to the client as JSON with an HTTP status code."""

    def __init__(self, message, status=400, code=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def utcnow():
    """Current time in UTC, without tzinfo (how all times are stored)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(dt):
    """Format a stored UTC datetime for the API, e.g. 2026-12-17T08:00:00Z."""
    if dt is None:
        return None
    return dt.replace(microsecond=0).isoformat() + "Z"


def parse_dt(value, field="time"):
    """Parse an ISO 8601 string from the client into a naive UTC datetime."""
    if not value or not isinstance(value, str):
        raise ApiError(f"{field} is required")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ApiError(f"{field} is not a valid date and time")
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def duration_text(hours):
    """12 -> '12 hours', 24 -> '1 day', 36 -> '1 day 12 hours', 72 -> '3 days'."""
    hours = int(round(hours))
    days, rest = divmod(hours, 24)
    parts = []
    if days:
        parts.append(f"{days} day" + ("s" if days != 1 else ""))
    if rest or not days:
        parts.append(f"{rest} hour" + ("s" if rest != 1 else ""))
    return " ".join(parts)


def local_str(dt, fmt="%d %b %H:%M"):
    """Show a stored UTC time in the university's time zone, for messages."""
    from zoneinfo import ZoneInfo

    from .rules import LOCAL_TIMEZONE
    return dt.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(LOCAL_TIMEZONE)).strftime(fmt)


def error_response(err):
    body = {"error": err.message}
    if err.code:
        body["code"] = err.code
    return jsonify(body), err.status
