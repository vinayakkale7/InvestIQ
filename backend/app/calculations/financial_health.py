from decimal import Decimal

from app.calculations.cash_flow import analyze_cash_flow
from app.calculations.emergency_fund import resolve_essential_expenses, sum_emergency_earmarks
from app.calculations.net_worth import calculate_net_worth
from app.calculations.precision import financial_context
from app.schemas.cash_flow import CashFlowRequest, CashFlowResult
from app.schemas.financial_health import (
    FinancialHealthCoverage,
    FinancialHealthIndicator,
    FinancialHealthInputs,
    FinancialHealthObservation,
    FinancialHealthRequest,
    FinancialHealthResult,
    HealthDataFlag,
    IndicatorUnit,
)
from app.schemas.net_worth import NetWorthRequest, NetWorthResult

_ZERO_INR = Decimal("0.00")
_PERCENT_SCALE = Decimal("100")
_TRANSACTIONS = "dated_transactions"
_CONTRACTUAL_EMI = "contractual_emi_and_dated_income"
_BALANCE_SHEET = "current_asset_values_and_outstanding_principal"


def analyze_financial_health(request: FinancialHealthRequest) -> FinancialHealthResult:
    """Evaluate the available sources for one historical month and a current snapshot."""
    as_of_date = request.as_of_date.isoformat()
    cash_flow = analyze_cash_flow(CashFlowRequest(
        as_of_date=as_of_date,
        month_start=request.month_start.isoformat(),
        transactions=request.transactions or (),
    ))
    snapshot = calculate_net_worth(NetWorthRequest(
        as_of_date=as_of_date, assets=request.assets or (), loans=request.loans or (),
    ))

    with financial_context():
        return _analyze(request, cash_flow, snapshot)


def _analyze(
    request: FinancialHealthRequest,
    cash_flow: CashFlowResult,
    snapshot: NetWorthResult,
) -> FinancialHealthResult:
    expense_basis = resolve_essential_expenses(request, cash_flow)
    emi = request.contractual_monthly_emi_inr
    expense_flags: list[HealthDataFlag] = list(expense_basis.expense_flags)

    income = cash_flow.total_income if not expense_basis.transaction_flags else None
    surplus = cash_flow.net_cash_flow if not expense_flags else None
    monthly_surplus = _indicator(surplus, "INR", _TRANSACTIONS, expense_flags)
    savings_rate = _indicator(
        cash_flow.savings_rate_pct, "percent", _TRANSACTIONS, expense_flags,
        numerator=surplus, denominator=income, zero_explanation="Monthly income is zero.",
    )

    debt_flags: list[HealthDataFlag] = list(expense_basis.transaction_flags)
    if emi is None:
        debt_flags.append("missing_contractual_emi")
    debt_service_ratio = _ratio(
        emi, income, "percent", _CONTRACTUAL_EMI, debt_flags, "Monthly income is zero.",
    )

    assets = snapshot.total_assets if request.assets is not None else None
    liabilities = snapshot.total_liabilities if request.loans is not None else None
    balance_flags: list[HealthDataFlag] = []
    if assets is None:
        balance_flags.append("missing_asset_ledger")
    if liabilities is None:
        balance_flags.append("missing_loan_ledger")
    liability_to_asset_ratio = _ratio(
        liabilities, assets, "percent", _BALANCE_SHEET, balance_flags, "Total assets are zero.",
    )
    net_worth = _indicator(snapshot.net_worth, "INR", _BALANCE_SHEET, balance_flags)

    essentials = expense_basis.effective_amount_inr
    essential_source = expense_basis.source
    emergency_flags: list[HealthDataFlag] = list(expense_basis.effective_flags)
    emergency_savings = _eligible_emergency_savings(request, emergency_flags)
    emergency_fund_coverage = _ratio(
        emergency_savings, essentials, "months", f"eligible_asset_earmarks_and_{essential_source or 'missing_essentials'}",
        emergency_flags, "Essential monthly expenses are zero.",
    )

    inputs = FinancialHealthInputs(
        recorded_income_inr=cash_flow.total_income if request.transactions is not None else None,
        recorded_expenses_inr=cash_flow.total_expenses if request.transactions is not None else None,
        recorded_surplus_inr=cash_flow.net_cash_flow if request.transactions is not None else None,
        recorded_emi_expenses_inr=expense_basis.recorded_emi_expenses_inr,
        contractual_monthly_emi_inr=emi,
        essential_categories=request.essential_categories,
        derived_essential_monthly_expenses_inr=expense_basis.derived_amount_inr,
        essential_expense_derivation_flags=expense_basis.derivation_flags,
        essential_monthly_expense_override_inr=request.essential_monthly_expense_override_inr,
        essential_monthly_expenses_inr=essentials,
        essential_expense_source=essential_source,
        eligible_emergency_savings_inr=emergency_savings,
        total_assets_inr=assets,
        total_liabilities_inr=liabilities,
    )
    coverage = FinancialHealthCoverage(
        transaction_coverage=expense_basis.transaction_coverage,
        transaction_count=cash_flow.transaction_count if request.transactions is not None else None,
        asset_count=len(request.assets) if request.assets is not None else None,
        active_loan_count=len(request.loans) if request.loans is not None else None,
        earmark_count=len(request.earmarks) if request.earmarks is not None else None,
    )
    return FinancialHealthResult(
        as_of_date=request.as_of_date,
        reporting_period=cash_flow.reporting_period,
        coverage=coverage,
        inputs=inputs,
        thresholds=request.thresholds,
        insufficient_data=tuple(dict.fromkeys(expense_flags + debt_flags + emergency_flags + balance_flags)),
        monthly_surplus=monthly_surplus,
        savings_rate=savings_rate,
        debt_service_ratio=debt_service_ratio,
        emergency_fund_coverage=emergency_fund_coverage,
        liability_to_asset_ratio=liability_to_asset_ratio,
        net_worth=net_worth,
        observations=_observations(request, monthly_surplus, debt_service_ratio, emergency_fund_coverage, liability_to_asset_ratio),
    )


def _eligible_emergency_savings(request: FinancialHealthRequest, flags: list[HealthDataFlag]) -> Decimal | None:
    missing_assets = request.assets is None
    if missing_assets:
        flags.append("missing_asset_ledger")
    if request.earmarks is None:
        flags.append("missing_emergency_earmarks")
        return None
    return None if missing_assets else sum_emergency_earmarks(request.earmarks)


def _ratio(
    numerator: Decimal | None,
    denominator: Decimal | None,
    unit: IndicatorUnit,
    basis: str,
    flags: list[HealthDataFlag],
    zero_explanation: str,
) -> FinancialHealthIndicator:
    value = None
    if not flags and numerator is not None and denominator is not None and denominator > 0:
        scale = _PERCENT_SCALE if unit == "percent" else Decimal("1")
        value = numerator * scale / denominator
    return _indicator(
        value, unit, basis, flags, numerator=numerator, denominator=denominator, zero_explanation=zero_explanation,
    )


def _indicator(
    value: Decimal | None,
    unit: IndicatorUnit,
    basis: str,
    flags: list[HealthDataFlag],
    *,
    numerator: Decimal | None = None,
    denominator: Decimal | None = None,
    zero_explanation: str | None = None,
) -> FinancialHealthIndicator:
    if flags:
        status = "insufficient_data"
        value = None
    elif denominator == 0:
        status = "zero_denominator"
    else:
        status = "available"
    return FinancialHealthIndicator(
        status=status, value=value, unit=unit, input_basis=basis, numerator=numerator, denominator=denominator,
        flags=tuple(flags), explanation=zero_explanation if denominator == 0 else None,
    )


def _observations(
    request: FinancialHealthRequest,
    surplus: FinancialHealthIndicator,
    debt: FinancialHealthIndicator,
    emergency: FinancialHealthIndicator,
    leverage: FinancialHealthIndicator,
) -> tuple[FinancialHealthObservation, ...]:
    observations: list[FinancialHealthObservation] = []
    if surplus.value is not None and surplus.value < 0:
        observations.append(FinancialHealthObservation(
            code="negative_cash_flow", indicator="monthly_surplus", actual=surplus.value,
            comparison="less_than", compared_to=_ZERO_INR, unit="INR",
        ))
    if debt.numerator is not None and debt.denominator is not None and debt.numerator > debt.denominator:
        observations.append(FinancialHealthObservation(
            code="emi_exceeds_income", indicator="debt_service_ratio", actual=debt.numerator,
            comparison="greater_than", compared_to=debt.denominator, unit="INR",
        ))
    target = request.thresholds.emergency_coverage_target_months
    if target is not None and emergency.value is not None and emergency.value < target:
        observations.append(FinancialHealthObservation(
            code="emergency_coverage_below_selected_target", indicator="emergency_fund_coverage", actual=emergency.value,
            comparison="less_than", compared_to=Decimal(target), unit="months",
        ))
    threshold = request.thresholds.high_liability_to_asset_ratio_pct
    if threshold is not None and leverage.value is not None and leverage.value > threshold:
        observations.append(FinancialHealthObservation(
            code="high_liability_to_asset_ratio", indicator="liability_to_asset_ratio", actual=leverage.value,
            comparison="greater_than", compared_to=threshold, unit="percent",
        ))
    return tuple(observations)
