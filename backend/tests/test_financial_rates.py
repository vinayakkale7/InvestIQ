from decimal import Decimal, localcontext

import pytest

from app.calculations.rates import (
    effective_annual_to_monthly,
    nominal_annual_to_monthly,
    parse_percentage,
    percentage_to_fraction,
)


def test_percentage_units_and_rate_periods_are_converted_separately():
    percent = parse_percentage("12", max_decimal_places=4, min_percent=Decimal("0"), max_percent=Decimal("30"))
    assert percent == Decimal("12")
    annual = percentage_to_fraction(percent)
    assert annual == Decimal("0.12")
    assert nominal_annual_to_monthly(annual) == Decimal("0.01")
    assert effective_annual_to_monthly(annual).quantize(Decimal("0.000000000000000000000001")) == Decimal(
        "0.009488792934582974126355"
    )


@pytest.mark.parametrize(
    ("raw", "message"),
    [("2.5000", "decimal places"), ("NaN", "decimal string"), ("12%", "decimal string"),
     (12.0, "decimal string"), ("-0.001", "outside"), ("30.001", "outside")],
)
def test_validate_rate_inputs_with_field_precision_and_bounds(raw, message):
    with pytest.raises(ValueError, match=message):
        parse_percentage(raw, max_decimal_places=3, min_percent=Decimal("0"), max_percent=Decimal("30"))


def test_zero_and_negative_rates_are_supported_when_the_field_permits_them():
    percent = parse_percentage("-12.00", max_decimal_places=2, min_percent=Decimal("-40"), max_percent=Decimal("30"))
    assert nominal_annual_to_monthly(percentage_to_fraction(percent)) == Decimal("-0.01")
    assert effective_annual_to_monthly(Decimal("-0.12")) < Decimal("-0.01")
    assert effective_annual_to_monthly(Decimal("0")) == Decimal("0")


def test_effective_annual_conversion_preserves_small_nonzero_rates():
    with localcontext() as outer:
        outer.prec = 6
        monthly = effective_annual_to_monthly(Decimal("1e-55"))
        assert Decimal("8.33333e-57") < monthly < Decimal("8.33334e-57")


@pytest.mark.parametrize("rate", [Decimal("-1"), Decimal("-1.01")])
def test_effective_annual_rate_must_exceed_negative_one(rate):
    with pytest.raises(ValueError, match="greater than -100%"):
        effective_annual_to_monthly(rate)


@pytest.mark.parametrize("convert", [percentage_to_fraction, nominal_annual_to_monthly, effective_annual_to_monthly])
@pytest.mark.parametrize("value", [Decimal("Infinity"), 0.12])
def test_rate_conversions_require_finite_decimal_inputs(convert, value):
    with pytest.raises(ValueError, match="finite Decimal"):
        convert(value)
