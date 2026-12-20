import re
from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.calculations.precision import financial_context

KOLKATA = ZoneInfo("Asia/Kolkata")
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_ONE_DAY = timedelta(days=1)


def parse_iso_date(value: str) -> date:
    """Parse a calendar date in YYYY-MM-DD format."""
    if not isinstance(value, str) or _ISO_DATE.fullmatch(value) is None:
        raise ValueError("Expected a date in YYYY-MM-DD format.")
    return date.fromisoformat(value)


def kolkata_date(instant: datetime) -> date:
    """Return the calendar date in Asia/Kolkata for an aware timestamp."""
    if not isinstance(instant, datetime) or instant.utcoffset() is None:
        raise ValueError("Expected a timezone-aware datetime.")
    return instant.astimezone(KOLKATA).date()


def month_end(day: date) -> date:
    """Return the last calendar day of the given date's month."""
    _require_date(day)
    return day.replace(day=monthrange(day.year, day.month)[1])


def month_ends_after(start: date, end: date) -> tuple[date, ...]:
    """Return calendar month ends in (start, end] in chronological order."""
    _require_date(start)
    _require_date(end)
    dates = []
    current = start
    while current < end:
        current = month_end(current + _ONE_DAY)
        if current <= end:
            dates.append(current)
    return tuple(dates)


def act_365_fixed(start: date, end: date) -> Decimal:
    """Return the actual elapsed calendar days divided by 365."""
    _require_date(start)
    _require_date(end)
    days = (end - start).days
    if days < 0:
        raise ValueError("End date must be on or after start date.")
    with financial_context():
        return Decimal(days) / Decimal("365")


def _require_date(value: date) -> None:
    if not isinstance(value, date) or isinstance(value, datetime):
        raise ValueError("Expected a calendar date.")
