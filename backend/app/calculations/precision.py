import re
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    FloatOperation,
    InvalidOperation,
    Overflow,
    localcontext,
)

FINANCIAL_PRECISION = 50
_DECIMAL_STRING = re.compile(r"[+-]?[0-9]+(?:\.([0-9]+))?")


@contextmanager
def financial_context() -> Iterator[Context]:
    """Isolate financial arithmetic from the caller's Decimal settings."""
    context = Context(
        prec=FINANCIAL_PRECISION,
        rounding=ROUND_HALF_EVEN,
        traps=[DivisionByZero, FloatOperation, InvalidOperation, Overflow],
    )
    with localcontext(context) as active_context:
        yield active_context


def require_finite_decimal(value: Decimal) -> None:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("Expected a finite Decimal.")


def parse_decimal_string(
    value: str,
    *,
    max_decimal_places: int,
    minimum: Decimal,
    maximum: Decimal,
) -> Decimal:
    """Parse an exact decimal within the caller's inclusive input bounds."""
    if type(max_decimal_places) is not int or max_decimal_places < 0:
        raise ValueError("Decimal places must be a non-negative integer.")
    require_finite_decimal(minimum)
    require_finite_decimal(maximum)
    if minimum > maximum:
        raise ValueError("Minimum must not exceed maximum.")

    match = _DECIMAL_STRING.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise ValueError("Expected a plain decimal string.")
    if len(match[1] or "") > max_decimal_places:
        raise ValueError(f"Expected at most {max_decimal_places} decimal places.")

    decimal_value = Decimal(value)
    if not minimum <= decimal_value <= maximum:
        raise ValueError("Value is outside the allowed range.")
    return decimal_value
