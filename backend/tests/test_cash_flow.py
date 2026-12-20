import json
from decimal import Decimal, localcontext

import pytest
from pydantic import ValidationError

from app.calculations.cash_flow import analyze_cash_flow, estimate_future_income
from app.schemas.cash_flow import CashFlowRequest, FutureIncomeRequest


def transaction(id, kind, category, amount_inr, *, day="2026-12-10", loan_id=None):
    return {
        "id": id,
        "transaction_date": day,
        "kind": kind,
        "category": category,
        "amount_inr": amount_inr,
        "loan_id": loan_id,
    }


def report(transactions=(), *, month_start="2026-12-01", as_of_date="2026-12-31"):
    return analyze_cash_flow(CashFlowRequest.model_validate({
        "month_start": month_start, "as_of_date": as_of_date, "transactions": transactions,
    }))


def test_spec_example_one_reports_a_surplus_and_category_shares():
    result = report([
        transaction(1, "Income", "Salary", "80000"),
        transaction(2, "Income", "Other income", "20000"),
        transaction(3, "Expense", "Household", "20000"),
        transaction(4, "Expense", "Household", "5000"),
        transaction(5, "Expense", "EMI", "15000", loan_id=1),
    ])

    assert (result.total_income, result.total_expenses, result.net_cash_flow) == (
        Decimal("100000.00"), Decimal("40000.00"), Decimal("60000.00"),
    )
    assert result.savings_rate_pct == Decimal("60")
    assert result.income_by_category == {"Salary": Decimal("80000.00"), "Other income": Decimal("20000.00")}
    assert result.expenses_by_category["Household"].total_inr == Decimal("25000.00")
    assert result.expenses_by_category["Household"].share_pct == Decimal("62.5")
    assert result.expenses_by_category["EMI"].total_inr == Decimal("15000.00")
    assert result.expenses_by_category["EMI"].share_pct == Decimal("37.5")
    assert result.transaction_count == 5
    assert result.data_completeness == "unverified"
    assert result.insufficient_data == ()


def test_spec_example_two_reports_a_deficit_and_negative_savings_rate():
    result = report([
        transaction(1, "Income", "Salary", "50000"),
        transaction(2, "Expense", "Essentials", "30000"),
        transaction(3, "Expense", "Other", "25000"),
    ])

    assert result.total_expenses == Decimal("55000.00")
    assert result.net_cash_flow == Decimal("-5000.00")
    assert result.savings_rate_pct == Decimal("-10")


def test_empty_month_means_no_records_even_if_other_months_were_supplied():
    result = report([transaction(1, "Income", "Salary", "100", day="2026-11-30")])

    assert result.total_income == result.total_expenses == result.net_cash_flow == Decimal("0.00")
    assert result.savings_rate_pct is None
    assert result.income_by_category == result.expenses_by_category == {}
    assert result.transaction_count == 0
    assert result.data_completeness == "no_records"
    assert set(result.insufficient_data) == {"no_transactions", "no_recorded_income", "no_recorded_expenses"}


def test_expense_only_month_reports_deficit_without_savings_rate():
    result = report([transaction(1, "Expense", "Rent", "25000")])

    assert result.net_cash_flow == Decimal("-25000.00")
    assert result.savings_rate_pct is None
    assert result.expenses_by_category["Rent"].share_pct == Decimal("100")
    assert result.insufficient_data == ("no_recorded_income",)


def test_income_only_month_has_no_expense_shares():
    result = report([transaction(1, "Income", "Salary", "100")])

    assert result.savings_rate_pct == Decimal("100")
    assert result.expenses_by_category == {}
    assert result.insufficient_data == ("no_recorded_expenses",)


def test_month_end_and_as_of_cutoff_are_explicit_and_inclusive():
    transactions = [
        transaction(1, "Income", "Salary", "1000", day="2028-02-01"),
        transaction(2, "Expense", "EMI", "100", day="2028-02-15"),
        transaction(3, "Expense", "Food", "50", day="2028-02-16"),
        transaction(4, "Expense", "Food", "25", day="2028-02-29"),
        transaction(5, "Expense", "Food", "15", day="2028-03-01"),
        transaction(6, "Income", "Salary", "300", day="2028-01-31"),
    ]

    partial = report(transactions, month_start="2028-02-01", as_of_date="2028-02-15")
    full = report(transactions, month_start="2028-02-01", as_of_date="2028-03-01")

    assert partial.reporting_period.model_dump(mode="json") == {
        "start_date": "2028-02-01", "end_date": "2028-02-29", "through_date": "2028-02-15",
        "is_partial": True, "timezone": "Asia/Kolkata",
    }
    assert partial.total_income == full.total_income == Decimal("1000.00")
    assert partial.total_expenses == Decimal("100.00")
    assert partial.data_completeness == "partial_month"
    assert partial.insufficient_data == ("partial_month",)
    assert full.total_expenses == Decimal("175.00")
    assert not full.reporting_period.is_partial
    assert full.data_completeness == "unverified"


def test_empty_partial_month_retains_both_signals():
    result = report(as_of_date="2026-12-01")
    assert result.data_completeness == "no_records"
    assert result.reporting_period.is_partial
    assert "partial_month" in result.insufficient_data
    assert "no_transactions" in result.insufficient_data


@pytest.mark.parametrize("kind", ["Transfer", "Refund", "income", "Unknown"])
def test_unsupported_transaction_kinds_are_rejected(kind):
    with pytest.raises(ValidationError, match="kind"):
        report([transaction(1, kind, "Other", "100")])


@pytest.mark.parametrize(("kind", "category"), [("Income", "Internal Transfer"), ("Expense", "Refunds")])
def test_explicit_transfer_or_refund_categories_cannot_be_reported_as_ordinary_cash_flow(kind, category):
    with pytest.raises(ValidationError, match="require explicit transaction handling"):
        report([transaction(1, kind, category, "100")])


@pytest.mark.parametrize("amount", ["0.00", "-0.01", "1.001", "NaN", "Infinity", "90071992547409.92", 1, 1.25])
def test_amounts_must_be_positive_decimal_strings_within_ledger_bounds(amount):
    with pytest.raises(ValidationError, match="amount_inr"):
        report([transaction(1, "Expense", "Rent", amount)])


@pytest.mark.parametrize("id", [0, -1, True, "1"])
def test_transaction_ids_are_strict_positive_integers(id):
    with pytest.raises(ValidationError, match=r"transactions\.0\.id"):
        report([transaction(id, "Income", "Salary", "100")])


@pytest.mark.parametrize(
    ("field", "value"),
    [("transaction_date", "2026-02-29"), ("transaction_date", "2026-12-10T00:00:00Z"), ("category", "   ")],
)
def test_transaction_dates_and_categories_are_validated(field, value):
    entry = transaction(1, "Income", "Salary", "100")
    with pytest.raises(ValidationError, match=field):
        report([{**entry, field: value}])


@pytest.mark.parametrize(
    ("month_start", "as_of_date", "message"),
    [
        ("2026-12", "2026-12-31", "month_start"),
        ("2026-12-02", "2026-12-31", "first calendar day"),
        ("2026-12-01", "2026-11-30", "after the as-of date"),
        ("2026-12-01", "2026-12-32", "as_of_date"),
    ],
)
def test_reporting_period_requires_a_valid_month_start_and_cutoff(month_start, as_of_date, message):
    with pytest.raises(ValidationError, match=message):
        report(month_start=month_start, as_of_date=as_of_date)


def test_duplicate_transaction_ids_are_rejected_even_outside_reporting_month():
    with pytest.raises(ValidationError, match="transaction ID must be unique"):
        report([
            transaction(1, "Expense", "Rent", "1000", day="2026-11-30"),
            transaction(1, "Income", "Salary", "1500"),
        ])


def test_the_same_transaction_cannot_link_to_two_loans():
    with pytest.raises(ValidationError, match="transaction ID must be unique"):
        report([transaction(1, "Expense", "EMI", "1000", loan_id=loan_id) for loan_id in (1, 2)])


@pytest.mark.parametrize("loan_id", [0, "1", True, [1, 2]])
def test_optional_loan_reference_is_a_single_strict_positive_integer(loan_id):
    with pytest.raises(ValidationError, match="loan_id"):
        report([transaction(1, "Expense", "EMI", "100", loan_id=loan_id)])


@pytest.mark.parametrize(("kind", "category"), [("Income", "EMI"), ("Expense", "Rent")])
def test_only_emi_expenses_can_reference_a_loan(kind, category):
    with pytest.raises(ValidationError, match="Only an EMI expense"):
        report([transaction(1, kind, category, "100", loan_id=1)])


def test_separate_payments_on_the_same_loan_and_unlinked_emi_count_once_each():
    result = report([
        transaction(1, "Expense", "EMI", "100.01", loan_id=3),
        transaction(2, "Expense", "EMI", "50.02", loan_id=3),
        transaction(3, "Expense", "EMI", "25.03"),
    ])
    assert result.transaction_count == 3
    assert result.total_expenses == result.expenses_by_category["EMI"].total_inr == Decimal("175.06")


def test_annual_bonus_appears_only_in_its_transaction_month():
    records = [
        transaction(1, "Income", "Salary", "100", day="2026-12-31"),
        transaction(2, "Income", "Bonus", "90", day="2027-01-01"),
    ]
    december = report(records)
    january = report(records, month_start="2027-01-01", as_of_date="2027-01-31")
    assert december.income_by_category == {"Salary": Decimal("100.00")}
    assert january.income_by_category == {"Bonus": Decimal("90.00")}


@pytest.mark.parametrize("extras", [{"profile": {"salary": "100"}}, {"loans": [{"emi": "50"}]}])
def test_historical_cash_flow_rejects_nontransaction_inputs(extras):
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        CashFlowRequest.model_validate({
            "month_start": "2026-12-01", "as_of_date": "2026-12-31", "transactions": [], **extras,
        })


def test_transaction_rejects_unknown_fields_including_additional_loan_links():
    with pytest.raises(ValidationError, match="loan_ids"):
        report([{**transaction(1, "Expense", "EMI", "10", loan_id=1), "loan_ids": [1, 2]}])


def test_large_inputs_keep_paisa_and_serialize_results_without_floats():
    with localcontext() as context:
        context.prec = 6
        result = report([
            transaction(1, "Income", "Salary", "90071992547409.91"),
            transaction(2, "Income", "Salary", "0.02"),
            transaction(3, "Expense", "EMI", "90071992547409.91", loan_id=1),
            transaction(4, "Expense", "EMI", "0.01", loan_id=1),
        ])

    output = json.loads(result.model_dump_json())
    assert output["total_income"] == "90071992547409.93"
    assert output["total_expenses"] == "90071992547409.92"
    assert output["net_cash_flow"] == "0.01"
    assert output["income_by_category"]["Salary"] == "90071992547409.93"
    assert output["expenses_by_category"]["EMI"]["share_pct"] == "100"
    assert isinstance(output["savings_rate_pct"], str)
    assert Decimal(output["savings_rate_pct"]) > 0
    assert output["as_of_date"] == "2026-12-31"


@pytest.mark.parametrize(("expenses", "expected_surplus"), [(None, None), ("0", "125.03"), ("130", "-4.97")])
def test_future_income_uses_only_recurring_profile_amounts(expenses, expected_surplus):
    request = FutureIncomeRequest.model_validate({
        "as_of_date": "2026-12-31",
        "profile": {"salary": "100.01", "additional": "25.02", "bonus": "1200"},
        "assumed_monthly_expenses_inr": expenses,
    })

    estimate = estimate_future_income(request)

    assert estimate.input_basis == "profile_income_estimate"
    assert estimate.estimated_recurring_monthly_income == Decimal("125.03")
    assert estimate.model_dump(mode="json")["estimated_monthly_surplus"] == expected_surplus
    assert estimate.insufficient_data == (("no_future_expense_assumption",) if expenses is None else ())
