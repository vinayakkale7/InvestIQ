from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, model_validator

from app.calculations.dates import act_365_fixed
from app.calculations.precision import parse_decimal_string
from app.calculations.rates import parse_percentage
from app.schemas.ledger import LedgerDate, LedgerMoney

_MIN_INFLATION_RATE_PCT = Decimal("-99.99")
_MAX_INFLATION_RATE_PCT = Decimal("90071992547409.91")
_MAX_HORIZON_YEARS = act_365_fixed(date.min, date.max)


def _parse_inflation_rate(value: str) -> Decimal:
    return parse_percentage(
        value, max_decimal_places=2, min_percent=_MIN_INFLATION_RATE_PCT, max_percent=_MAX_INFLATION_RATE_PCT,
    )


def _parse_horizon_years(value: str) -> Decimal:
    return parse_decimal_string(value, max_decimal_places=6, minimum=Decimal("0"), maximum=_MAX_HORIZON_YEARS)


InflationRate = Annotated[Decimal, BeforeValidator(_parse_inflation_rate, json_schema_input_type=str)]
InflationHorizonYears = Annotated[Decimal, BeforeValidator(_parse_horizon_years, json_schema_input_type=str)]
InflationDirection = Literal["future_nominal_cost", "today_purchasing_power"]
InflationDirectionLabel = Literal["Future nominal cost", "Purchasing power in today's INR"]
InflationInputBasis = Literal["present_day_inr", "future_nominal_inr"]
InflationPeriodBasis = Literal["decimal_years", "act_365_fixed"]
InflationPeriodConvention = Literal["Explicit decimal years", "ACT/365 Fixed"]


class InflationAdjustmentRequest(BaseModel):
    """An INR amount and explicit inflation assumptions anchored to an Asia/Kolkata date."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    as_of_date: LedgerDate
    original_amount_inr: LedgerMoney
    annual_inflation_rate_pct: InflationRate
    direction: InflationDirection
    period_basis: InflationPeriodBasis
    horizon_years: InflationHorizonYears | None = None
    end_date: LedgerDate | None = None

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        if self.period_basis == "decimal_years":
            if self.horizon_years is None or self.end_date is not None:
                raise ValueError("Supply only horizon_years for the decimal_years period.")
        else:
            if self.end_date is None or self.horizon_years is not None:
                raise ValueError("Supply only end_date for the act_365_fixed period.")
            if self.end_date < self.as_of_date:
                raise ValueError("The end date must be on or after the as-of date.")
        return self


class InflationAdjustmentResult(BaseModel):
    as_of_date: date
    end_date: date | None
    elapsed_days: int | None
    currency: Literal["INR"] = "INR"
    timezone: Literal["Asia/Kolkata"] = "Asia/Kolkata"
    original_amount_inr: Decimal
    adjusted_amount_inr: Decimal
    annual_inflation_rate_pct: Decimal
    annual_inflation_rate_fraction: Decimal
    horizon_years: Decimal
    period_basis: InflationPeriodBasis
    period_convention: InflationPeriodConvention
    inflation_factor: Decimal
    direction: InflationDirection
    direction_label: InflationDirectionLabel
    input_basis: InflationInputBasis
    assumptions: tuple[str, ...] = (
        "The supplied annual inflation rate stays constant and compounds annually over the stated horizon.",
        "Today's INR refers to purchasing power on the supplied as-of date.",
    )
