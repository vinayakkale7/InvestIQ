from datetime import UTC, date, datetime
from decimal import Decimal, localcontext

import pytest

from app.calculations.dates import act_365_fixed, kolkata_date, month_end, month_ends_after, parse_iso_date


def test_parse_iso_date_round_trips_a_valid_leap_day():
    assert parse_iso_date("2028-02-29").isoformat() == "2028-02-29"


@pytest.mark.parametrize(
    "raw", ["20270228", "2027-W01-1", "2027-2-28", "2027-02-29", "2027-13-01", "2027-02-28T00:00:00Z", " 2027-02-28"]
)
def test_parse_iso_date_rejects_invalid_or_noncanonical_dates(raw):
    with pytest.raises(ValueError):
        parse_iso_date(raw)


@pytest.mark.parametrize(
    ("utc_hour", "utc_minute", "expected"), [(18, 29, date(2026, 12, 31)), (18, 30, date(2027, 1, 1))]
)
def test_kolkata_date_rolls_over_at_local_midnight(utc_hour, utc_minute, expected):
    assert kolkata_date(datetime(2026, 12, 31, utc_hour, utc_minute, tzinfo=UTC)) == expected


def test_kolkata_date_rejects_naive_timestamps():
    with pytest.raises(ValueError, match="timezone-aware datetime"):
        kolkata_date(datetime(2027, 1, 1))


def test_month_ends_exclude_start_include_end_and_cover_leap_february():
    assert month_ends_after(date(2028, 1, 31), date(2028, 3, 31)) == (date(2028, 2, 29), date(2028, 3, 31))
    assert month_ends_after(date(2027, 2, 10), date(2027, 3, 30)) == (date(2027, 2, 28),)


def test_month_end_ranges_handle_empty_ranges_and_max_supported_date():
    assert month_ends_after(date(2027, 1, 31), date(2027, 1, 31)) == ()
    assert month_ends_after(date(2027, 1, 31), date(2027, 1, 30)) == ()
    assert month_ends_after(date(9999, 12, 30), date.max) == (date.max,)


def test_act_365_fixed_uses_elapsed_calendar_days_even_across_leap_years():
    assert act_365_fixed(date(2026, 12, 31), date(2027, 12, 31)) == Decimal("1")
    assert act_365_fixed(date(2028, 2, 29), date(2028, 2, 29)) == Decimal("0")
    with localcontext() as context:
        context.prec = 6
        fraction = act_365_fixed(date(2027, 12, 31), date(2028, 12, 31))
        assert Decimal("1.00273972602739726027397260") < fraction < Decimal("1.00273972602739726027397261")


def test_act_365_fixed_rejects_negative_intervals():
    with pytest.raises(ValueError, match="on or after"):
        act_365_fixed(date(2027, 1, 2), date(2027, 1, 1))


def test_date_only_helpers_reject_datetime_values():
    with pytest.raises(ValueError, match="calendar date"):
        month_end(datetime(2027, 1, 2, tzinfo=UTC))
