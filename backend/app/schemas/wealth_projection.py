from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StrictBool, field_validator, model_validator

from app.calculations.dates import month_end
from app.calculations.precision import financial_context
from app.calculations.rates import parse_percentage
from app.schemas.asset_allocation import AssetAllocationRequest, normalize_asset_category
from app.schemas.inflation_adjustment import InflationRate
from app.schemas.ledger import Category, LedgerDate, LedgerId, LedgerMoney
from app.schemas.loan import AnnualRateConvention, EmiComparison

_MAX_RATE_PCT = Decimal("90071992547409.91")
_FULL_ALLOCATION_PCT = Decimal("100")


def _parse_growth_rate(value: str) -> Decimal:
    return parse_percentage(value, max_decimal_places=2, min_percent=Decimal("-99.99"), max_percent=_MAX_RATE_PCT)


def _parse_loan_rate(value: str) -> Decimal:
    return parse_percentage(value, max_decimal_places=2, min_percent=Decimal("0"), max_percent=_MAX_RATE_PCT)


def _parse_allocation_share(value: str) -> Decimal:
    return parse_percentage(value, max_decimal_places=2, min_percent=Decimal("0"), max_percent=_FULL_ALLOCATION_PCT)


GrowthRate = Annotated[Decimal, BeforeValidator(_parse_growth_rate, json_schema_input_type=str)]
LoanRate = Annotated[Decimal, BeforeValidator(_parse_loan_rate, json_schema_input_type=str)]
AllocationShare = Annotated[Decimal, BeforeValidator(_parse_allocation_share, json_schema_input_type=str)]
NonNegativeMonths = Annotated[int, Field(strict=True, ge=0)]
PositiveInteger = Annotated[int, Field(strict=True, gt=0)]
DebtRepaymentBasis = Literal["calculated_emi_schedule"]


def projection_date_at(as_of_date: date, month: int) -> date:
    """Return the opening date or the specified future calendar month end."""
    if month == 0:
        return as_of_date
    offset = month - 1 if as_of_date < month_end(as_of_date) else month
    year_offset, month_index = divmod(as_of_date.month - 1 + offset, 12)
    year = as_of_date.year + year_offset
    if year > date.max.year:
        raise ValueError("The projection horizon extends beyond the supported calendar.")
    return month_end(date(year, month_index + 1, 1))


class GrowthAssumptions(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    equity_growth_pct: GrowthRate | None = None
    etfs_classified_as_equity: StrictBool = False
    etf_growth_pct: GrowthRate | None = None
    mutual_fund_growth_pct: GrowthRate | None = None
    gold_growth_pct: GrowthRate | None = None
    cash_growth_pct: GrowthRate | None = None
    fixed_deposit_growth_pct: GrowthRate | None = None
    property_growth_pct: GrowthRate | None = None
    liquid_fund_growth_pct: GrowthRate | None = None
    vehicle_growth_pct: GrowthRate | None = None
    other_assets_growth_pct: GrowthRate | None = None
    other_investments_growth_pct: GrowthRate | None = None

    @model_validator(mode="after")
    def validate_etf_basis(self) -> Self:
        if self.etfs_classified_as_equity and self.etf_growth_pct is not None:
            raise ValueError("Supply one growth assumption for ETFs through the chosen equity designation.")
        return self


class ContributionAllocation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    category: Category
    share_pct: AllocationShare

    @field_validator("category")
    @classmethod
    def canonical_category(cls, category: str) -> str:
        return normalize_asset_category(category)


class ProjectionLoan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: LedgerId
    outstanding_principal_inr: LedgerMoney | None = None
    category: Category | None = None
    annual_interest_rate_pct: LoanRate | None = None
    annual_rate_convention: AnnualRateConvention | None = None
    remaining_tenure_months: NonNegativeMonths | None = None
    entered_emi_inr: LedgerMoney | None = None
    payment_frequency: Literal["monthly"] = "monthly"

    @model_validator(mode="after")
    def validate_tenure(self) -> Self:
        principal = self.outstanding_principal_inr
        if principal is not None and principal > 0 and self.remaining_tenure_months == 0:
            raise ValueError("Remaining tenure must be positive for a nonzero outstanding principal.")
        return self


class FixedDepositTerms(BaseModel):
    """Contractual credit dates and a stated treatment for matured deposit proceeds."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    asset_id: LedgerId
    annual_nominal_rate_pct: GrowthRate
    compounds_per_year: PositiveInteger
    compounding_dates: tuple[LedgerDate, ...]
    maturity_date: LedgerDate
    maturity_treatment: Literal["hold_nominal_proceeds"]


class WealthProjectionRequest(AssetAllocationRequest):
    """A current snapshot and explicit assumptions for one illustrative scenario."""

    loans: tuple[ProjectionLoan, ...] | None = None
    horizon_months: NonNegativeMonths
    monthly_contribution_inr: LedgerMoney
    contribution_allocations: tuple[ContributionAllocation, ...] = ()
    growth_assumptions: GrowthAssumptions = Field(default_factory=GrowthAssumptions)
    annual_inflation_rate_pct: InflationRate
    debt_repayment_basis: DebtRepaymentBasis = "calculated_emi_schedule"
    chart_interval_months: PositiveInteger = 1
    fixed_deposit_terms: tuple[FixedDepositTerms, ...] = ()

    @field_validator("loans")
    @classmethod
    def unique_loan_ids(cls, loans: tuple[ProjectionLoan, ...] | None) -> tuple[ProjectionLoan, ...] | None:
        if loans is not None and len({loan.id for loan in loans}) != len(loans):
            raise ValueError("Duplicate loan IDs are not allowed.")
        return loans

    @model_validator(mode="after")
    def validate_projection_inputs(self) -> Self:
        projection_date_at(self.as_of_date, self.horizon_months)
        allocations = self.contribution_allocations
        if len({allocation.category for allocation in allocations}) != len(allocations):
            raise ValueError("Duplicate contribution allocation categories are not allowed.")
        if allocations or self.monthly_contribution_inr > 0:
            with financial_context():
                if sum(allocation.share_pct for allocation in allocations) != _FULL_ALLOCATION_PCT:
                    raise ValueError("Contribution allocation shares must sum to exactly 100%.")

        deposit_terms = self.fixed_deposit_terms
        if deposit_terms:
            if len({terms.asset_id for terms in deposit_terms}) != len(deposit_terms):
                raise ValueError("Duplicate fixed deposit contract asset IDs are not allowed.")
            deposit_ids = {asset.id for asset in self.assets if asset.category == "Fixed Deposits"}
            for terms in deposit_terms:
                if terms.asset_id not in deposit_ids:
                    raise ValueError("Fixed deposit terms must reference a supplied Fixed Deposits asset.")
                if terms.maturity_date < self.as_of_date:
                    raise ValueError("A fixed deposit maturity date must be on or after the as-of date.")
                last_date = self.as_of_date
                for credit_date in terms.compounding_dates:
                    if not last_date < credit_date <= terms.maturity_date:
                        raise ValueError("Fixed deposit credit dates must increase after the as-of date through maturity.")
                    last_date = credit_date
        return self


class MissingProjectionAssumption(BaseModel):
    code: Literal["assumption_missing"] = "assumption_missing"
    field: str
    category: str | None = None
    loan_id: int | None = None


class CategoryProjectionAssumption(BaseModel):
    assumption_key: str
    assumption_source: Literal["user_supplied", "missing", "not_required", "fixed_deposit_terms"]
    compounding_convention: Literal[
        "nominal_annual_divided_by_12", "contract_credit_dates", "monthly_and_contract_credit_dates",
    ]
    annual_nominal_growth_pct: Decimal | None
    monthly_growth_fraction: Decimal | None
    contribution_share_pct: Decimal
    monthly_contribution_inr: Decimal
    fixed_deposit_asset_ids: tuple[int, ...] = ()


class LoanProjectionAssumption(BaseModel):
    loan_id: int
    opening_principal_inr: Decimal | None
    annual_interest_rate_pct: Decimal | None
    annual_rate_convention: AnnualRateConvention | None
    remaining_tenure_months: int | None
    entered_emi_inr: Decimal | None
    emi_comparison: EmiComparison | None
    payoff_date: date | None


class WealthProjectionPoint(BaseModel):
    month: int
    projection_date: date
    years_elapsed: Decimal = Field(
        description="ACT/365 Fixed year fraction from as_of_date to projection_date, using actual calendar days divided by 365.",
    )
    asset_values_by_category_inr: dict[str, Decimal | None]
    projected_total_assets_inr: Decimal | None
    loan_balances_by_id_inr: dict[int, Decimal | None] | None
    projected_liabilities_inr: Decimal | None
    nominal_net_worth_inr: Decimal | None
    real_net_worth_in_today_inr: Decimal | None = Field(
        description="Unrounded nominal net worth deflated over years_elapsed and then rounded to the paisa.",
    )
    cumulative_contributions_inr: Decimal
    invested_balance_inr: Decimal
    investment_gain_inr: Decimal | None


class WealthProjectionResult(BaseModel):
    as_of_date: date
    end_date: date
    horizon_months: int
    chart_interval_months: int
    currency: Literal["INR"] = "INR"
    timezone: Literal["Asia/Kolkata"] = "Asia/Kolkata"
    input_basis: Literal["current_snapshot_and_user_supplied_assumptions"] = "current_snapshot_and_user_supplied_assumptions"
    scenario_label: Literal["Illustrative projection under user-supplied assumptions"] = (
        "Illustrative projection under user-supplied assumptions"
    )
    compounding_convention: Literal["nominal_annual_divided_by_12"] = "nominal_annual_divided_by_12"
    inflation_convention: Literal["ACT/365 Fixed"] = "ACT/365 Fixed"
    nominal_series_label: Literal["Nominal net worth in INR"] = "Nominal net worth in INR"
    real_series_label: Literal["Net worth in today's INR"] = "Net worth in today's INR"
    assumptions: tuple[str, ...] = (
        "Opening asset values reflect the owner's share and include any earmarks through the parent assets.",
        "Contributions use the supplied amount available after debt payments and post at calendar month ends.",
        "The loan projection uses the calculated fixed EMI and the applicable annual rate convention.",
        "The baseline assumes constant category rates and contributions, with zero taxes, fees, and withdrawals.",
    )
    annual_inflation_rate_pct: Decimal
    monthly_contribution_inr: Decimal
    debt_repayment_basis: DebtRepaymentBasis
    opening_asset_balances_inr: dict[str, Decimal]
    opening_total_assets_inr: Decimal
    opening_liabilities_inr: Decimal | None
    category_assumptions: dict[str, CategoryProjectionAssumption]
    fixed_deposit_terms: tuple[FixedDepositTerms, ...]
    loan_assumptions: tuple[LoanProjectionAssumption, ...]
    insufficient_data: tuple[MissingProjectionAssumption, ...]
    final_projection: WealthProjectionPoint
    chart_points: tuple[WealthProjectionPoint, ...]
