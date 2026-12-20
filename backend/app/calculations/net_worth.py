from decimal import Decimal

from app.calculations.money import quantize_inr
from app.calculations.precision import financial_context
from app.schemas.net_worth import NetWorthRequest, NetWorthResult

_ZERO_INR = Decimal("0.00")


def calculate_net_worth(request: NetWorthRequest) -> NetWorthResult:
    """Calculate a point-in-time snapshot from validated ledger records."""
    asset_subtotals: dict[str, Decimal] = {}
    loan_subtotals: dict[str | None, Decimal] = {}

    with financial_context():
        for asset in request.assets:
            asset_subtotals[asset.category] = asset_subtotals.get(asset.category, _ZERO_INR) + asset.current_value_inr

        for loan in request.loans:
            loan_subtotals[loan.category] = (
                loan_subtotals.get(loan.category, _ZERO_INR) + loan.outstanding_principal_inr
            )

        total_assets = sum(asset_subtotals.values(), _ZERO_INR)
        total_liabilities = sum(loan_subtotals.values(), _ZERO_INR)
        net_worth = total_assets - total_liabilities

    return NetWorthResult(
        as_of_date=request.as_of_date,
        total_assets=quantize_inr(total_assets),
        total_liabilities=quantize_inr(total_liabilities),
        net_worth=quantize_inr(net_worth),
        asset_subtotals={category: quantize_inr(value) for category, value in asset_subtotals.items()},
        liability_subtotals={
            category: quantize_inr(value) for category, value in loan_subtotals.items() if category is not None
        },
    )
