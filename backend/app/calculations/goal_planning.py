from datetime import date
from decimal import MAX_EMAX, ROUND_CEILING, Decimal

from app.calculations.dates import act_365_fixed, month_ends_after
from app.calculations.money import ceil_to_paisa, quantize_inr
from app.calculations.precision import financial_context
from app.calculations.rates import nominal_annual_to_monthly, percentage_to_fraction
from app.schemas.goal_planning import (
    GoalPlanningDataFlag,
    GoalPlanningRequest,
    GoalPlanningResult,
    GoalSavingsSource,
    TargetDateSource,
)

_ZERO_INR = Decimal("0.00")
_MONTHS_PER_YEAR = Decimal("12")


def analyze_goal(request: GoalPlanningRequest) -> GoalPlanningResult:
    """Project a goal's cost, earmarked savings, and required monthly funding."""
    target_date_source: TargetDateSource
    if request.target_date is not None:
        target_date = request.target_date
        target_date_source = "exact_date"
    else:
        assert request.year is not None
        target_date = date(request.year, 12, 31)
        target_date_source = "year_end"

    is_overdue = target_date < request.as_of_date
    months_remaining = len(month_ends_after(request.as_of_date, target_date))
    years_to_target = None if is_overdue else act_365_fixed(request.as_of_date, target_date)
    inflation = percentage_to_fraction(request.annual_inflation_rate_pct)
    annual_return = percentage_to_fraction(request.annual_investment_return_pct)
    monthly_return = nominal_annual_to_monthly(annual_return)
    present_cost = request.present_target_cost_inr

    with financial_context():
        savings, savings_source, flags = _goal_savings(request)
        today_gap = max(present_cost - savings, _ZERO_INR) if savings is not None else None
        future_target = future_savings = future_gap = contribution = None
        immediate_gap = today_gap if is_overdue else None
        if years_to_target is not None:
            future_target = present_cost * (1 + inflation) ** years_to_target
            if savings is not None:
                future_savings, future_gap, contribution = _project_funding(
                    future_target, savings, annual_return, months_remaining,
                )
                if months_remaining == 0:
                    immediate_gap = future_gap

    return GoalPlanningResult(
        goal_id=request.goal_id,
        as_of_date=request.as_of_date,
        target_date=target_date,
        target_date_source=target_date_source,
        is_overdue=is_overdue,
        annual_inflation_rate_pct=request.annual_inflation_rate_pct,
        annual_investment_return_pct=request.annual_investment_return_pct,
        monthly_investment_return_fraction=monthly_return,
        contribution_frequency=request.contribution_frequency,
        months_remaining=months_remaining,
        years_to_target=years_to_target,
        present_target_cost_inr=present_cost,
        savings_source=savings_source,
        present_savings_inr=savings,
        provisional_off_ledger_savings_inr=request.provisional_off_ledger_savings_inr,
        today_gap_inr=today_gap,
        future_target_inr=quantize_inr(future_target) if future_target is not None else None,
        future_value_of_saved_inr=quantize_inr(future_savings) if future_savings is not None else None,
        funding_gap_at_target_inr=quantize_inr(future_gap) if future_gap is not None else None,
        required_monthly_contribution_inr=contribution,
        immediate_funding_gap_inr=quantize_inr(immediate_gap) if immediate_gap is not None else None,
        insufficient_data=flags,
    )


def _goal_savings(
    request: GoalPlanningRequest,
) -> tuple[Decimal | None, GoalSavingsSource | None, tuple[GoalPlanningDataFlag, ...]]:
    if request.assets is not None and request.earmarks is not None:
        savings = sum((
            earmark.amount_inr for earmark in request.earmarks
            if earmark.purpose == "goal" and earmark.goal_id == request.goal_id
        ), _ZERO_INR)
        return savings, "asset_earmarks", ()
    if request.assets is None and request.earmarks is None and request.provisional_off_ledger_savings_inr is not None:
        return request.provisional_off_ledger_savings_inr, "provisional_off_ledger", ()

    flags: list[GoalPlanningDataFlag] = []
    if request.assets is None:
        flags.append("missing_asset_ledger")
    if request.earmarks is None:
        flags.append("missing_goal_earmarks")
    return None, None, tuple(flags)


def _project_funding(
    target: Decimal, savings: Decimal, annual_return: Decimal, months: int,
) -> tuple[Decimal, Decimal, Decimal | None]:
    if months == 0 or annual_return == 0:
        gap = max(target - savings, _ZERO_INR)
        if gap == 0:
            contribution = _ZERO_INR
        elif months == 0:
            contribution = None
        else:
            contribution = _ceil_payment(gap, Decimal(months))
        return savings, gap, contribution

    with financial_context() as context:
        # (1 + q)^m = ((12 + R)^m) / (12^m). Keep the nominal base exact so that
        # a payment already at an exact paisa does not gain a paisa from a rounded q.
        growth_base = _MONTHS_PER_YEAR + annual_return
        digits_per_period = max(2, len(growth_base.as_tuple().digits))
        context.prec += digits_per_period * months + abs(target.as_tuple().exponent)
        context.Emax = MAX_EMAX
        growth = growth_base ** months
        scale = _MONTHS_PER_YEAR ** months
        scaled_savings = savings * growth
        scaled_gap = max(target * scale - scaled_savings, _ZERO_INR)

        # The common scale cancels from gap × q / ((1 + q)^m − 1).
        payment = _ceil_payment(scaled_gap * annual_return, _MONTHS_PER_YEAR * (growth - scale))
        return scaled_savings / scale, scaled_gap / scale, payment


def _ceil_payment(numerator: Decimal, denominator: Decimal) -> Decimal:
    with financial_context() as context:
        # Retain both paisa digits and keep any division rounding in the direction of the ceiling.
        context.prec = max(context.prec, numerator.adjusted() - denominator.adjusted() + 4)
        context.Emax = MAX_EMAX
        context.rounding = ROUND_CEILING
        return ceil_to_paisa(numerator / denominator)
