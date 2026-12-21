import json
from decimal import ROUND_DOWN, Decimal, localcontext

import pytest
from pydantic import ValidationError

from app.calculations.financial_health import analyze_financial_health
from app.schemas.financial_health import FinancialHealthRequest


def transaction(id, kind, category, amount_inr, *, day="2026-12-10", loan_id=None):
    return {
        "id": id, "transaction_date": day, "kind": kind, "category": category,
        "amount_inr": amount_inr, "loan_id": loan_id,
    }


def asset(id, value, category="Bank Savings"):
    return {"id": id, "category": category, "current_value_inr": value}


def loan(id, principal):
    return {"id": id, "outstanding_principal_inr": principal}


def earmark(amount, *, asset_id=1):
    return {"asset_id": asset_id, "purpose": "emergency", "amount_inr": amount}


def analyze(**fields):
    return analyze_financial_health(FinancialHealthRequest.model_validate({
        "month_start": "2026-12-01", "as_of_date": "2026-12-31", **fields,
    }))


def observation_codes(result):
    return [item.code for item in result.observations]


def test_first_spec_example_and_no_double_counting():
    result = analyze(
        transactions=[
            transaction(1, "Income", "Salary", "100000"),
            transaction(2, "Expense", "Household", "40000"),
            transaction(3, "Expense", "EMI", "20000", loan_id=1),
        ],
        transactions_complete=True,
        contractual_monthly_emi_inr="20000",
        essential_monthly_expense_override_inr="30000",
        assets=[asset(1, "500000")], loans=[loan(1, "100000")], earmarks=[earmark("180000")],
    )

    assert result.monthly_surplus.value == Decimal("40000.00")
    assert result.savings_rate.value == Decimal("40")
    assert result.savings_rate.numerator == Decimal("40000.00")
    assert result.savings_rate.denominator == Decimal("100000.00")
    assert result.savings_rate.unit == "percent"
    assert result.debt_service_ratio.value == Decimal("20")
    assert result.debt_service_ratio.numerator == Decimal("20000.00")
    assert result.debt_service_ratio.denominator == Decimal("100000.00")
    assert result.emergency_fund_coverage.value == Decimal("6")
    assert result.emergency_fund_coverage.numerator == Decimal("180000.00")
    assert result.emergency_fund_coverage.denominator == Decimal("30000.00")
    assert result.emergency_fund_coverage.unit == "months"
    assert result.liability_to_asset_ratio.value == Decimal("20")
    assert result.net_worth.value == Decimal("400000.00")
    assert result.inputs.recorded_expenses_inr == Decimal("60000.00")
    assert result.inputs.recorded_emi_expenses_inr == Decimal("20000.00")
    assert result.inputs.essential_expense_source == "manual_override"
    assert result.coverage.transaction_coverage == "complete"
    assert result.insufficient_data == result.observations == ()


def test_second_spec_example_deficit_negative_net_worth_and_selected_targets():
    result = analyze(
        transactions=[
            transaction(1, "Income", "Salary", "50000"),
            transaction(2, "Expense", "EMI", "25000"),
            transaction(3, "Expense", "Rent", "5000"),
            transaction(4, "Expense", "Leisure", "25000"),
        ],
        transactions_complete=True,
        contractual_monthly_emi_inr="25000", essential_categories=["Rent", "EMI"],
        assets=[asset(1, "100000")], loans=[loan(1, "150000")], earmarks=[earmark("15000")],
        thresholds={"emergency_coverage_target_months": 3, "high_liability_to_asset_ratio_pct": "125.50"},
    )

    assert result.monthly_surplus.value == Decimal("-5000.00")
    assert result.savings_rate.value == Decimal("-10")
    assert result.debt_service_ratio.value == Decimal("50")
    assert result.emergency_fund_coverage.value == Decimal("0.5")
    assert result.liability_to_asset_ratio.value == Decimal("150")
    assert result.liability_to_asset_ratio.numerator == Decimal("150000.00")
    assert result.liability_to_asset_ratio.denominator == Decimal("100000.00")
    assert result.net_worth.value == Decimal("-50000.00")
    assert result.inputs.essential_expense_source == "categories"
    assert result.inputs.derived_essential_monthly_expenses_inr == Decimal("30000.00")
    assert observation_codes(result) == [
        "negative_cash_flow", "emergency_coverage_below_selected_target", "high_liability_to_asset_ratio",
    ]
    assert result.observations[1].compared_to == Decimal("3")
    assert result.observations[2].compared_to == Decimal("125.50")


@pytest.mark.parametrize("emi", ["10", "0"])
def test_zero_income_preserves_surplus_and_has_explained_null_ratios(emi):
    result = analyze(
        transactions=[transaction(1, "Expense", "EMI", "10")],
        transactions_complete=True, contractual_monthly_emi_inr=emi,
    )

    assert result.monthly_surplus.value == Decimal("-10.00")
    for indicator in (result.savings_rate, result.debt_service_ratio):
        assert indicator.value is None
        assert indicator.status == "zero_denominator"
        assert indicator.denominator == Decimal("0.00")
        assert indicator.explanation == "Monthly income is zero."
    expected = ["negative_cash_flow", "emi_exceeds_income"] if emi == "10" else ["negative_cash_flow"]
    assert observation_codes(result) == expected


def test_zero_asset_and_essential_expense_denominators_are_explained():
    result = analyze(
        assets=[], loans=[loan(1, "10")], earmarks=[], essential_monthly_expense_override_inr="0",
        thresholds={"emergency_coverage_target_months": 3, "high_liability_to_asset_ratio_pct": "0"},
    )

    assert result.net_worth.value == Decimal("-10.00")
    assert result.liability_to_asset_ratio.value is None
    assert result.liability_to_asset_ratio.status == "zero_denominator"
    assert result.liability_to_asset_ratio.explanation == "Total assets are zero."
    assert result.emergency_fund_coverage.value is None
    assert result.emergency_fund_coverage.status == "zero_denominator"
    assert result.emergency_fund_coverage.explanation == "Essential monthly expenses are zero."
    assert not result.observations


def test_contractual_emi_is_independent_of_actual_emi_and_sums_expenses_only_once():
    result = analyze(
        transactions=[
            transaction(1, "Income", "Salary", "100"),
            transaction(2, "Expense", "emi", "30", loan_id=1),
            transaction(3, "Expense", "EMI", "20"),
            transaction(4, "Expense", "EMI", "99", day="2026-11-30"),
            transaction(5, "Income", "EMI", "40", day="2027-01-01"),
        ],
        transactions_complete=True, contractual_monthly_emi_inr="100.01", essential_categories=["EMI"],
    )

    assert result.inputs.recorded_emi_expenses_inr == Decimal("50.00")
    assert result.inputs.derived_essential_monthly_expenses_inr == Decimal("50.00")
    assert result.monthly_surplus.value == Decimal("50.00")
    assert result.debt_service_ratio.value == Decimal("100.01")
    assert observation_codes(result) == ["emi_exceeds_income"]
    assert result.observations[0].actual == Decimal("100.01")
    assert result.observations[0].compared_to == Decimal("100.00")


def test_missing_recorded_emi_flags_cash_flow_without_changing_debt_service():
    result = analyze(
        transactions=[transaction(1, "Income", "Salary", "100"), transaction(2, "Expense", "Rent", "30")],
        transactions_complete=True, contractual_monthly_emi_inr="80", essential_categories=["Rent", "EMI"],
        assets=[], earmarks=[],
    )

    assert result.inputs.recorded_expenses_inr == Decimal("30.00")
    assert result.inputs.recorded_surplus_inr == Decimal("70.00")
    for indicator in (result.monthly_surplus, result.savings_rate, result.emergency_fund_coverage):
        assert indicator.value is None
        assert indicator.status == "insufficient_data"
        assert indicator.flags == ("missing_recorded_emi",)
    assert result.debt_service_ratio.value == Decimal("80")


def test_missing_contractual_emi_is_not_inferred_from_recorded_emi_or_loan_balances():
    result = analyze(
        transactions=[transaction(1, "Income", "Salary", "100"), transaction(2, "Expense", "EMI", "30")],
        transactions_complete=True, loans=[],
    )

    assert result.monthly_surplus.value == Decimal("70.00")
    assert result.debt_service_ratio.value is None
    assert result.debt_service_ratio.numerator is None
    assert result.debt_service_ratio.denominator == Decimal("100.00")
    assert result.debt_service_ratio.flags == ("missing_contractual_emi",)


def test_missing_earmarks_differ_from_explicit_zero_emergency_savings():
    fields = {"essential_monthly_expense_override_inr": "100", "assets": [asset(1, "500")]}
    missing = analyze(**fields)
    empty = analyze(**fields, earmarks=[])

    assert missing.emergency_fund_coverage.value is None
    assert missing.emergency_fund_coverage.status == "insufficient_data"
    assert missing.emergency_fund_coverage.flags == ("missing_emergency_earmarks",)
    assert missing.emergency_fund_coverage.numerator is None
    assert empty.emergency_fund_coverage.value == Decimal("0")
    assert empty.emergency_fund_coverage.status == "available"


def test_unknown_assets_suppress_emergency_savings_and_balance_sheet_indicators():
    result = analyze(earmarks=[earmark("30")], loans=[loan(1, "25")], essential_monthly_expense_override_inr="10")

    assert result.emergency_fund_coverage.flags == ("missing_asset_ledger",)
    assert result.emergency_fund_coverage.numerator is None
    assert result.net_worth.status == "insufficient_data"
    assert result.liability_to_asset_ratio.numerator == Decimal("25.00")
    assert result.liability_to_asset_ratio.denominator is None


@pytest.mark.parametrize("earmarks", [
    pytest.param([], id="empty"),
    pytest.param([{"asset_id": 1, "purpose": "goal", "goal_id": 1, "amount_inr": "30"}], id="goal-only"),
])
def test_missing_assets_leave_emergency_savings_unknown(earmarks):
    result = analyze(earmarks=earmarks, essential_monthly_expense_override_inr="10")

    assert result.inputs.eligible_emergency_savings_inr is None
    assert result.emergency_fund_coverage.numerator is None
    assert result.emergency_fund_coverage.value is None
    assert result.emergency_fund_coverage.status == "insufficient_data"
    assert result.emergency_fund_coverage.flags == ("missing_asset_ledger",)


def test_empty_asset_and_earmark_ledgers_establish_zero_emergency_savings():
    result = analyze(assets=[], earmarks=[], essential_monthly_expense_override_inr="10")

    assert result.inputs.eligible_emergency_savings_inr == Decimal("0.00")
    assert result.emergency_fund_coverage.numerator == Decimal("0.00")
    assert result.emergency_fund_coverage.value == Decimal("0")
    assert result.emergency_fund_coverage.status == "available"
    assert result.emergency_fund_coverage.flags == ()


def test_missing_loans_do_not_invalidate_emergency_earmarks():
    result = analyze(assets=[asset(1, "50")], earmarks=[earmark("50")], essential_monthly_expense_override_inr="25")

    assert result.emergency_fund_coverage.value == Decimal("2")
    assert result.net_worth.flags == ("missing_loan_ledger",)
    assert result.liability_to_asset_ratio.numerator is None
    assert result.liability_to_asset_ratio.denominator == Decimal("50.00")


@pytest.mark.parametrize("category", ["Bank Savings", "Savings Account", " liquid FUND "])
def test_only_emergency_earmarks_contribute_to_coverage_and_parent_values_count_once(category):
    result = analyze(
        assets=[asset(1, "50", category)], loans=[], essential_monthly_expense_override_inr="25",
        earmarks=[earmark("20"), earmark("5"), {"asset_id": 1, "purpose": "goal", "goal_id": 1, "amount_inr": "25"}],
    )

    assert result.net_worth.value == Decimal("50.00")
    assert result.emergency_fund_coverage.value == Decimal("1")
    assert result.inputs.eligible_emergency_savings_inr == Decimal("25.00")


def test_manual_override_replaces_the_selected_category_value_including_a_zero_override():
    fields = {
        "transactions": [transaction(1, "Expense", "Rent", "30"), transaction(2, "Expense", "Food", "20")],
        "transactions_complete": True, "essential_categories": ["Rent"],
        "assets": [asset(1, "100")], "earmarks": [earmark("90")],
    }
    categories = analyze(**fields)
    override = analyze(**fields, essential_monthly_expense_override_inr="45")
    zero = analyze(**fields, essential_monthly_expense_override_inr="0")

    assert categories.emergency_fund_coverage.value == Decimal("3")
    assert override.inputs.derived_essential_monthly_expenses_inr == Decimal("30.00")
    assert override.inputs.essential_monthly_expenses_inr == Decimal("45.00")
    assert override.emergency_fund_coverage.value == Decimal("2")
    assert zero.inputs.essential_monthly_expenses_inr == Decimal("0.00")
    assert zero.emergency_fund_coverage.status == "zero_denominator"


def test_essential_categories_are_required_and_emi_is_never_selected_implicitly():
    fields = {
        "transactions": [transaction(1, "Expense", "Rent", "30"), transaction(2, "Expense", "EMI", "20")],
        "transactions_complete": True, "contractual_monthly_emi_inr": "20", "assets": [], "earmarks": [],
    }
    unclassified = analyze(**fields)
    without_emi = analyze(**fields, essential_categories=["Rent"])

    assert unclassified.emergency_fund_coverage.flags == ("missing_essential_categories",)
    assert unclassified.inputs.essential_expense_source is None
    assert without_emi.emergency_fund_coverage.flags == ("essential_emi_not_classified",)
    assert without_emi.inputs.derived_essential_monthly_expenses_inr == Decimal("30.00")
    assert without_emi.inputs.essential_monthly_expenses_inr is None


def test_partial_month_does_not_use_later_transactions_or_emit_monthly_observations():
    result = analyze(
        as_of_date="2026-12-10", transactions_complete=True, contractual_monthly_emi_inr="100",
        essential_categories=["EMI"], assets=[asset(1, "50")], loans=[loan(1, "80")], earmarks=[earmark("25")],
        transactions=[
            transaction(1, "Expense", "EMI", "10"),
            transaction(2, "Income", "Salary", "50", day="2026-12-11"),
        ],
    )

    assert result.coverage.transaction_coverage == "partial_month"
    assert result.coverage.transaction_count == 1
    assert result.reporting_period.is_partial
    assert result.reporting_period.through_date.isoformat() == "2026-12-10"
    assert result.inputs.recorded_surplus_inr == Decimal("-10.00")
    for indicator in (result.monthly_surplus, result.savings_rate, result.debt_service_ratio, result.emergency_fund_coverage):
        assert indicator.status == "insufficient_data"
        assert indicator.value is None
        assert "partial_month" in indicator.flags
    assert result.net_worth.value == Decimal("-30.00")
    assert result.observations == ()


def test_manual_essential_expenses_remain_usable_with_a_partial_calendar_month():
    result = analyze(
        as_of_date="2026-12-10", transactions=[], essential_monthly_expense_override_inr="10",
        assets=[asset(1, "50")], earmarks=[earmark("25")],
    )

    assert result.emergency_fund_coverage.value == Decimal("2.5")
    assert result.coverage.transaction_coverage == "partial_month"


@pytest.mark.parametrize("transactions", [[], [transaction(1, "Income", "Salary", "10")]])
def test_full_calendar_month_requires_transaction_coverage_confirmation(transactions):
    unverified = analyze(transactions=transactions, contractual_monthly_emi_inr="0")
    complete = analyze(transactions=transactions, transactions_complete=True, contractual_monthly_emi_inr="0")

    assert not unverified.reporting_period.is_partial
    assert unverified.coverage.transaction_coverage == "unverified"
    assert unverified.monthly_surplus.value is None
    assert unverified.monthly_surplus.flags == ("unverified_transaction_coverage",)
    assert complete.coverage.transaction_coverage == "complete"
    assert complete.monthly_surplus.value == Decimal("10.00" if transactions else "0.00")


def test_omitted_sources_do_not_produce_zeros_or_observations():
    result = analyze()

    assert result.coverage.transaction_coverage == "missing"
    assert result.coverage.transaction_count is None
    assert result.inputs.recorded_income_inr is None
    assert result.inputs.total_assets_inr is None
    assert result.inputs.total_liabilities_inr is None
    assert set(result.insufficient_data) == {
        "missing_transactions", "missing_contractual_emi", "missing_essential_categories",
        "missing_emergency_earmarks", "missing_asset_ledger", "missing_loan_ledger",
    }
    assert result.observations == ()


@pytest.mark.parametrize("thresholds", [None, {"emergency_coverage_target_months": 1, "high_liability_to_asset_ratio_pct": "150"}])
def test_no_implicit_thresholds_and_comparisons_are_strict(thresholds):
    fields = {"thresholds": thresholds} if thresholds is not None else {}
    result = analyze(
        assets=[asset(1, "50")], loans=[loan(1, "75")], earmarks=[earmark("25")],
        essential_monthly_expense_override_inr="25", **fields,
    )

    assert result.emergency_fund_coverage.value == Decimal("1")
    assert result.liability_to_asset_ratio.value == Decimal("150")
    assert result.observations == ()


def test_precision_and_json_serialization_with_a_low_caller_precision():
    with localcontext() as context:
        context.prec = 5
        context.rounding = ROUND_DOWN
        result = analyze(
            transactions=[
                transaction(1, "Income", "Salary", "90071992547409.91"),
                transaction(2, "Income", "Other", "0.02"),
                transaction(3, "Expense", "Rent", "90071992547409.91"),
                transaction(4, "Expense", "Rent", "0.01"),
            ],
            transactions_complete=True, contractual_monthly_emi_inr="0",
            essential_monthly_expense_override_inr="3", assets=[asset(1, "2"), asset(2, "0.01")],
            loans=[], earmarks=[earmark("2")],
        )

    payload = json.loads(result.model_dump_json())
    assert payload["as_of_date"] == "2026-12-31"
    assert payload["monthly_surplus"]["value"] == "0.01"
    assert payload["savings_rate"]["denominator"] == "90071992547409.93"
    assert Decimal(payload["savings_rate"]["value"]) > 0
    assert payload["emergency_fund_coverage"]["value"] == "0." + "6" * 49 + "7"
    assert payload["net_worth"]["value"] == "2.01"
    assert payload["net_worth"]["numerator"] is None


def test_request_accepts_json_and_missing_ratios_serialize_as_null():
    request = FinancialHealthRequest.model_validate_json('''{
        "as_of_date": "2026-12-31",
        "month_start": "2026-12-01",
        "transactions": [],
        "transactions_complete": true,
        "contractual_monthly_emi_inr": "0",
        "thresholds": {"high_liability_to_asset_ratio_pct": "50.25"}
    }''')
    payload = json.loads(analyze_financial_health(request).model_dump_json())

    assert payload["monthly_surplus"]["value"] == "0.00"
    assert payload["savings_rate"]["value"] is None
    assert payload["debt_service_ratio"]["value"] is None
    assert payload["thresholds"]["high_liability_to_asset_ratio_pct"] == "50.25"


@pytest.mark.parametrize("value", ["-0.01", "0.001", "NaN", "Infinity", "90071992547409.92", 1.25, 1])
def test_phase_3_4_money_fields_reuse_ledger_validation(value):
    with pytest.raises(ValidationError) as error:
        analyze(contractual_monthly_emi_inr=value, essential_monthly_expense_override_inr=value, earmarks=[earmark(value)])

    assert {issue["loc"] for issue in error.value.errors()} == {
        ("contractual_monthly_emi_inr",), ("essential_monthly_expense_override_inr",), ("earmarks", 0, "amount_inr"),
    }


@pytest.mark.parametrize("threshold", ["-1", "0.001", "NaN", "Infinity", "1000000000000000000000001", 1, 1.25])
def test_liability_threshold_requires_a_bounded_decimal_string(threshold):
    with pytest.raises(ValidationError, match="high_liability_to_asset_ratio_pct"):
        analyze(thresholds={"high_liability_to_asset_ratio_pct": threshold})


@pytest.mark.parametrize("target", [0, -1, True, 1.0, "1"])
def test_emergency_threshold_requires_a_positive_integer(target):
    with pytest.raises(ValidationError, match="emergency_coverage_target_months"):
        analyze(thresholds={"emergency_coverage_target_months": target})


@pytest.mark.parametrize(("fields", "error"), [
    ({"month_start": "2026-12-02"}, "first calendar day"),
    ({"as_of_date": "2026-11-30"}, "after the as-of date"),
    ({"transactions_complete": True}, "requires a transaction ledger"),
    ({"transactions_complete": "true"}, "transactions_complete"),
    ({"essential_categories": ["Rent", " Rent "]}, "must be unique"),
    ({"transactions": [transaction(1, "Income", "Salary", "10")] * 2}, "transaction ID must be unique"),
    ({"assets": [asset(1, "1"), asset(1, "2")]}, "Duplicate asset IDs"),
    ({"loans": [loan(1, "1"), loan(1, "2")]}, "Duplicate loan IDs"),
    ({"assets": [], "earmarks": [earmark("5")]}, "reference an asset"),
    ({"assets": [asset(1, "50", "Mutual Funds")], "earmarks": [earmark("5")]}, "Liquid Fund"),
    ({"assets": [asset(1, "50")], "earmarks": [earmark("51")]}, "exceed the value"),
    ({"earmarks": [{**earmark("5"), "goal_id": 1}]}, "forbidden for emergency earmarks"),
    ({"earmarks": [{**earmark("5"), "purpose": "goal"}]}, "required for goal earmarks"),
    ({"profile": {"salary": "100"}}, "Extra inputs are not permitted"),
    ({"emergency_savings_inr": "100"}, "Extra inputs are not permitted"),
    ({"thresholds": {"score": "100"}}, "Extra inputs are not permitted"),
    ({"earmarks": [{**earmark("5"), "category": "Liquid Fund"}]}, "Extra inputs are not permitted"),
])
def test_invalid_and_unsupported_request_fields(fields, error):
    with pytest.raises(ValidationError, match=error):
        analyze(**fields)


def test_goal_and_emergency_earmarks_cannot_reserve_the_same_asset_value():
    with pytest.raises(ValidationError, match="Combined earmarks cannot exceed"):
        analyze(
            assets=[asset(1, "50")],
            earmarks=[earmark("30"), {"asset_id": 1, "purpose": "goal", "goal_id": 1, "amount_inr": "20.01"}],
        )
