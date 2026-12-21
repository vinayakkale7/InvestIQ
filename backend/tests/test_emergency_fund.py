import json
from decimal import ROUND_DOWN, Decimal, localcontext

import pytest
from pydantic import ValidationError

from app.calculations.emergency_fund import analyze_emergency_fund
from app.calculations.net_worth import calculate_net_worth
from app.schemas.emergency_fund import EmergencyFundRequest
from app.schemas.net_worth import NetWorthRequest


def asset(id, value, category="Bank Savings"):
    return {"id": id, "category": category, "current_value_inr": value}


def earmark(amount, *, asset_id=1, goal_id=None):
    return {
        "asset_id": asset_id,
        "purpose": "emergency" if goal_id is None else "goal",
        "goal_id": goal_id,
        "amount_inr": amount,
    }


def transaction(id, category, amount, *, day="2026-12-10", kind="Expense", loan_id=None):
    return {
        "id": id, "transaction_date": day, "kind": kind, "category": category,
        "amount_inr": amount, "loan_id": loan_id,
    }


def fund_request(**fields):
    return EmergencyFundRequest.model_validate({
        "as_of_date": "2026-12-31", "month_start": "2026-12-01", "coverage_months": 6, **fields,
    })


def analyze(**fields):
    return analyze_emergency_fund(fund_request(**fields))


def test_first_specification_example():
    result = analyze(
        essential_monthly_expense_override_inr="30000", coverage_months=6, months_to_close=12,
        assets=[asset(1, "90000")], earmarks=[earmark("60000")],
    )

    assert result.target_inr == Decimal("180000.00")
    assert result.eligible_emergency_savings_inr == Decimal("60000.00")
    assert result.gap_inr == Decimal("120000.00")
    assert result.funded_percent == Decimal("33.33")
    assert result.actual_coverage_months == Decimal("2")
    assert result.monthly_contribution_inr == Decimal("10000.00")
    assert result.surplus_inr == Decimal("0.00")
    assert result.insufficient_data == ()


@pytest.mark.parametrize("months_to_close", [None, 12])
def test_second_specification_example_caps_funding_and_reports_surplus(months_to_close):
    result = analyze(
        essential_monthly_expense_override_inr="25000", coverage_months=3, months_to_close=months_to_close,
        assets=[asset(1, "90000")], earmarks=[earmark("90000")],
    )

    assert result.target_inr == Decimal("75000.00")
    assert result.gap_inr == Decimal("0.00")
    assert result.funded_percent == Decimal("100.00")
    assert result.actual_coverage_months == Decimal("3.6")
    assert result.surplus_inr == Decimal("15000.00")
    assert result.monthly_contribution_inr == (None if months_to_close is None else Decimal("0.00"))


@pytest.mark.parametrize(("coverage_months", "target"), [(1, "250.01"), (3, "750.03"), (12, "3000.12")])
def test_target_uses_the_selected_coverage_months(coverage_months, target):
    result = analyze(essential_monthly_expense_override_inr="250.01", coverage_months=coverage_months)

    assert result.coverage_months == coverage_months
    assert result.target_inr == Decimal(target)


@pytest.mark.parametrize(("assets", "earmarks"), [
    ([], []),
    ([asset(1, "0")], [earmark("0")]),
    ([asset(1, "90")], [earmark("10", goal_id=7)]),
])
def test_complete_ledgers_can_establish_zero_emergency_savings(assets, earmarks):
    result = analyze(
        essential_monthly_expense_override_inr="100", months_to_close=12, assets=assets, earmarks=earmarks,
    )

    assert result.eligible_emergency_savings_inr == Decimal("0.00")
    assert result.gap_inr == Decimal("600.00")
    assert result.funded_percent == Decimal("0.00")
    assert result.actual_coverage_months == Decimal("0")
    assert result.monthly_contribution_inr == Decimal("50.00")
    assert result.surplus_inr == Decimal("0.00")
    assert result.insufficient_data == ()


@pytest.mark.parametrize(("fields", "flags"), [
    ({}, ("missing_asset_ledger", "missing_emergency_earmarks")),
    ({"assets": [], "earmarks": None}, ("missing_emergency_earmarks",)),
    ({"assets": None, "earmarks": []}, ("missing_asset_ledger",)),
    ({"earmarks": [earmark("10")]}, ("missing_asset_ledger",)),
    ({"earmarks": [earmark("10", goal_id=7)]}, ("missing_asset_ledger",)),
])
def test_unknown_savings_preserve_the_target_and_leave_dependent_results_null(fields, flags):
    result = analyze(essential_monthly_expense_override_inr="100", months_to_close=12, **fields)

    assert result.target_inr == Decimal("600.00")
    assert result.eligible_emergency_savings_inr is None
    assert result.gap_inr is result.funded_percent is result.actual_coverage_months is None
    assert result.monthly_contribution_inr is result.surplus_inr is None
    assert result.insufficient_data == flags


def test_funding_period_is_optional_even_with_a_positive_gap():
    result = analyze(essential_monthly_expense_override_inr="100", assets=[], earmarks=[])

    assert result.gap_inr == Decimal("600.00")
    assert result.months_to_close is result.monthly_contribution_inr is None
    assert result.insufficient_data == ()


@pytest.mark.parametrize(("gap", "months", "payment"), [
    ("100.00", 3, "33.34"), ("100.01", 2, "50.01"), ("100.00", 4, "25.00"), ("0.01", 12, "0.01"),
])
def test_contributions_round_up_to_the_smallest_paisa_that_covers_the_gap(gap, months, payment):
    result = analyze(
        essential_monthly_expense_override_inr=gap, coverage_months=1, months_to_close=months,
        assets=[], earmarks=[],
    )

    assert result.monthly_contribution_inr == Decimal(payment)
    assert result.monthly_contribution_inr * months >= result.gap_inr
    assert (result.monthly_contribution_inr - Decimal("0.01")) * months < result.gap_inr


def test_selected_categories_use_only_dated_expenses_in_the_reporting_month():
    result = analyze(
        as_of_date="2027-01-10", essential_categories=["Rent", "Food", "Utilities", "Healthcare"],
        transactions_complete=True, assets=[], earmarks=[],
        transactions=[
            transaction(1, "Rent", "30.05", day="2026-12-01"),
            transaction(2, "Food", "10.25"),
            transaction(3, "Utilities", "4"),
            transaction(4, "Healthcare", "5.70", day="2026-12-31"),
            transaction(5, "Leisure", "11"),
            transaction(6, "Rent", "13", day="2026-11-30"),
            transaction(7, "Rent", "16", day="2027-01-01"),
            transaction(8, "Rent", "17", kind="Income"),
        ],
    )

    assert result.as_of_date.isoformat() == "2027-01-10"
    assert result.reporting_period.start_date.isoformat() == "2026-12-01"
    assert result.reporting_period.through_date.isoformat() == "2026-12-31"
    assert result.transaction_coverage == "complete"
    assert result.essential_expense_source == "categories"
    assert result.derived_essential_monthly_expenses_inr == result.essential_monthly_expenses_inr == Decimal("50.00")
    assert result.target_inr == Decimal("300.00")
    assert result.insufficient_data == ()


def test_manual_override_replaces_and_retains_the_category_derived_expenses():
    fields = {
        "transactions": [transaction(1, "Rent", "30"), transaction(2, "Food", "20")],
        "transactions_complete": True, "essential_categories": ["Rent"], "assets": [], "earmarks": [],
    }
    derived = analyze(**fields)
    override = analyze(**fields, essential_monthly_expense_override_inr="45")

    assert derived.essential_expense_source == "categories"
    assert derived.target_inr == Decimal("180.00")
    assert override.essential_expense_source == "manual_override"
    assert override.derived_essential_monthly_expenses_inr == Decimal("30.00")
    assert override.essential_monthly_expenses_inr == Decimal("45.00")
    assert override.target_inr == Decimal("270.00")


@pytest.mark.parametrize("fields", [
    {"essential_monthly_expense_override_inr": "0"},
    {"essential_categories": ["Rent"], "transactions": [], "transactions_complete": True},
    {
        "essential_monthly_expense_override_inr": "0", "essential_categories": ["Rent"],
        "transactions": [transaction(1, "Rent", "30")], "transactions_complete": True,
    },
])
def test_zero_essential_expenses_preserve_inputs_and_leave_planning_results_null(fields):
    result = analyze(
        months_to_close=12, assets=[asset(1, "100")], earmarks=[earmark("100")],
        provisional_off_ledger_savings_inr="25", **fields,
    )

    assert result.essential_monthly_expenses_inr == Decimal("0.00")
    assert result.eligible_emergency_savings_inr == Decimal("100.00")
    assert result.target_inr is result.gap_inr is result.funded_percent is None
    assert result.monthly_contribution_inr is result.actual_coverage_months is result.surplus_inr is None
    assert result.provisional_coverage_months is None
    assert result.insufficient_data == ("zero_essential_expenses",)


def test_unclassified_expenses_leave_the_essential_expense_basis_missing():
    result = analyze(transactions=[transaction(1, "Rent", "30")], transactions_complete=True, assets=[], earmarks=[])

    assert result.essential_expense_source is None
    assert result.derived_essential_monthly_expenses_inr is result.essential_monthly_expenses_inr is None
    assert result.target_inr is result.gap_inr is result.funded_percent is None
    assert result.monthly_contribution_inr is result.actual_coverage_months is result.surplus_inr is None
    assert result.insufficient_data == ("missing_essential_categories",)


@pytest.mark.parametrize(("fields", "coverage", "flag", "derived"), [
    ({}, "missing", "missing_transactions", None),
    ({"transactions": []}, "unverified", "unverified_transaction_coverage", Decimal("0.00")),
    ({
        "as_of_date": "2026-12-10", "transactions_complete": True,
        "transactions": [transaction(1, "Rent", "30"), transaction(2, "Rent", "50", day="2026-12-11")],
    }, "partial_month", "partial_month", Decimal("30.00")),
])
def test_unavailable_transaction_coverage_qualifies_the_derivation(fields, coverage, flag, derived):
    result = analyze(essential_categories=["Rent"], assets=[], earmarks=[], **fields)
    override = analyze(
        essential_monthly_expense_override_inr="65", essential_categories=["Rent"], assets=[], earmarks=[], **fields,
    )

    assert result.transaction_coverage == coverage
    assert result.derived_essential_monthly_expenses_inr == derived
    assert result.essential_monthly_expenses_inr is result.target_inr is None
    assert result.insufficient_data == (flag,)
    assert override.essential_expense_derivation_flags == (flag,)
    assert override.target_inr == Decimal("390.00")
    assert override.insufficient_data == ()


def test_selected_emi_expenses_count_once_using_recorded_amounts():
    result = analyze(
        transactions=[
            transaction(1, "Rent", "30"), transaction(2, "EMI", "20", loan_id=1), transaction(3, "emi", "5"),
        ],
        transactions_complete=True, contractual_monthly_emi_inr="40", essential_categories=["Rent", "EMI"],
        assets=[], earmarks=[],
    )

    assert result.recorded_emi_expenses_inr == Decimal("25.00")
    assert result.contractual_monthly_emi_inr == Decimal("40.00")
    assert result.derived_essential_monthly_expenses_inr == Decimal("55.00")
    assert result.target_inr == Decimal("330.00")
    assert result.insufficient_data == ()


@pytest.mark.parametrize(("transactions", "contractual_emi", "categories", "flags"), [
    ([transaction(2, "EMI", "20")], None, ["Rent"], ("essential_emi_not_classified",)),
    ([], "20", ["Rent", "EMI"], ("missing_recorded_emi",)),
    ([], "20", ["Rent"], ("missing_recorded_emi", "essential_emi_not_classified")),
])
def test_missing_or_unclassified_relevant_emi_qualifies_the_derived_expenses(transactions, contractual_emi, categories, flags):
    fields = {
        "transactions": [transaction(1, "Rent", "30"), *transactions], "transactions_complete": True,
        "contractual_monthly_emi_inr": contractual_emi, "essential_categories": categories, "assets": [], "earmarks": [],
    }
    result = analyze(**fields)
    override = analyze(**fields, essential_monthly_expense_override_inr="50")

    assert result.derived_essential_monthly_expenses_inr == Decimal("30.00")
    assert result.essential_monthly_expenses_inr is result.target_inr is None
    assert result.insufficient_data == flags
    assert override.essential_expense_derivation_flags == flags
    assert override.target_inr == Decimal("300.00")


@pytest.mark.parametrize("category", ["Bank Savings", "Savings Account", " liquid FUND "])
def test_only_emergency_portions_of_eligible_assets_contribute(category):
    request = fund_request(
        essential_monthly_expense_override_inr="25",
        assets=[asset(1, "50", category), asset(2, "75", "House")],
        earmarks=[earmark("20"), earmark("5"), earmark("25", goal_id=7), earmark("40", asset_id=2, goal_id=8)],
    )
    result = analyze_emergency_fund(request)
    balance_sheet = calculate_net_worth(NetWorthRequest(as_of_date="2026-12-31", assets=request.assets, loans=[]))

    assert result.eligible_emergency_savings_inr == Decimal("25.00")
    assert result.actual_coverage_months == Decimal("1")
    assert balance_sheet.net_worth == Decimal("125.00")


@pytest.mark.parametrize("category", ["House", "Plot / Land", "Vehicles", "Mutual Funds", "Stocks", "Fixed Deposits"])
def test_emergency_earmarks_reject_ineligible_assets(category):
    with pytest.raises(ValidationError, match="must reference Bank Savings, a Savings Account, or a Liquid Fund"):
        fund_request(assets=[asset(1, "50", category)], earmarks=[earmark("5")])


def test_provisional_savings_have_their_own_coverage_with_or_without_verified_savings():
    fields = {"essential_monthly_expense_override_inr": "20", "provisional_off_ledger_savings_inr": "40"}
    verified = analyze(**fields, assets=[asset(1, "90")], earmarks=[earmark("30")])
    provisional = analyze(**fields)

    assert verified.provisional_off_ledger_savings_inr == Decimal("40.00")
    assert verified.provisional_coverage_months == provisional.provisional_coverage_months == Decimal("2")
    assert verified.eligible_emergency_savings_inr == Decimal("30.00")
    assert verified.actual_coverage_months == Decimal("1.5")
    assert verified.gap_inr == Decimal("90.00")
    assert provisional.eligible_emergency_savings_inr is provisional.actual_coverage_months is provisional.gap_inr is None


@pytest.mark.parametrize("earmarks", [
    [earmark("51")], [earmark("30"), earmark("20.01")], [earmark("30"), earmark("20.01", goal_id=7)],
])
def test_total_reservations_cannot_exceed_parent_asset_value(earmarks):
    with pytest.raises(ValidationError, match="Combined earmarks cannot exceed"):
        fund_request(assets=[asset(1, "50")], earmarks=earmarks)


@pytest.mark.parametrize(("fields", "message"), [
    ({"assets": [asset(1, "50"), asset(1, "5")]}, "Duplicate asset IDs"),
    ({"transactions": [transaction(1, "Rent", "30")] * 2}, "transaction ID must be unique"),
    ({"assets": [asset(1, "50")], "earmarks": [earmark("5", asset_id=2)]}, "reference an asset"),
    ({"earmarks": [{**earmark("5"), "goal_id": 7}]}, "forbidden for emergency earmarks"),
    ({"earmarks": [{**earmark("5"), "purpose": "goal"}]}, "required for goal earmarks"),
    ({"earmarks": [earmark("5", goal_id=0)]}, "goal_id"),
    ({"essential_categories": ["Rent", " Rent "]}, "Essential categories must be unique"),
    ({"transactions_complete": True}, "requires a transaction ledger"),
    ({"month_start": "2026-12-02"}, "first calendar day"),
    ({"as_of_date": "2026-11-30"}, "after the as-of date"),
    ({"as_of_date": "12/31/2026"}, "YYYY-MM-DD"),
    ({"emergency_savings_inr": "100"}, "Extra inputs are not permitted"),
])
def test_invalid_ledgers_reporting_month_and_earmarks_are_rejected(fields, message):
    with pytest.raises(ValidationError, match=message):
        fund_request(**fields)


@pytest.mark.parametrize("raw", [
    "-0.01", "1.001", "1.000", "NaN", "Infinity", "-Infinity", "1e2", "12,000.00", "90071992547409.92", 1, 1.25,
])
def test_money_inputs_reuse_bounded_decimal_string_validation(raw):
    with pytest.raises(ValidationError) as error:
        fund_request(
            essential_monthly_expense_override_inr=raw, contractual_monthly_emi_inr=raw,
            provisional_off_ledger_savings_inr=raw, assets=[asset(1, raw)], earmarks=[earmark(raw)],
            transactions=[transaction(1, "Rent", raw)],
        )

    assert {issue["loc"] for issue in error.value.errors()} == {
        ("essential_monthly_expense_override_inr",), ("contractual_monthly_emi_inr",),
        ("provisional_off_ledger_savings_inr",), ("assets", 0, "current_value_inr"),
        ("earmarks", 0, "amount_inr"), ("transactions", 0, "amount_inr"),
    }


@pytest.mark.parametrize("field", ["coverage_months", "months_to_close"])
@pytest.mark.parametrize("value", [0, -1, True, 1.0, 1.5, "1", Decimal("1")])
def test_month_counts_require_strictly_positive_integers(field, value):
    with pytest.raises(ValidationError, match=field):
        fund_request(**{field: value})


def test_coverage_months_are_required():
    with pytest.raises(ValidationError, match="coverage_months"):
        EmergencyFundRequest(as_of_date="2026-12-31", month_start="2026-12-01")


def test_large_ledger_amounts_keep_paisa_under_low_caller_precision():
    with localcontext() as context:
        context.prec = 5
        context.rounding = ROUND_DOWN
        result = analyze(
            coverage_months=12, months_to_close=11,
            essential_categories=["Rent"], transactions_complete=True,
            transactions=[transaction(1, "Rent", "90071992547409.91"), transaction(2, "Rent", "0.02")],
            assets=[asset(1, "90071992547409.91"), asset(2, "0.01")],
            earmarks=[earmark("90071992547409.91"), earmark("0.01", asset_id=2)],
        )

    assert result.target_inr == Decimal("1080863910568919.16")
    assert result.eligible_emergency_savings_inr == Decimal("90071992547409.92")
    assert result.gap_inr == Decimal("990791918021509.24")
    assert result.monthly_contribution_inr == Decimal("90071992547409.94")
    assert result.funded_percent == Decimal("8.33")
    assert result.actual_coverage_months < Decimal("1")


def test_large_month_counts_preserve_a_paisa_above_an_exact_payment():
    months = 10**55
    result = analyze(
        essential_monthly_expense_override_inr="0.01", coverage_months=2 * months + 1, months_to_close=months,
        assets=[], earmarks=[],
    )

    assert result.target_inr == Decimal("2" + "0" * 53 + ".01")
    assert result.gap_inr == result.target_inr
    assert result.monthly_contribution_inr == Decimal("0.03")


def test_json_serializes_dates_amounts_percentages_coverage_and_nulls():
    request = EmergencyFundRequest.model_validate_json('''{
        "as_of_date": "2026-12-31",
        "month_start": "2026-12-01",
        "coverage_months": 6,
        "essential_monthly_expense_override_inr": "30000",
        "assets": [{"id": 1, "category": "Liquid Fund", "current_value_inr": "60000"}],
        "earmarks": [{"asset_id": 1, "purpose": "emergency", "amount_inr": "60000"}]
    }''')
    payload = json.loads(analyze_emergency_fund(request).model_dump_json())

    assert payload["as_of_date"] == "2026-12-31"
    assert payload["reporting_period"]["timezone"] == "Asia/Kolkata"
    assert payload["currency"] == "INR"
    assert payload["input_basis"] == "monthly_essential_expenses_and_asset_earmarks"
    assert payload["essential_expense_source"] == "manual_override"
    assert payload["essential_monthly_expenses_inr"] == "30000.00"
    assert payload["target_inr"] == "180000.00"
    assert payload["funded_percent"] == "33.33"
    assert payload["actual_coverage_months"] == "2"
    assert payload["monthly_contribution_inr"] is payload["provisional_coverage_months"] is None
