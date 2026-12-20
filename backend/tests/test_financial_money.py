from decimal import ROUND_DOWN, Decimal, FloatOperation, getcontext, localcontext

import pytest

from app.calculations.money import ceil_to_paisa, parse_money, quantize_inr
from app.calculations.precision import financial_context


@pytest.mark.parametrize(
    ("raw", "expected"), [("0", "0.00"), ("+1.2", "1.20"), ("1234.56", "1234.56"), ("5000.00", "5000.00")]
)
def test_parse_money_returns_exact_paisa(raw, expected):
    assert parse_money(raw, max_amount=Decimal("5000")).as_tuple() == Decimal(expected).as_tuple()


@pytest.mark.parametrize(
    "raw", ["NaN", "Infinity", "-Infinity", "", "1,000.00", "1e2", "10.00 ", "1_000", "12.a", 10, 10.0, True, None]
)
def test_parse_money_rejects_values_outside_the_string_format(raw):
    with pytest.raises(ValueError, match="plain decimal string"):
        parse_money(raw, max_amount=Decimal("5000"))


@pytest.mark.parametrize("raw", ["1.001", "1.000", "5000.001"])
def test_parse_money_validates_scale_before_rounding(raw):
    with pytest.raises(ValueError, match="at most 2 decimal places"):
        parse_money(raw, max_amount=Decimal("5000"))


@pytest.mark.parametrize("raw", ["-0.01", "5000.01"])
def test_parse_money_enforces_caller_bounds(raw):
    with pytest.raises(ValueError, match="outside the allowed range"):
        parse_money(raw, max_amount=Decimal("5000"))


def test_signed_and_strictly_positive_money_use_explicit_lower_bounds():
    assert parse_money("-25.50", min_amount=Decimal("-100"), max_amount=Decimal("100")) == Decimal("-25.50")
    with pytest.raises(ValueError, match="outside the allowed range"):
        parse_money("0", min_amount=Decimal("0.01"), max_amount=Decimal("100"))


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("1.0049", "1.00"), ("1.005", "1.01"), ("-1.005", "-1.01"), ("9.995", "10.00"), ("-0.0049", "0.00")],
)
def test_display_money_rounds_half_up(raw, expected):
    assert quantize_inr(Decimal(raw)).as_tuple() == Decimal(expected).as_tuple()


@pytest.mark.parametrize(
    ("raw", "expected"), [("0", "0.00"), ("0.000001", "0.01"), ("1.230001", "1.24"), ("1.23", "1.23")]
)
def test_required_contribution_rounds_up_without_increasing_exact_paisa(raw, expected):
    assert ceil_to_paisa(Decimal(raw)).as_tuple() == Decimal(expected).as_tuple()


@pytest.mark.parametrize("value", [Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), 1.005])
@pytest.mark.parametrize("quantize", [quantize_inr, ceil_to_paisa])
def test_quantizers_reject_invalid_decimal_values(quantize, value):
    with pytest.raises(ValueError, match="finite Decimal"):
        quantize(value)


def test_required_contributions_cannot_be_negative():
    with pytest.raises(ValueError, match="non-negative"):
        ceil_to_paisa(Decimal("-0.001"))


def test_financial_context_keeps_full_precision_and_restores_outer_context():
    with localcontext() as outer:
        outer.prec = 6
        outer.rounding = ROUND_DOWN
        with financial_context():
            assert getcontext().prec >= 34
            assert Decimal("1234567890123456789012345678901234.56") + Decimal("0.01") == Decimal(
                "1234567890123456789012345678901234.57"
            )
            with pytest.raises(FloatOperation):
                Decimal(0.1)
        assert quantize_inr(Decimal("12345.675")) == Decimal("12345.68")
        assert (getcontext().prec, getcontext().rounding) == (6, ROUND_DOWN)


def test_paisa_rounding_keeps_large_configured_amounts_exact():
    maximum = Decimal("1" + "0" * 50)
    raw = "9" * 50 + ".99"
    assert parse_money(raw, max_amount=maximum) == Decimal(raw)
    assert quantize_inr(Decimal(raw + "5")) == Decimal("1" + "0" * 50 + ".00")
