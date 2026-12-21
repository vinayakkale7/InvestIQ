from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.calculations.rates import parse_percentage
from app.schemas.cash_flow import ReportingPeriod
from app.schemas.emergency_fund import (
    AssetEarmark as AssetEarmark,
    EmergencyFundSources,
    EssentialExpenseSource as EssentialExpenseSource,
    ExpenseDataFlag,
    PositiveMonths,
    TransactionCoverage,
)
from app.schemas.net_worth import ActiveLoanLedger


def _parse_liability_threshold(value: str) -> Decimal:
    return parse_percentage(
        value, max_decimal_places=2, min_percent=Decimal("0"), max_percent=Decimal("1e24"),
    )


class FinancialHealthThresholds(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    emergency_coverage_target_months: PositiveMonths | None = None
    high_liability_to_asset_ratio_pct: Annotated[
        Decimal, BeforeValidator(_parse_liability_threshold, json_schema_input_type=str)
    ] | None = None


class FinancialHealthRequest(EmergencyFundSources):
    """One historical cash-flow month and current ledgers as of the reporting cutoff."""

    loans: ActiveLoanLedger | None = None
    thresholds: FinancialHealthThresholds = Field(default_factory=FinancialHealthThresholds)


HealthDataFlag = Literal[
    ExpenseDataFlag,
    "missing_contractual_emi",
    "missing_emergency_earmarks",
    "missing_asset_ledger",
    "missing_loan_ledger",
]
IndicatorUnit = Literal["INR", "percent", "months"]


class FinancialHealthIndicator(BaseModel):
    status: Literal["available", "insufficient_data", "zero_denominator"]
    value: Decimal | None
    unit: IndicatorUnit
    input_basis: str
    numerator: Decimal | None = None
    denominator: Decimal | None = None
    flags: tuple[HealthDataFlag, ...] = ()
    explanation: str | None = None


class FinancialHealthInputs(BaseModel):
    recorded_income_inr: Decimal | None
    recorded_expenses_inr: Decimal | None
    recorded_surplus_inr: Decimal | None
    recorded_emi_expenses_inr: Decimal | None
    contractual_monthly_emi_inr: Decimal | None
    essential_categories: tuple[str, ...]
    derived_essential_monthly_expenses_inr: Decimal | None
    essential_expense_derivation_flags: tuple[HealthDataFlag, ...]
    essential_monthly_expense_override_inr: Decimal | None
    essential_monthly_expenses_inr: Decimal | None
    essential_expense_source: EssentialExpenseSource | None
    eligible_emergency_savings_inr: Decimal | None
    total_assets_inr: Decimal | None
    total_liabilities_inr: Decimal | None


class FinancialHealthCoverage(BaseModel):
    transaction_coverage: TransactionCoverage
    transaction_count: int | None
    asset_count: int | None
    active_loan_count: int | None
    earmark_count: int | None


class FinancialHealthObservation(BaseModel):
    code: Literal[
        "negative_cash_flow", "emi_exceeds_income", "emergency_coverage_below_selected_target",
        "high_liability_to_asset_ratio",
    ]
    indicator: Literal["monthly_surplus", "debt_service_ratio", "emergency_fund_coverage", "liability_to_asset_ratio"]
    actual: Decimal
    comparison: Literal["less_than", "greater_than"]
    compared_to: Decimal
    unit: IndicatorUnit


class FinancialHealthResult(BaseModel):
    as_of_date: date
    reporting_period: ReportingPeriod
    currency: Literal["INR"] = "INR"
    input_basis: Literal["historical_calendar_month_and_current_snapshot"] = "historical_calendar_month_and_current_snapshot"
    assumptions: tuple[str, ...] = (
        "Cash-flow expenses include recorded EMI once. Contractual EMI applies to the reporting month.",
        "Asset and outstanding-principal values are current as of the snapshot date.",
        "Emergency savings remain part of the parent asset values.",
    )
    coverage: FinancialHealthCoverage
    inputs: FinancialHealthInputs
    thresholds: FinancialHealthThresholds
    insufficient_data: tuple[HealthDataFlag, ...]
    monthly_surplus: FinancialHealthIndicator
    savings_rate: FinancialHealthIndicator
    debt_service_ratio: FinancialHealthIndicator
    emergency_fund_coverage: FinancialHealthIndicator
    liability_to_asset_ratio: FinancialHealthIndicator
    net_worth: FinancialHealthIndicator
    observations: tuple[FinancialHealthObservation, ...]
