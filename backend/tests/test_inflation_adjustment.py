import json
from datetime import date
from decimal import ROUND_DOWN, Decimal, FloatOperation, localcontext

import pytest
from pydantic import ValidationError

from app.calculations.inflation_adjustment import adjust_for_inflation
from app.schemas.inflation_adjustment import InflationAdjustmentRequest

BASE_INPUTS = {
    "as_of_date": "2026-12-31",
    "original_amount_inr": "100000",
    "annual_inflation_rate_pct": "6",
    "direction": "future_nominal_cost",
    "period_basis": "decimal_years",
    "horizon_years": "2",
}


def inflation_request(**fields):
    return InflationAdjustmentRequest.model_validate({**BASE_INPUTS, **fields})


def adjust(**fields):
    return adjust_for_inflation(inflation_request(**fields))


def test_first_specification_example_calculates_future_nominal_cost():
    result = adjust()

    assert result.original_amount_inr.as_tuple() == Decimal("100000.00").as_tuple()
    assert result.adjusted_amount_inr.as_tuple() == Decimal("112360.00").as_tuple()
    assert result.annual_inflation_rate_pct == Decimal("6")
    assert result.annual_inflation_rate_fraction == Decimal("0.06")
    assert result.horizon_years == Decimal("2")
    assert result.inflation_factor == Decimal("1.1236")
    assert result.direction == "future_nominal_cost"
    assert result.direction_label == "Future nominal cost"
    assert result.input_basis == "present_day_inr"
    assert result.currency == "INR"
    assert result.period_basis == "decimal_years"
    assert result.period_convention == "Explicit decimal years"
    assert result.as_of_date == date(2026, 12, 31)
    assert result.end_date is result.elapsed_days is None


def test_second_specification_example_calculates_purchasing_power_in_todays_inr():
    result = adjust(
        original_amount_inr="120000", annual_inflation_rate_pct="5", horizon_years="1",
        direction="today_purchasing_power",
    )

    assert result.original_amount_inr.as_tuple() == Decimal("120000.00").as_tuple()
    assert result.adjusted_amount_inr.as_tuple() == Decimal("114285.71").as_tuple()
    assert result.annual_inflation_rate_pct == Decimal("5")
    assert result.annual_inflation_rate_fraction == Decimal("0.05")
    assert result.horizon_years == Decimal("1")
    assert result.inflation_factor == Decimal("1.05")
    assert result.direction == "today_purchasing_power"
    assert result.direction_label == "Purchasing power in today's INR"
    assert result.input_basis == "future_nominal_inr"


@pytest.mark.parametrize(("direction", "amount", "expected"), [
    ("future_nominal_cost", "10000", "11000.00"),
    ("today_purchasing_power", "11000", "10000.00"),
])
def test_both_directions_compound_over_an_explicit_fractional_year(direction, amount, expected):
    result = adjust(
        original_amount_inr=amount, annual_inflation_rate_pct="21", horizon_years="0.500000", direction=direction,
    )

    assert result.horizon_years.as_tuple() == Decimal("0.500000").as_tuple()
    assert result.inflation_factor == Decimal("1.1")
    assert result.adjusted_amount_inr == Decimal(expected)


def test_date_interval_uses_actual_leap_year_days_divided_by_365():
    result = adjust(
        as_of_date="2027-12-31", end_date="2028-12-31", original_amount_inr="10000",
        annual_inflation_rate_pct="12", period_basis="act_365_fixed", horizon_years=None,
    )

    assert result.period_basis == "act_365_fixed"
    assert result.period_convention == "ACT/365 Fixed"
    assert result.as_of_date == date(2027, 12, 31)
    assert result.end_date == date(2028, 12, 31)
    assert result.elapsed_days == 366
    assert Decimal("1.00273972602739726027397260") < result.horizon_years < Decimal("1.00273972602739726027397261")
    assert result.adjusted_amount_inr == Decimal("11203.48")


def test_a_same_day_interval_has_zero_elapsed_years():
    result = adjust(
        end_date=BASE_INPUTS["as_of_date"], period_basis="act_365_fixed", horizon_years=None,
        original_amount_inr="134.19", direction="today_purchasing_power",
    )

    assert result.elapsed_days == 0
    assert result.horizon_years == Decimal("0")
    assert result.inflation_factor == Decimal("1")
    assert result.adjusted_amount_inr == Decimal("134.19")


@pytest.mark.parametrize("direction", ["future_nominal_cost", "today_purchasing_power"])
@pytest.mark.parametrize(("rate", "years"), [("0", "2.125"), ("9.75", "0")])
def test_zero_inflation_or_years_preserves_the_original_amount(direction, rate, years):
    result = adjust(
        original_amount_inr="123.45", annual_inflation_rate_pct=rate, horizon_years=years, direction=direction,
    )

    assert result.inflation_factor == Decimal("1")
    assert result.adjusted_amount_inr.as_tuple() == result.original_amount_inr.as_tuple()


@pytest.mark.parametrize(("direction", "expected"), [
    ("future_nominal_cost", "0.01"), ("today_purchasing_power", "1000000.00"),
])
def test_deflation_above_negative_100_percent_is_supported(direction, expected):
    result = adjust(
        original_amount_inr="100", annual_inflation_rate_pct="-99.99", horizon_years="1", direction=direction,
    )

    assert result.inflation_factor == Decimal("0.0001")
    assert result.adjusted_amount_inr == Decimal(expected)


@pytest.mark.parametrize(("direction", "amount", "rate", "expected"), [
    ("future_nominal_cost", "1.00", "0.50", "1.01"),
    ("today_purchasing_power", "1.01", "100", "0.51"),
])
def test_display_amounts_round_half_up_at_exact_half_paisa(direction, amount, rate, expected):
    result = adjust(original_amount_inr=amount, annual_inflation_rate_pct=rate, horizon_years="1", direction=direction)

    assert result.adjusted_amount_inr.as_tuple() == Decimal(expected).as_tuple()


def test_zero_amount_is_valid_even_with_nonzero_inflation_and_time():
    result = adjust(original_amount_inr="0", direction="today_purchasing_power")

    assert result.original_amount_inr.as_tuple() == result.adjusted_amount_inr.as_tuple() == Decimal("0.00").as_tuple()


def test_fractional_inflation_of_large_amounts_keeps_paisa_with_a_low_caller_precision():
    with localcontext() as caller:
        caller.prec = 6
        caller.rounding = ROUND_DOWN
        caller.traps[FloatOperation] = True
        result = adjust(original_amount_inr="90071992547409.91", annual_inflation_rate_pct="0.01", horizon_years="0.5")

        assert caller.prec == 6
        assert caller.rounding == ROUND_DOWN

    assert result.adjusted_amount_inr == Decimal("90076496034452.92")
    assert Decimal("1.00004999875006249609402341699379869721") < result.inflation_factor < Decimal(
        "1.00004999875006249609402341699379869722",
    )


@pytest.mark.parametrize("raw", [
    "NaN", "sNaN", "Infinity", "-Infinity", "", " 1 ", "1,000.00", "1e2", "2.5%", "1/2", 1, 1.25, True, Decimal("1"),
])
def test_amount_rate_and_years_require_plain_decimal_strings(raw):
    with pytest.raises(ValidationError) as error:
        inflation_request(original_amount_inr=raw, annual_inflation_rate_pct=raw, horizon_years=raw)

    assert {issue["loc"] for issue in error.value.errors(include_input=False)} == {
        ("original_amount_inr",), ("annual_inflation_rate_pct",), ("horizon_years",),
    }


@pytest.mark.parametrize(("field", "value"), [
    ("original_amount_inr", "-0.01"), ("original_amount_inr", "90071992547409.92"),
    ("annual_inflation_rate_pct", "-100"), ("annual_inflation_rate_pct", "-100.01"),
    ("annual_inflation_rate_pct", "90071992547409.92"),
    ("horizon_years", "-0.5"), ("horizon_years", "10005.638357"),
])
def test_values_outside_the_configured_bounds_are_rejected(field, value):
    with pytest.raises(ValidationError, match="outside the allowed range") as error:
        inflation_request(**{field: value})

    assert error.value.errors(include_input=False)[0]["loc"] == (field,)


@pytest.mark.parametrize(("field", "value", "max_places"), [
    ("original_amount_inr", "1.000", 2), ("annual_inflation_rate_pct", "6.001", 2),
    ("horizon_years", "0.5000000", 6),
])
def test_excess_decimal_places_are_rejected_before_calculation(field, value, max_places):
    with pytest.raises(ValidationError, match=f"at most {max_places} decimal places") as error:
        inflation_request(**{field: value})

    assert error.value.errors(include_input=False)[0]["loc"] == (field,)


@pytest.mark.parametrize(("fields", "message"), [
    ({"direction": "investment_return"}, "direction"),
    ({"period_basis": "calendar_year"}, "period_basis"),
    ({"as_of_date": "2026-02-29"}, "as_of_date"),
    ({"as_of_date": "2026-12-31T00:00:00Z"}, "YYYY-MM-DD"),
    ({"period_basis": "act_365_fixed", "end_date": "2027-2-01", "horizon_years": None}, "YYYY-MM-DD"),
    ({"horizon_years": None}, "Supply only horizon_years"),
    ({"end_date": "2027-12-31"}, "Supply only horizon_years"),
    ({"period_basis": "act_365_fixed", "horizon_years": None}, "Supply only end_date"),
    ({"period_basis": "act_365_fixed", "end_date": "2027-12-31"}, "Supply only end_date"),
    ({"period_basis": "act_365_fixed", "end_date": "2026-12-30", "horizon_years": None}, "on or after"),
    ({"investment_return_pct": "7"}, "Extra inputs are not permitted"),
])
def test_unsupported_or_inconsistent_request_fields_are_rejected(fields, message):
    with pytest.raises(ValidationError, match=message):
        inflation_request(**fields)


@pytest.mark.parametrize("field", ["as_of_date", "original_amount_inr", "annual_inflation_rate_pct", "direction", "period_basis"])
def test_the_request_requires_an_explicit_anchor_amount_rate_direction_and_period_basis(field):
    fields = BASE_INPUTS.copy()
    del fields[field]

    with pytest.raises(ValidationError, match=field):
        InflationAdjustmentRequest.model_validate(fields)


def test_json_serializes_the_amounts_and_used_date_convention():
    request = InflationAdjustmentRequest.model_validate_json('''{
        "as_of_date": "2026-12-31",
        "end_date": "2027-12-31",
        "original_amount_inr": "120000",
        "annual_inflation_rate_pct": "5",
        "direction": "today_purchasing_power",
        "period_basis": "act_365_fixed"
    }''')
    payload = json.loads(adjust_for_inflation(request).model_dump_json())

    assert payload["original_amount_inr"] == "120000.00"
    assert payload["adjusted_amount_inr"] == "114285.71"
    assert payload["annual_inflation_rate_pct"] == "5"
    assert payload["annual_inflation_rate_fraction"] == "0.05"
    assert payload["horizon_years"] == "1"
    assert payload["inflation_factor"] == "1.05"
    assert payload["as_of_date"] == "2026-12-31"
    assert payload["end_date"] == "2027-12-31"
    assert payload["elapsed_days"] == 365
    assert payload["timezone"] == "Asia/Kolkata"
    assert payload["period_convention"] == "ACT/365 Fixed"
    assert payload["currency"] == "INR"
