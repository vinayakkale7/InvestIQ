import json
from datetime import date
from decimal import ROUND_DOWN, Decimal, localcontext

import pytest
from pydantic import ValidationError

from app.calculations.goal_planning import analyze_goal
from app.calculations.net_worth import calculate_net_worth
from app.schemas.goal_planning import GoalPlanningRequest
from app.schemas.net_worth import NetWorthRequest


def asset(id, value, category="Bank Savings"):
    return {"id": id, "category": category, "current_value_inr": value}


def earmark(amount, *, asset_id=1, goal_id=1):
    return {
        "asset_id": asset_id, "goal_id": goal_id, "amount_inr": amount,
        "purpose": "goal" if goal_id is not None else "emergency",
    }


def goal_request(**fields):
    return GoalPlanningRequest.model_validate({
        "goal_id": 1, "as_of_date": "2026-12-31", "target_date": "2027-12-31",
        "present_target_cost_inr": "120000", "annual_inflation_rate_pct": "0",
        "annual_investment_return_pct": "0", "contribution_frequency": "monthly",
        "assets": [], "earmarks": [], **fields,
    })


def analyze(**fields):
    return analyze_goal(goal_request(**fields))


def test_first_specification_example_at_zero_inflation_and_return():
    result = analyze(assets=[asset(1, "24000")], earmarks=[earmark("24000")])

    assert result.target_date == date(2027, 12, 31)
    assert result.target_date_source == "exact_date"
    assert result.months_remaining == 12
    assert result.years_to_target == Decimal("1")
    assert result.savings_source == "asset_earmarks"
    assert result.present_savings_inr == Decimal("24000.00")
    assert result.future_value_of_saved_inr == Decimal("24000.00")
    assert result.future_target_inr == Decimal("120000.00")
    assert result.today_gap_inr == result.funding_gap_at_target_inr == Decimal("96000.00")
    assert result.required_monthly_contribution_inr == Decimal("8000.00")
    assert result.immediate_funding_gap_inr is None
    assert result.insufficient_data == ()


def test_second_specification_example_inflates_the_target_by_one_year():
    result = analyze(
        present_target_cost_inr="100000", annual_inflation_rate_pct="12",
        assets=[asset(1, "10000")], earmarks=[earmark("10000")],
    )

    assert result.years_to_target == Decimal("1")
    assert result.months_remaining == 12
    assert result.annual_inflation_rate_pct == Decimal("12")
    assert result.future_target_inr == Decimal("112000.00")
    assert result.future_value_of_saved_inr == Decimal("10000.00")
    assert result.today_gap_inr == Decimal("90000.00")
    assert result.funding_gap_at_target_inr == Decimal("102000.00")
    assert result.required_monthly_contribution_inr == Decimal("8500.00")


@pytest.mark.parametrize(("annual_return", "monthly_rate", "future_savings", "gap", "payment"), [
    ("12", "0.01", "102.01", "197.99", "98.51"),
    ("-12", "-0.01", "98.01", "201.99", "101.51"),
])
def test_nominal_investment_return_applies_to_savings_and_month_end_contributions(
    annual_return, monthly_rate, future_savings, gap, payment,
):
    result = analyze(
        present_target_cost_inr="300", target_date="2027-02-28", annual_investment_return_pct=annual_return,
        assets=[asset(1, "100")], earmarks=[earmark("100")],
    )

    assert result.months_remaining == 2
    assert result.monthly_investment_return_fraction == Decimal(monthly_rate)
    assert result.present_savings_inr == Decimal("100.00")
    assert result.future_value_of_saved_inr == Decimal(future_savings)
    assert result.today_gap_inr == Decimal("200.00")
    assert result.funding_gap_at_target_inr == Decimal(gap)
    assert result.required_monthly_contribution_inr == Decimal(payment)
    annuity_factor = 2 + Decimal(monthly_rate)
    assert result.required_monthly_contribution_inr * annuity_factor >= result.funding_gap_at_target_inr
    assert (result.required_monthly_contribution_inr - Decimal("0.01")) * annuity_factor < result.funding_gap_at_target_inr


@pytest.mark.parametrize(("annual_return", "target"), [("10", "241.00"), ("-10", "239.00")])
def test_exact_paisa_payment_with_a_repeating_monthly_rate(annual_return, target):
    result = analyze(present_target_cost_inr=target, target_date="2027-02-28", annual_investment_return_pct=annual_return)

    assert result.months_remaining == 2
    assert result.required_monthly_contribution_inr == Decimal("120.00")


def test_negative_inflation_and_return_above_the_lower_bound_are_allowed():
    result = analyze(
        present_target_cost_inr="100", annual_inflation_rate_pct="-99.99", annual_investment_return_pct="-99.99",
    )

    assert result.annual_inflation_rate_pct == result.annual_investment_return_pct == Decimal("-99.99")
    assert result.future_target_inr == Decimal("0.01")
    assert result.funding_gap_at_target_inr == Decimal("0.01")
    assert result.required_monthly_contribution_inr == Decimal("0.01")


def test_projected_savings_can_fund_a_goal_that_has_a_gap_today():
    result = analyze(
        present_target_cost_inr="102", target_date="2027-02-28", annual_investment_return_pct="12",
        assets=[asset(1, "100")], earmarks=[earmark("100")],
    )

    assert result.today_gap_inr == Decimal("2.00")
    assert result.future_value_of_saved_inr == Decimal("102.01")
    assert result.funding_gap_at_target_inr == result.required_monthly_contribution_inr == Decimal("0.00")


@pytest.mark.parametrize(("savings", "gap"), [("20", "80.00"), ("150", "0.00")])
def test_past_due_goal_reports_the_current_gap_with_no_future_projection(savings, gap):
    result = analyze(
        present_target_cost_inr="100", target_date="2026-12-30",
        annual_inflation_rate_pct="12", annual_investment_return_pct="10",
        assets=[asset(1, savings)], earmarks=[earmark(savings)],
    )

    assert result.is_overdue is True
    assert result.months_remaining == 0
    assert result.present_savings_inr == Decimal(savings)
    assert result.today_gap_inr == result.immediate_funding_gap_inr == Decimal(gap)
    assert result.years_to_target is result.future_target_inr is result.future_value_of_saved_inr is None
    assert result.funding_gap_at_target_inr is result.required_monthly_contribution_inr is None


def test_no_payment_dates_leaves_an_immediate_funding_gap_with_fractional_inflation():
    result = analyze(
        present_target_cost_inr="1000", target_date="2027-01-20",
        annual_inflation_rate_pct="12", annual_investment_return_pct="10",
        assets=[asset(1, "500")], earmarks=[earmark("500")],
    )

    assert result.is_overdue is False
    assert result.months_remaining == 0
    assert Decimal("0.05479") < result.years_to_target < Decimal("0.05480")
    assert result.future_target_inr == Decimal("1006.23")
    assert result.future_value_of_saved_inr == Decimal("500.00")
    assert result.today_gap_inr == Decimal("500.00")
    assert result.immediate_funding_gap_inr == result.funding_gap_at_target_inr == Decimal("506.23")
    assert result.required_monthly_contribution_inr is None


def test_fully_funded_goal_due_on_the_as_of_date_requires_zero():
    result = analyze(
        target_date="2026-12-31", present_target_cost_inr="100",
        assets=[asset(1, "100")], earmarks=[earmark("100")],
    )

    assert result.is_overdue is False
    assert result.years_to_target == result.months_remaining == 0
    assert result.immediate_funding_gap_inr == result.required_monthly_contribution_inr == Decimal("0.00")


def test_legacy_year_means_31_december_and_an_exact_date_takes_precedence():
    year_only = analyze(target_date=None, year=2027)
    dated = analyze(target_date="2027-02-12", year=2027)

    assert year_only.target_date == date(2027, 12, 31)
    assert year_only.target_date_source == "year_end"
    assert year_only.months_remaining == 12
    assert year_only.years_to_target == Decimal("1")
    assert any("31 December" in assumption for assumption in year_only.assumptions)
    assert dated.target_date == date(2027, 2, 12)
    assert dated.target_date_source == "exact_date"
    assert dated.months_remaining == 1


@pytest.mark.parametrize(("as_of_date", "target_date", "months"), [
    ("2028-01-30", "2028-01-31", 1),
    ("2028-01-31", "2028-02-28", 0),
    ("2028-01-31", "2028-02-29", 1),
    ("2028-01-31", "2028-03-30", 1),
    ("2028-01-31", "2028-03-31", 2),
    ("9999-12-30", "9999-12-31", 1),
    ("9999-12-31", "9999-12-31", 0),
])
def test_month_end_counts_exclude_the_as_of_date_and_include_the_target(as_of_date, target_date, months):
    result = analyze(as_of_date=as_of_date, target_date=target_date)

    assert result.months_remaining == months
    if months == 0:
        assert result.required_monthly_contribution_inr is None


def test_inflation_uses_actual_elapsed_days_across_a_leap_year():
    result = analyze(
        as_of_date="2027-12-31", target_date="2028-12-31", present_target_cost_inr="10000", annual_inflation_rate_pct="12",
    )

    assert result.months_remaining == 12
    assert Decimal("1.00273972602739726027397260") < result.years_to_target < Decimal("1.00273972602739726027397261")
    assert result.future_target_inr == Decimal("11203.48")


def test_earmarks_count_only_the_requested_goal_and_parent_assets_count_once():
    request = goal_request(
        goal_id=7, present_target_cost_inr="100",
        assets=[asset(1, "200"), asset(2, "20", "Stocks")],
        earmarks=[
            earmark("50", goal_id=7), earmark("25", goal_id=7), earmark("25", goal_id=8),
            earmark("100", goal_id=None), earmark("10", asset_id=2, goal_id=7),
        ],
    )
    result = analyze_goal(request)
    snapshot = calculate_net_worth(NetWorthRequest(as_of_date="2026-12-31", assets=request.assets, loans=[]))

    assert result.present_savings_inr == Decimal("85.00")
    assert result.savings_source == "asset_earmarks"
    assert result.today_gap_inr == Decimal("15.00")
    assert snapshot.net_worth == Decimal("220.00")


def test_explicit_off_ledger_amount_can_supply_a_provisional_projection():
    result = analyze(
        present_target_cost_inr="100", assets=None, earmarks=None, provisional_off_ledger_savings_inr="40",
    )

    assert result.savings_source == "provisional_off_ledger"
    assert result.provisional_off_ledger_savings_inr == result.present_savings_inr == Decimal("40.00")
    assert result.today_gap_inr == result.funding_gap_at_target_inr == Decimal("60.00")
    assert result.required_monthly_contribution_inr == Decimal("5.00")
    assert result.insufficient_data == ()


def test_off_ledger_amount_stays_out_of_the_asset_backed_projection():
    result = analyze(
        present_target_cost_inr="100", assets=[asset(1, "50")], earmarks=[earmark("30")],
        provisional_off_ledger_savings_inr="40",
    )

    assert result.savings_source == "asset_earmarks"
    assert result.present_savings_inr == result.future_value_of_saved_inr == Decimal("30.00")
    assert result.provisional_off_ledger_savings_inr == Decimal("40.00")
    assert result.funding_gap_at_target_inr == Decimal("70.00")


@pytest.mark.parametrize(("assets", "earmarks", "flags"), [
    (None, None, ("missing_asset_ledger", "missing_goal_earmarks")),
    (None, [], ("missing_asset_ledger",)),
    ([], None, ("missing_goal_earmarks",)),
    (None, [earmark("20")], ("missing_asset_ledger",)),
])
def test_unknown_savings_suppress_only_the_dependent_projections(assets, earmarks, flags):
    result = analyze(assets=assets, earmarks=earmarks)

    assert result.future_target_inr == Decimal("120000.00")
    assert result.savings_source is result.present_savings_inr is result.future_value_of_saved_inr is None
    assert result.today_gap_inr is result.funding_gap_at_target_inr is result.required_monthly_contribution_inr is None
    assert result.insufficient_data == flags


def test_an_incomplete_ledger_does_not_promote_an_off_ledger_amount():
    result = analyze(assets=None, earmarks=[], provisional_off_ledger_savings_inr="20")

    assert result.provisional_off_ledger_savings_inr == Decimal("20.00")
    assert result.present_savings_inr is result.savings_source is None
    assert result.insufficient_data == ("missing_asset_ledger",)


@pytest.mark.parametrize(("assets", "earmarks"), [([], []), ([asset(1, "50")], [earmark("20", goal_id=2)])])
def test_complete_ledgers_can_establish_zero_goal_savings(assets, earmarks):
    result = analyze(assets=assets, earmarks=earmarks)

    assert result.present_savings_inr == result.future_value_of_saved_inr == Decimal("0.00")
    assert result.savings_source == "asset_earmarks"
    assert result.required_monthly_contribution_inr == Decimal("10000.00")
    assert result.insufficient_data == ()


@pytest.mark.parametrize(("fields", "message"), [
    ({"assets": [], "earmarks": [earmark("5")]}, "reference an asset"),
    ({"assets": [asset(1, "50"), asset(1, "20")]}, "Duplicate asset IDs"),
    ({"assets": [asset(1, "50")], "earmarks": [earmark("50.01")]}, "Combined earmarks cannot exceed"),
    ({"assets": [asset(1, "50")], "earmarks": [earmark("30"), earmark("20.01", goal_id=2)]}, "Combined earmarks cannot exceed"),
    ({"assets": [asset(1, "50")], "earmarks": [earmark("30"), earmark("20.01", goal_id=None)]}, "Combined earmarks cannot exceed"),
    ({"assets": [asset(1, "50", "Stocks")], "earmarks": [earmark("5", goal_id=None)]}, "Liquid Fund"),
    ({"earmarks": [{**earmark("5"), "goal_id": None}]}, "required for goal earmarks"),
    ({"earmarks": [{**earmark("5"), "purpose": "emergency"}]}, "forbidden for emergency earmarks"),
    ({"earmarks": [earmark("5", goal_id=0)]}, "goal_id"),
    ({"saved_inr": "20"}, "Extra inputs are not permitted"),
    ({"status": "On track"}, "Extra inputs are not permitted"),
    ({"snapshot": {"remaining": 0}}, "Extra inputs are not permitted"),
])
def test_asset_link_validation_and_unsupported_inputs(fields, message):
    with pytest.raises(ValidationError, match=message):
        goal_request(**fields)


@pytest.mark.parametrize(("fields", "message"), [
    ({"target_date": None}, "A target date or legacy goal year is required"),
    ({"target_date": "2027-02-29", "year": 2027}, "target_date"),
    ({"target_date": "2027-2-28"}, "YYYY-MM-DD"),
    ({"as_of_date": "2026-12-31T00:00:00Z"}, "YYYY-MM-DD"),
    ({"target_date": None, "year": 0}, "year"),
    ({"target_date": None, "year": 10000}, "year"),
    ({"target_date": None, "year": "2027"}, "year"),
    ({"target_date": None, "year": True}, "year"),
    ({"contribution_frequency": "weekly"}, "contribution_frequency"),
])
def test_invalid_dates_years_and_contribution_frequency_are_rejected(fields, message):
    with pytest.raises(ValidationError, match=message):
        goal_request(**fields)


@pytest.mark.parametrize("goal_id", [0, -1, True, "1", 1.0])
def test_goal_ids_are_strict_positive_integers(goal_id):
    with pytest.raises(ValidationError, match="goal_id"):
        goal_request(goal_id=goal_id)


@pytest.mark.parametrize("raw", ["-0.01", "1.001", "NaN", "Infinity", "90071992547409.92", 1, 1.25])
def test_cost_and_savings_require_bounded_nonnegative_money_strings(raw):
    with pytest.raises(ValidationError) as error:
        goal_request(present_target_cost_inr=raw, provisional_off_ledger_savings_inr=raw, earmarks=[earmark(raw)])

    assert {issue["loc"] for issue in error.value.errors()} == {
        ("present_target_cost_inr",), ("provisional_off_ledger_savings_inr",), ("earmarks", 0, "amount_inr"),
    }


@pytest.mark.parametrize("raw", ["-100", "-100.01", "0.001", "NaN", "Infinity", "90071992547409.92", 1, 1.25])
def test_assumed_rates_require_bounded_percentage_strings_above_negative_100(raw):
    with pytest.raises(ValidationError) as error:
        goal_request(annual_inflation_rate_pct=raw, annual_investment_return_pct=raw)

    assert {issue["loc"] for issue in error.value.errors()} == {
        ("annual_inflation_rate_pct",), ("annual_investment_return_pct",),
    }


def test_large_decimal_amounts_keep_their_paisa_under_low_caller_precision():
    with localcontext() as context:
        context.prec = 5
        context.rounding = ROUND_DOWN
        result = analyze(
            present_target_cost_inr="90071992547409.91",
            assets=[asset(1, "90071992547409.91")], earmarks=[earmark("90071992547409.90")],
        )

    assert result.future_target_inr == Decimal("90071992547409.91")
    assert result.future_value_of_saved_inr == Decimal("90071992547409.90")
    assert result.funding_gap_at_target_inr == Decimal("0.01")
    assert result.required_monthly_contribution_inr == Decimal("0.01")


def test_payment_uses_the_unrounded_funding_gap():
    result = analyze(
        as_of_date="2026-12-30", target_date="2026-12-31", present_target_cost_inr="0.01",
        annual_inflation_rate_pct="0.01", annual_investment_return_pct="10",
    )

    assert result.months_remaining == 1
    assert result.funding_gap_at_target_inr == Decimal("0.01")
    assert result.required_monthly_contribution_inr == Decimal("0.02")


def test_negative_return_keeps_the_paisa_above_the_long_run_payment_limit():
    result = analyze(
        target_date="2176-12-31", present_target_cost_inr="100", annual_investment_return_pct="-96",
    )

    assert result.months_remaining == 1800
    assert result.required_monthly_contribution_inr == Decimal("8.01")


def test_json_reports_currency_dates_rates_and_the_effective_year_only_deadline():
    request = GoalPlanningRequest.model_validate_json('''{
        "goal_id": 7,
        "as_of_date": "2026-12-31",
        "year": 2027,
        "present_target_cost_inr": "100000",
        "annual_inflation_rate_pct": "12",
        "annual_investment_return_pct": "0",
        "contribution_frequency": "monthly",
        "provisional_off_ledger_savings_inr": "10000"
    }''')
    payload = json.loads(analyze_goal(request).model_dump_json())

    assert payload["currency"] == "INR"
    assert payload["timezone"] == "Asia/Kolkata"
    assert payload["as_of_date"] == "2026-12-31"
    assert payload["target_date"] == "2027-12-31"
    assert payload["target_date_source"] == "year_end"
    assert payload["savings_source"] == "provisional_off_ledger"
    assert payload["annual_inflation_rate_pct"] == "12"
    assert payload["present_savings_inr"] == "10000.00"
    assert payload["future_target_inr"] == "112000.00"
    assert payload["required_monthly_contribution_inr"] == "8500.00"
    assert payload["immediate_funding_gap_inr"] is None
