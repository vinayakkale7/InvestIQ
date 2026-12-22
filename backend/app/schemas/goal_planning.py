from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.calculations.rates import parse_percentage
from app.schemas.emergency_fund import AssetEarmark, validate_asset_earmarks
from app.schemas.ledger import LedgerDate, LedgerId, LedgerMoney
from app.schemas.net_worth import AssetLedger

_MIN_ANNUAL_RATE_PCT = Decimal("-99.99")
_MAX_ANNUAL_RATE_PCT = Decimal("90071992547409.91")


def _parse_annual_rate(value: str) -> Decimal:
    return parse_percentage(
        value, max_decimal_places=2, min_percent=_MIN_ANNUAL_RATE_PCT, max_percent=_MAX_ANNUAL_RATE_PCT,
    )


GoalAnnualRate = Annotated[Decimal, BeforeValidator(_parse_annual_rate, json_schema_input_type=str)]
GoalYear = Annotated[int, Field(strict=True, ge=date.min.year, le=date.max.year)]
TargetDateSource = Literal["exact_date", "year_end"]
GoalSavingsSource = Literal["asset_earmarks", "provisional_off_ledger"]
GoalPlanningDataFlag = Literal["missing_asset_ledger", "missing_goal_earmarks"]


class GoalPlanningRequest(BaseModel):
    """A goal's current cost, funding sources, deadline, and projection assumptions."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    goal_id: LedgerId
    as_of_date: LedgerDate
    present_target_cost_inr: LedgerMoney
    target_date: LedgerDate | None = None
    year: GoalYear | None = None
    annual_inflation_rate_pct: GoalAnnualRate
    annual_investment_return_pct: GoalAnnualRate
    contribution_frequency: Literal["monthly"]
    assets: AssetLedger | None = None
    earmarks: tuple[AssetEarmark, ...] | None = None
    provisional_off_ledger_savings_inr: LedgerMoney | None = None

    @model_validator(mode="after")
    def validate_deadline_and_earmarks(self) -> Self:
        if self.target_date is None and self.year is None:
            raise ValueError("A target date or legacy goal year is required.")
        if self.assets is not None and self.earmarks is not None:
            validate_asset_earmarks(self.assets, self.earmarks)
        return self


class GoalPlanningResult(BaseModel):
    goal_id: int
    as_of_date: date
    target_date: date
    target_date_source: TargetDateSource
    is_overdue: bool
    currency: Literal["INR"] = "INR"
    timezone: Literal["Asia/Kolkata"] = "Asia/Kolkata"
    input_basis: Literal["present_goal_cost_and_assumed_rates"] = "present_goal_cost_and_assumed_rates"
    assumptions: tuple[str, ...] = (
        "A year-only deadline falls on 31 December of the supplied year.",
        "Inflation compounds over elapsed calendar days divided by 365 (ACT/365 Fixed).",
        "Contributions fall at calendar month ends strictly after the as-of date through the target date.",
        "Investment growth uses the assumed nominal annual return divided by 12 over full payment periods.",
    )
    annual_inflation_rate_pct: Decimal
    annual_investment_return_pct: Decimal
    monthly_investment_return_fraction: Decimal
    contribution_frequency: Literal["monthly"]
    months_remaining: int
    years_to_target: Decimal | None
    present_target_cost_inr: Decimal
    savings_source: GoalSavingsSource | None
    present_savings_inr: Decimal | None
    provisional_off_ledger_savings_inr: Decimal | None
    today_gap_inr: Decimal | None
    future_target_inr: Decimal | None
    future_value_of_saved_inr: Decimal | None
    funding_gap_at_target_inr: Decimal | None
    required_monthly_contribution_inr: Decimal | None
    immediate_funding_gap_inr: Decimal | None
    insufficient_data: tuple[GoalPlanningDataFlag, ...]
