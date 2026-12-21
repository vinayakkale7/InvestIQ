from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.calculations.cash_flow import analyze_cash_flow
from app.calculations.money import ceil_to_paisa, quantize_inr
from app.calculations.precision import financial_context
from app.schemas.cash_flow import CashFlowRequest, CashFlowResult, is_emi_category
from app.schemas.emergency_fund import (
    AssetEarmark,
    EmergencyFundDataFlag,
    EmergencyFundRequest,
    EmergencyFundResult,
    EmergencyFundSources,
    EssentialExpenseSource,
    ExpenseDataFlag,
    TransactionCoverage,
)

_ZERO_INR = Decimal("0.00")
_PERCENT_SCALE = Decimal("100")
_PERCENT_DISPLAY_STEP = Decimal("0.01")


def analyze_emergency_fund(request: EmergencyFundRequest) -> EmergencyFundResult:
    """Calculate an emergency funding plan from a validated month and asset snapshot."""
    cash_flow = analyze_cash_flow(CashFlowRequest(
        as_of_date=request.as_of_date.isoformat(),
        month_start=request.month_start.isoformat(),
        transactions=request.transactions or (),
    ))
    expense_basis = resolve_essential_expenses(request, cash_flow)
    expenses = expense_basis.effective_amount_inr
    flags: list[EmergencyFundDataFlag] = list(expense_basis.effective_flags)
    if expenses == 0:
        flags.append("zero_essential_expenses")
    if request.assets is None:
        flags.append("missing_asset_ledger")
    if request.earmarks is None:
        flags.append("missing_emergency_earmarks")
    savings = None
    if request.assets is not None and request.earmarks is not None:
        savings = sum_emergency_earmarks(request.earmarks)

    provisional_savings = request.provisional_off_ledger_savings_inr
    target = gap = surplus = contribution = None
    funded_percent = actual_coverage = provisional_coverage = None
    with financial_context() as context:
        if expenses is not None and expenses > 0:
            if provisional_savings is not None:
                provisional_coverage = provisional_savings / expenses
            if savings is not None:
                actual_coverage = savings / expenses

            coverage_months = Decimal(request.coverage_months)
            # Keep both paisa digits and a division guard digit even for very large month counts.
            context.prec = max(context.prec, expenses.adjusted() + coverage_months.adjusted() + 5)
            target = quantize_inr(expenses * coverage_months)
            if savings is not None:
                gap = max(target - savings, _ZERO_INR)
                surplus = max(savings - target, _ZERO_INR)
                percent = min(savings * _PERCENT_SCALE / target, _PERCENT_SCALE)
                funded_percent = percent.quantize(_PERCENT_DISPLAY_STEP, rounding=ROUND_HALF_UP)
                if request.months_to_close is not None:
                    contribution = ceil_to_paisa(gap / request.months_to_close)

    return EmergencyFundResult(
        as_of_date=request.as_of_date,
        reporting_period=cash_flow.reporting_period,
        transaction_coverage=expense_basis.transaction_coverage,
        essential_categories=request.essential_categories,
        essential_expense_source=expense_basis.source,
        essential_expense_derivation_flags=expense_basis.derivation_flags,
        contractual_monthly_emi_inr=request.contractual_monthly_emi_inr,
        recorded_emi_expenses_inr=expense_basis.recorded_emi_expenses_inr,
        essential_monthly_expense_override_inr=request.essential_monthly_expense_override_inr,
        derived_essential_monthly_expenses_inr=expense_basis.derived_amount_inr,
        essential_monthly_expenses_inr=expenses,
        coverage_months=request.coverage_months,
        months_to_close=request.months_to_close,
        eligible_emergency_savings_inr=savings,
        target_inr=target,
        gap_inr=gap,
        funded_percent=funded_percent,
        actual_coverage_months=actual_coverage,
        monthly_contribution_inr=contribution,
        surplus_inr=surplus,
        provisional_off_ledger_savings_inr=provisional_savings,
        provisional_coverage_months=provisional_coverage,
        insufficient_data=tuple(flags),
    )


@dataclass(frozen=True)
class EssentialExpenseBasis:
    transaction_coverage: TransactionCoverage
    transaction_flags: tuple[ExpenseDataFlag, ...]
    expense_flags: tuple[ExpenseDataFlag, ...]
    derivation_flags: tuple[ExpenseDataFlag, ...]
    recorded_emi_expenses_inr: Decimal | None
    derived_amount_inr: Decimal | None
    effective_amount_inr: Decimal | None
    source: EssentialExpenseSource | None

    @property
    def effective_flags(self) -> tuple[ExpenseDataFlag, ...]:
        return () if self.source == "manual_override" else self.derivation_flags


def resolve_essential_expenses(request: EmergencyFundSources, cash_flow: CashFlowResult) -> EssentialExpenseBasis:
    """Qualify recorded expenses and resolve the monthly basis used for emergency coverage."""
    transaction_flags: list[ExpenseDataFlag] = []
    transaction_coverage: TransactionCoverage
    if cash_flow.reporting_period.is_partial:
        transaction_flags.append("partial_month")
    if request.transactions is None:
        transaction_flags.append("missing_transactions")
        transaction_coverage = "missing"
    elif cash_flow.reporting_period.is_partial:
        transaction_coverage = "partial_month"
    elif request.transactions_complete:
        transaction_coverage = "complete"
    else:
        transaction_flags.append("unverified_transaction_coverage")
        transaction_coverage = "unverified"

    contractual_emi = request.contractual_monthly_emi_inr
    has_contractual_emi = contractual_emi is not None and contractual_emi > 0
    categories = set(request.essential_categories)
    includes_emi = any(is_emi_category(category) for category in categories)
    recorded_emi = derived_expenses = None
    with financial_context():
        if request.transactions is not None:
            recorded_emi = sum((
                expense.total_inr for category, expense in cash_flow.expenses_by_category.items()
                if is_emi_category(category)
            ), _ZERO_INR)
            if categories:
                derived_expenses = sum((
                    expense.total_inr for category, expense in cash_flow.expenses_by_category.items()
                    if category in categories or (includes_emi and is_emi_category(category))
                ), _ZERO_INR)

    expense_flags = transaction_flags.copy()
    if has_contractual_emi and recorded_emi == 0:
        expense_flags.append("missing_recorded_emi")
    derivation_flags = expense_flags.copy()
    if not categories:
        derivation_flags.append("missing_essential_categories")
    elif not includes_emi and (has_contractual_emi or (recorded_emi is not None and recorded_emi > 0)):
        derivation_flags.append("essential_emi_not_classified")

    source: EssentialExpenseSource | None
    if request.essential_monthly_expense_override_inr is not None:
        source = "manual_override"
        effective_expenses = request.essential_monthly_expense_override_inr
    else:
        source = "categories" if categories else None
        effective_expenses = None if derivation_flags else derived_expenses
    return EssentialExpenseBasis(
        transaction_coverage=transaction_coverage,
        transaction_flags=tuple(transaction_flags),
        expense_flags=tuple(expense_flags),
        derivation_flags=tuple(derivation_flags),
        recorded_emi_expenses_inr=recorded_emi,
        derived_amount_inr=derived_expenses,
        effective_amount_inr=effective_expenses,
        source=source,
    )


def sum_emergency_earmarks(earmarks: tuple[AssetEarmark, ...]) -> Decimal:
    """Total the emergency portion of the supplied earmarks."""
    with financial_context():
        return sum((earmark.amount_inr for earmark in earmarks if earmark.purpose == "emergency"), _ZERO_INR)
