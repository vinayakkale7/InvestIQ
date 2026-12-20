from decimal import Decimal

from app.calculations.precision import financial_context, parse_decimal_string, require_finite_decimal

_PERCENT_SCALE = Decimal("100")
_MONTHS_PER_YEAR = Decimal("12")


def parse_percentage(
    value: str,
    *,
    max_decimal_places: int,
    min_percent: Decimal,
    max_percent: Decimal,
) -> Decimal:
    """Parse percentage units, so an input of '12' represents 12%."""
    return parse_decimal_string(
        value, max_decimal_places=max_decimal_places, minimum=min_percent, maximum=max_percent
    )


def percentage_to_fraction(percent: Decimal) -> Decimal:
    """Convert percentage units to a fraction without changing the rate period."""
    require_finite_decimal(percent)
    with financial_context():
        return percent / _PERCENT_SCALE


def nominal_annual_to_monthly(annual_fraction: Decimal) -> Decimal:
    """Convert a nominal annual fraction to a monthly fraction."""
    require_finite_decimal(annual_fraction)
    with financial_context():
        return annual_fraction / _MONTHS_PER_YEAR


def effective_annual_to_monthly(annual_fraction: Decimal) -> Decimal:
    """Convert an effective annual fraction to its equivalent monthly fraction."""
    require_finite_decimal(annual_fraction)
    if annual_fraction <= -1:
        raise ValueError("Effective annual rates must be greater than -100%.")
    if annual_fraction.is_zero():
        return Decimal("0")

    with financial_context() as context:
        precision = context.prec
        # Preserve digits lost when subtracting one from a growth factor close to one.
        context.prec += max(0, -annual_fraction.adjusted()) + 3
        monthly_fraction = (1 + annual_fraction) ** (1 / _MONTHS_PER_YEAR) - 1
        context.prec = precision
        return +monthly_fraction
