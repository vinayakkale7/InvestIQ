from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.ledger import LedgerDate
from app.schemas.net_worth import AssetLedger, AssetValuation

AssetGroup = Literal["financial", "physical"]

# Match the asset register, including its legacy investment category, and the approved emergency categories.
ASSET_CATEGORY_GROUPS: dict[str, AssetGroup] = {
    "Stocks": "financial",
    "Mutual Funds": "financial",
    "ETFs": "financial",
    "Gold": "financial",
    "Bank Savings": "financial",
    "Savings Account": "financial",
    "Fixed Deposits": "financial",
    "Liquid Fund": "financial",
    "Other Investments": "financial",
    "Residential Flat": "physical",
    "House": "physical",
    "Plot / Land": "physical",
    "Commercial Property": "physical",
    "Vehicle": "physical",
    "Other Assets": "physical",
}
_CATEGORY_BY_LABEL = {category.casefold(): category for category in ASSET_CATEGORY_GROUPS}
_CATEGORY_BY_LABEL["other physical assets"] = "Other Assets"


def normalize_asset_category(label: str) -> str:
    category = _CATEGORY_BY_LABEL.get(label.strip().casefold())
    if category is None:
        raise ValueError(f"Unknown asset allocation category {label!r}.")
    return category


class AssetAllocationRequest(BaseModel):
    """Current owner-attributable asset values as of an Asia/Kolkata calendar date."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    as_of_date: LedgerDate
    assets: AssetLedger

    @field_validator("assets")
    @classmethod
    def normalize_categories(cls, assets: tuple[AssetValuation, ...]) -> tuple[AssetValuation, ...]:
        normalized: list[AssetValuation] = []
        for asset in assets:
            category = normalize_asset_category(asset.category)
            if asset.category != category:
                asset = asset.model_copy(update={"category": category})
            normalized.append(asset)
        return tuple(normalized)


class AssetAllocationResult(BaseModel):
    as_of_date: date
    currency: Literal["INR"] = "INR"
    timezone: Literal["Asia/Kolkata"] = "Asia/Kolkata"
    input_basis: Literal["total_current_asset_values"] = "total_current_asset_values"
    assumptions: tuple[str, ...] = (
        "Asset values reflect the owner's share of current market value as of the snapshot date.",
        "All allocation shares use total current asset value as their denominator.",
        "Goal and emergency earmarks are included through their parent assets.",
        "Shares retain the shared Decimal precision for presentation rounding.",
    )
    total_assets_inr: Decimal
    category_values_inr: dict[str, Decimal]
    category_shares_pct: dict[str, Decimal | None]
    financial_assets_inr: Decimal
    financial_share_pct: Decimal | None
    physical_assets_inr: Decimal
    physical_share_pct: Decimal | None
    category_classification: dict[str, AssetGroup]
    is_empty: bool
