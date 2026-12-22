from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from app.calculations.precision import financial_context
from app.schemas.cash_flow import ReportingMonth, ReportingPeriod, TransactionLedger
from app.schemas.ledger import Category, LedgerId, LedgerMoney
from app.schemas.net_worth import AssetLedger

_ELIGIBLE_EMERGENCY_CATEGORIES = {"bank savings", "savings account", "liquid fund"}

PositiveMonths = Annotated[int, Field(strict=True, gt=0)]
EssentialExpenseSource = Literal["categories", "manual_override"]
TransactionCoverage = Literal["complete", "partial_month", "unverified", "missing"]
ExpenseDataFlag = Literal[
    "missing_transactions",
    "partial_month",
    "unverified_transaction_coverage",
    "missing_recorded_emi",
    "missing_essential_categories",
    "essential_emi_not_classified",
]
EmergencyFundDataFlag = Literal[
    ExpenseDataFlag, "zero_essential_expenses", "missing_asset_ledger", "missing_emergency_earmarks",
]


class AssetEarmark(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    asset_id: LedgerId
    purpose: Literal["emergency", "goal"]
    goal_id: LedgerId | None = None
    amount_inr: LedgerMoney

    @model_validator(mode="after")
    def validate_purpose(self) -> Self:
        if (self.purpose == "goal") != (self.goal_id is not None):
            raise ValueError("A goal ID is required for goal earmarks and forbidden for emergency earmarks.")
        return self


def validate_asset_earmarks(assets: AssetLedger, earmarks: tuple[AssetEarmark, ...]) -> None:
    """Check asset references, emergency eligibility, and capacity across all purposes."""
    assets_by_id = {asset.id: asset for asset in assets}
    reserved: dict[int, Decimal] = {}
    with financial_context():
        for earmark in earmarks:
            asset = assets_by_id.get(earmark.asset_id)
            if asset is None:
                raise ValueError("An earmark must reference an asset in the supplied ledger.")
            if earmark.purpose == "emergency" and asset.category.casefold() not in _ELIGIBLE_EMERGENCY_CATEGORIES:
                raise ValueError("An emergency earmark must reference Bank Savings, a Savings Account, or a Liquid Fund.")
            total = reserved.get(asset.id, Decimal("0.00")) + earmark.amount_inr
            if total > asset.current_value_inr:
                raise ValueError("Combined earmarks cannot exceed the value of their parent asset.")
            reserved[asset.id] = total


class EmergencyFundSources(ReportingMonth):
    """Expense and savings inputs used for emergency coverage and fund planning."""

    transactions: TransactionLedger | None = None
    transactions_complete: StrictBool = False
    contractual_monthly_emi_inr: LedgerMoney | None = Field(
        default=None, description="Total calculated contractual EMI applicable to the reporting month.",
    )
    essential_categories: tuple[Category, ...] = ()
    essential_monthly_expense_override_inr: LedgerMoney | None = None
    assets: AssetLedger | None = None
    earmarks: tuple[AssetEarmark, ...] | None = None

    @field_validator("essential_categories")
    @classmethod
    def unique_categories(cls, categories: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(categories)) != len(categories):
            raise ValueError("Essential categories must be unique.")
        return categories

    @model_validator(mode="after")
    def validate_coverage_and_earmarks(self) -> Self:
        if self.transactions_complete and self.transactions is None:
            raise ValueError("Complete transaction coverage requires a transaction ledger.")
        if self.assets is not None and self.earmarks is not None:
            validate_asset_earmarks(self.assets, self.earmarks)
        return self


class EmergencyFundRequest(EmergencyFundSources):
    """One expense reporting month and an asset snapshot for the selected funding plan."""

    coverage_months: PositiveMonths
    months_to_close: PositiveMonths | None = None
    provisional_off_ledger_savings_inr: LedgerMoney | None = None


class EmergencyFundResult(BaseModel):
    as_of_date: date
    reporting_period: ReportingPeriod
    currency: Literal["INR"] = "INR"
    input_basis: Literal["monthly_essential_expenses_and_asset_earmarks"] = "monthly_essential_expenses_and_asset_earmarks"
    assumptions: tuple[str, ...] = (
        "A manual override supplies the full monthly essential expense amount for the selected period.",
        "Recorded contractual EMI expenses count once when the EMI category is selected.",
        "Emergency savings are held within current owner-attributable asset values as of the snapshot date.",
        "The funding plan uses a fixed INR target with zero growth or inflation over the selected period.",
        "Provisional coverage uses the supplied unreconciled amount alone.",
    )
    transaction_coverage: TransactionCoverage
    essential_categories: tuple[str, ...]
    essential_expense_source: EssentialExpenseSource | None
    essential_expense_derivation_flags: tuple[ExpenseDataFlag, ...]
    contractual_monthly_emi_inr: Decimal | None
    recorded_emi_expenses_inr: Decimal | None
    essential_monthly_expense_override_inr: Decimal | None
    derived_essential_monthly_expenses_inr: Decimal | None
    essential_monthly_expenses_inr: Decimal | None
    coverage_months: int
    months_to_close: int | None
    eligible_emergency_savings_inr: Decimal | None
    target_inr: Decimal | None
    gap_inr: Decimal | None
    funded_percent: Decimal | None
    actual_coverage_months: Decimal | None
    monthly_contribution_inr: Decimal | None
    surplus_inr: Decimal | None
    provisional_off_ledger_savings_inr: Decimal | None
    provisional_coverage_months: Decimal | None
    insufficient_data: tuple[EmergencyFundDataFlag, ...]
