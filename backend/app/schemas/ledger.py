from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BeforeValidator, Field, StringConstraints

from app.calculations.dates import parse_iso_date
from app.calculations.money import PAISA, parse_money

# The existing ledger supports up to Number.MAX_SAFE_INTEGER paisa per record.
_MAX_LEDGER_AMOUNT_INR = Decimal("90071992547409.91")


def _parse_ledger_money(value: str) -> Decimal:
    return parse_money(value, max_amount=_MAX_LEDGER_AMOUNT_INR)


def _parse_positive_ledger_money(value: str) -> Decimal:
    return parse_money(value, max_amount=_MAX_LEDGER_AMOUNT_INR, min_amount=PAISA)


LedgerMoney = Annotated[Decimal, BeforeValidator(_parse_ledger_money, json_schema_input_type=str)]
PositiveLedgerMoney = Annotated[Decimal, BeforeValidator(_parse_positive_ledger_money, json_schema_input_type=str)]
LedgerId = Annotated[int, Field(strict=True, gt=0)]
Category = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=100)]
LedgerDate = Annotated[date, BeforeValidator(parse_iso_date, json_schema_input_type=str)]
