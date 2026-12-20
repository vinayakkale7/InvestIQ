from decimal import Decimal

from app.calculations.dates import month_end
from app.calculations.money import quantize_inr
from app.calculations.precision import financial_context
from app.schemas.cash_flow import (
    CashFlowDataFlag,
    CashFlowRequest,
    CashFlowResult,
    ExpenseCategoryTotal,
    FutureIncomeRequest,
    FutureIncomeResult,
    ReportingPeriod,
)

_ZERO_INR = Decimal("0.00")
_PERCENT_SCALE = Decimal("100")


def analyze_cash_flow(request: CashFlowRequest) -> CashFlowResult:
    """Summarize recorded transactions for a single calendar month."""
    end_date = month_end(request.month_start)
    through_date = min(end_date, request.as_of_date)
    period = ReportingPeriod(
        start_date=request.month_start,
        end_date=end_date,
        through_date=through_date,
        is_partial=through_date < end_date,
    )
    income: dict[str, Decimal] = {}
    expenses: dict[str, Decimal] = {}
    transaction_count = 0

    with financial_context():
        for transaction in request.transactions:
            if period.start_date <= transaction.transaction_date <= period.through_date:
                subtotals = income if transaction.kind == "Income" else expenses
                category = transaction.category
                subtotals[category] = subtotals.get(category, _ZERO_INR) + transaction.amount_inr
                transaction_count += 1

        total_income = sum(income.values(), _ZERO_INR)
        total_expenses = sum(expenses.values(), _ZERO_INR)
        net_cash_flow = total_income - total_expenses
        savings_rate_pct = net_cash_flow * _PERCENT_SCALE / total_income if total_income > 0 else None
        # Each expense is positive, so an existing expense category implies a positive denominator.
        expenses_by_category = {
            category: ExpenseCategoryTotal(total_inr=quantize_inr(amount), share_pct=amount * _PERCENT_SCALE / total_expenses)
            for category, amount in expenses.items()
        }

    flags: list[CashFlowDataFlag] = []
    if period.is_partial:
        flags.append("partial_month")
    if transaction_count == 0:
        flags.append("no_transactions")
    if total_income == 0:
        flags.append("no_recorded_income")
    if total_expenses == 0:
        flags.append("no_recorded_expenses")

    return CashFlowResult(
        as_of_date=request.as_of_date,
        reporting_period=period,
        transaction_count=transaction_count,
        data_completeness="no_records" if transaction_count == 0 else "partial_month" if period.is_partial else "unverified",
        insufficient_data=tuple(flags),
        total_income=quantize_inr(total_income),
        total_expenses=quantize_inr(total_expenses),
        net_cash_flow=quantize_inr(net_cash_flow),
        savings_rate_pct=savings_rate_pct,
        income_by_category={category: quantize_inr(amount) for category, amount in income.items()},
        expenses_by_category=expenses_by_category,
    )


def estimate_future_income(request: FutureIncomeRequest) -> FutureIncomeResult:
    """Estimate recurring profile income and optionally compare it with assumed expenses."""
    expenses = request.assumed_monthly_expenses_inr
    with financial_context():
        income = request.profile.salary + request.profile.additional
        surplus = income - expenses if expenses is not None else None

    return FutureIncomeResult(
        as_of_date=request.as_of_date,
        insufficient_data=("no_future_expense_assumption",) if expenses is None else (),
        estimated_recurring_monthly_income=quantize_inr(income),
        assumed_monthly_expenses_inr=expenses,
        estimated_monthly_surplus=quantize_inr(surplus) if surplus is not None else None,
    )
