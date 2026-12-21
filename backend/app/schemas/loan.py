from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, model_validator

from app.calculations.dates import month_end
from app.calculations.rates import parse_percentage
from app.schemas.ledger import LedgerDate, LedgerMoney, PositiveLedgerMoney

# Match the loan register's existing rate input scale and storage bound.
_MAX_ANNUAL_INTEREST_RATE_PCT = Decimal("90071992547409.91")


def _parse_annual_interest_rate(value: str) -> Decimal:
    return parse_percentage(
        value, max_decimal_places=2, min_percent=Decimal("0"), max_percent=_MAX_ANNUAL_INTEREST_RATE_PCT,
    )


AnnualRateConvention = Literal["nominal", "effective"]
EmiComparisonStatus = Literal["not_entered", "matches", "below_calculated", "above_calculated", "insufficient"]


class LoanRequest(BaseModel):
    """Remaining loan terms as of an Asia/Kolkata calendar date."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    as_of_date: LedgerDate
    outstanding_principal_inr: LedgerMoney
    annual_interest_rate_pct: Annotated[
        Decimal, BeforeValidator(_parse_annual_interest_rate, json_schema_input_type=str)
    ]
    remaining_tenure_months: int
    annual_rate_convention: AnnualRateConvention = "nominal"
    payment_frequency: Literal["monthly"] = "monthly"
    original_principal_inr: PositiveLedgerMoney | None = None
    entered_emi_inr: LedgerMoney | None = None

    @model_validator(mode="after")
    def validate_remaining_terms(self) -> Self:
        principal = self.outstanding_principal_inr
        if self.original_principal_inr is not None and principal > self.original_principal_inr:
            raise ValueError("Outstanding principal cannot exceed original principal.")
        if principal == 0:
            return self

        if self.remaining_tenure_months <= 0:
            raise ValueError("Remaining tenure must be positive for a nonzero outstanding principal.")
        cutoff = self.as_of_date
        available_months = (date.max.year - cutoff.year) * 12 + (date.max.month - cutoff.month)
        if cutoff < month_end(cutoff):
            available_months += 1
        if self.remaining_tenure_months > available_months:
            raise ValueError("The loan tenure extends beyond the supported payment date range.")
        return self


class AmortizationRow(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    installment_number: int
    payment_date: date
    opening_principal_inr: Decimal
    scheduled_payment_inr: Decimal
    interest_inr: Decimal
    principal_repayment_inr: Decimal
    closing_principal_inr: Decimal


class EmiComparison(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    calculated_emi_inr: Decimal
    entered_emi_inr: Decimal | None
    emi_difference_inr: Decimal | None
    status: EmiComparisonStatus
    explanation: str


class LoanResult(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    as_of_date: date
    currency: Literal["INR"] = "INR"
    timezone: Literal["Asia/Kolkata"] = "Asia/Kolkata"
    input_basis: Literal["outstanding_principal_and_remaining_terms"] = "outstanding_principal_and_remaining_terms"
    is_estimate: Literal[True] = True
    assumptions: tuple[str, ...] = (
        "The schedule uses a fixed monthly rate on the opening principal and payments at calendar month ends.",
        "The estimate assumes zero fees, prepayments, rate changes, and arrears.",
        "Actual lender due dates and day-count interest may differ.",
    )
    outstanding_principal_inr: Decimal
    original_principal_inr: Decimal | None
    annual_interest_rate_pct: Decimal
    annual_rate_convention: AnnualRateConvention
    monthly_interest_rate_fraction: Decimal
    remaining_tenure_months: int
    payment_frequency: Literal["monthly"]
    emi_comparison: EmiComparison
    schedule: tuple[AmortizationRow, ...]
    total_remaining_payments_inr: Decimal
    total_remaining_interest_inr: Decimal
    payoff_date: date | None
