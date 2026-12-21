from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.schemas.ledger import Category, LedgerDate, LedgerId, LedgerMoney


class AssetValuation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: LedgerId
    category: Category
    current_value_inr: LedgerMoney = Field(description="Current market value attributable to the owner.")


class ActiveLoanPrincipal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: LedgerId
    outstanding_principal_inr: LedgerMoney
    category: Category | None = None


def _unique_asset_ids(assets: tuple[AssetValuation, ...]) -> tuple[AssetValuation, ...]:
    if len({asset.id for asset in assets}) != len(assets):
        raise ValueError("Duplicate asset IDs are not allowed.")
    return assets


def _unique_loan_ids(loans: tuple[ActiveLoanPrincipal, ...]) -> tuple[ActiveLoanPrincipal, ...]:
    if len({loan.id for loan in loans}) != len(loans):
        raise ValueError("Duplicate loan IDs are not allowed.")
    return loans


AssetLedger = Annotated[tuple[AssetValuation, ...], AfterValidator(_unique_asset_ids)]
ActiveLoanLedger = Annotated[tuple[ActiveLoanPrincipal, ...], AfterValidator(_unique_loan_ids)]


class NetWorthRequest(BaseModel):
    """Current asset and active loan ledgers on an Asia/Kolkata calendar date."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    as_of_date: LedgerDate
    assets: AssetLedger
    loans: ActiveLoanLedger


class NetWorthResult(BaseModel):
    as_of_date: date
    currency: Literal["INR"] = "INR"
    input_basis: Literal["current_asset_values_and_outstanding_principal"] = "current_asset_values_and_outstanding_principal"
    assumptions: tuple[str, ...] = (
        "Asset values reflect the owner's share of current market value.",
        "Liabilities reflect outstanding principal on active loans.",
        "Goal and emergency earmarks are included through their parent assets.",
    )
    total_assets: Decimal
    total_liabilities: Decimal
    net_worth: Decimal
    asset_subtotals: dict[str, Decimal]
    liability_subtotals: dict[str, Decimal] = Field(description="Subtotals for loans with a category.")
