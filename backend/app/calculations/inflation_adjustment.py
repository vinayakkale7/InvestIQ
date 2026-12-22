from decimal import Decimal

from app.calculations.dates import act_365_fixed
from app.calculations.money import quantize_inr
from app.calculations.precision import financial_context
from app.calculations.rates import percentage_to_fraction
from app.schemas.inflation_adjustment import (
    InflationAdjustmentRequest,
    InflationAdjustmentResult,
    InflationDirectionLabel,
    InflationInputBasis,
    InflationPeriodConvention,
)


def adjust_for_inflation(request: InflationAdjustmentRequest) -> InflationAdjustmentResult:
    """Translate an INR amount between the as-of date and the specified horizon."""
    period_convention: InflationPeriodConvention
    elapsed_days = None
    if request.period_basis == "decimal_years":
        assert request.horizon_years is not None
        horizon_years = request.horizon_years
        period_convention = "Explicit decimal years"
    else:
        assert request.end_date is not None
        horizon_years = act_365_fixed(request.as_of_date, request.end_date)
        elapsed_days = (request.end_date - request.as_of_date).days
        period_convention = "ACT/365 Fixed"

    amount = request.original_amount_inr
    inflation_fraction = percentage_to_fraction(request.annual_inflation_rate_pct)
    direction_label: InflationDirectionLabel
    input_basis: InflationInputBasis
    with financial_context():
        inflation_factor = (Decimal("1") + inflation_fraction) ** horizon_years
        if request.direction == "future_nominal_cost":
            adjusted = amount * inflation_factor
            direction_label = "Future nominal cost"
            input_basis = "present_day_inr"
        else:
            adjusted = amount / inflation_factor
            direction_label = "Purchasing power in today's INR"
            input_basis = "future_nominal_inr"

    return InflationAdjustmentResult(
        as_of_date=request.as_of_date,
        end_date=request.end_date,
        elapsed_days=elapsed_days,
        original_amount_inr=amount,
        adjusted_amount_inr=quantize_inr(adjusted),
        annual_inflation_rate_pct=request.annual_inflation_rate_pct,
        annual_inflation_rate_fraction=inflation_fraction,
        horizon_years=horizon_years,
        period_basis=request.period_basis,
        period_convention=period_convention,
        inflation_factor=inflation_factor,
        direction=request.direction,
        direction_label=direction_label,
        input_basis=input_basis,
    )
