from decimal import Decimal

from app.calculations.money import quantize_inr
from app.calculations.net_worth import calculate_net_worth
from app.calculations.precision import financial_context
from app.schemas.asset_allocation import ASSET_CATEGORY_GROUPS, AssetAllocationRequest, AssetAllocationResult
from app.schemas.net_worth import NetWorthRequest

_ZERO_INR = Decimal("0.00")
_PERCENT_SCALE = Decimal("100")


def analyze_asset_allocation(request: AssetAllocationRequest) -> AssetAllocationResult:
    """Calculate allocation by category and asset group from the current asset ledger."""
    snapshot = calculate_net_worth(NetWorthRequest(
        as_of_date=request.as_of_date.isoformat(), assets=request.assets, loans=(),
    ))
    total_assets = snapshot.total_assets
    category_values = snapshot.asset_subtotals

    with financial_context():
        financial_assets = sum((
            value for category, value in category_values.items() if ASSET_CATEGORY_GROUPS[category] == "financial"
        ), _ZERO_INR)
        physical_assets = total_assets - financial_assets
        category_shares = {category: _share_percent(value, total_assets) for category, value in category_values.items()}
        financial_share = _share_percent(financial_assets, total_assets)
        physical_share = _share_percent(physical_assets, total_assets)

    return AssetAllocationResult(
        as_of_date=request.as_of_date,
        total_assets_inr=total_assets,
        category_values_inr=category_values,
        category_shares_pct=category_shares,
        financial_assets_inr=quantize_inr(financial_assets),
        financial_share_pct=financial_share,
        physical_assets_inr=quantize_inr(physical_assets),
        physical_share_pct=physical_share,
        category_classification=ASSET_CATEGORY_GROUPS,
        is_empty=total_assets == 0,
    )


def _share_percent(value: Decimal, total_assets: Decimal) -> Decimal | None:
    return value * _PERCENT_SCALE / total_assets if total_assets > 0 else None
