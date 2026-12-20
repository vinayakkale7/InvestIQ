from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal, InvalidOperation

from app.calculations.precision import financial_context, parse_decimal_string, require_finite_decimal

PAISA = Decimal("0.01")


def parse_money(
    value: str, *, max_amount: Decimal, min_amount: Decimal = Decimal("0")
) -> Decimal:
    """Validate an INR input and return its exact value in rupees to two places."""
    amount = parse_decimal_string(value, max_decimal_places=2, minimum=min_amount, maximum=max_amount)
    return quantize_inr(amount)


def quantize_inr(amount: Decimal) -> Decimal:
    """Round a calculated INR amount to paisa for display or a payment row."""
    require_finite_decimal(amount)
    return _quantize_paisa(amount, ROUND_HALF_UP)


def ceil_to_paisa(amount: Decimal) -> Decimal:
    """Round a non-negative required contribution up to paisa."""
    require_finite_decimal(amount)
    if amount < 0:
        raise ValueError("A required contribution must be non-negative.")
    return _quantize_paisa(amount, ROUND_CEILING)


def _quantize_paisa(amount: Decimal, rounding: str) -> Decimal:
    with financial_context() as context:
        if not amount.is_zero():
            # Allow two decimal places plus a possible carry into a new integer digit.
            context.prec = max(context.prec, min(amount.adjusted(), context.Emax) + 4)
        try:
            rounded = amount.quantize(PAISA, rounding=rounding)
        except InvalidOperation:
            raise ValueError("Amount is outside the Decimal range for paisa rounding.") from None
    return rounded.copy_abs() if rounded.is_zero() else rounded
