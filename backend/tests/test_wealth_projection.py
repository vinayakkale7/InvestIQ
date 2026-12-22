import json
from datetime import date
from decimal import ROUND_DOWN, Decimal, FloatOperation, localcontext

import pytest
from pydantic import ValidationError

from app.calculations.loan import analyze_loan
from app.calculations.precision import financial_context
from app.calculations.wealth_projection import _net_worth_values, project_wealth
from app.schemas.emergency_fund import AssetEarmark, validate_asset_earmarks
from app.schemas.loan import LoanRequest
from app.schemas.wealth_projection import WealthProjectionRequest

AS_OF_DATE = "2026-12-31"
BASE_INPUTS = {
    "as_of_date": AS_OF_DATE,
    "assets": [],
    "loans": [],
    "horizon_months": 12,
    "monthly_contribution_inr": "0",
    "annual_inflation_rate_pct": "0",
}


def asset(id, value, category="Stocks"):
    return {"id": id, "current_value_inr": value, "category": category}


def allocation(category, share="100"):
    return {"category": category, "share_pct": share}


def loan(id=1, principal="100000", rate="12", tenure=12, convention="nominal", entered_emi=None):
    return {
        "id": id, "outstanding_principal_inr": principal, "annual_interest_rate_pct": rate,
        "remaining_tenure_months": tenure, "annual_rate_convention": convention, "entered_emi_inr": entered_emi,
    }


def projection_request(**fields):
    return WealthProjectionRequest.model_validate({**BASE_INPUTS, **fields})


def project(**fields):
    return project_wealth(projection_request(**fields))


def test_first_specification_example_projects_equity_and_deflates_the_unrounded_total():
    result = project(
        assets=[asset(1, "10000")], monthly_contribution_inr="1000", contribution_allocations=[allocation("Stocks")],
        growth_assumptions={"equity_growth_pct": "12"}, annual_inflation_rate_pct="6", chart_interval_months=12,
    )
    final = result.final_projection

    assert result.currency == "INR"
    assert result.timezone == "Asia/Kolkata"
    assert result.as_of_date == date(2026, 12, 31)
    assert result.end_date == date(2027, 12, 31)
    assert final.years_elapsed == Decimal("1")
    assert result.opening_asset_balances_inr == {"Stocks": Decimal("10000.00")}
    assert result.opening_liabilities_inr == Decimal("0.00")
    assert result.category_assumptions["Stocks"].monthly_growth_fraction == Decimal("0.01")
    assert result.monthly_contribution_inr == Decimal("1000.00")
    assert final.cumulative_contributions_inr == Decimal("12000.00")
    assert final.invested_balance_inr == Decimal("22000.00")
    assert final.investment_gain_inr == Decimal("1950.75")
    assert final.asset_values_by_category_inr == {"Stocks": Decimal("23950.75")}
    assert final.projected_total_assets_inr == final.nominal_net_worth_inr == Decimal("23950.75")
    assert final.real_net_worth_in_today_inr == Decimal("22595.05")
    assert result.nominal_series_label == "Nominal net worth in INR"
    assert result.real_series_label == "Net worth in today's INR"
    assert "Illustrative" in result.scenario_label
    assert result.insufficient_data == ()


def test_second_specification_example_uses_a_fixed_liability_only_as_a_valuation_control():
    with financial_context():
        nominal, real = _net_worth_values(Decimal("100000"), Decimal("20000"), Decimal("0.05"), Decimal("1"))

    assert nominal == Decimal("80000.00")
    assert real == Decimal("76190.48")


def test_production_projects_the_second_examples_liability_using_supplied_loan_terms():
    result = project(
        assets=[asset(1, "100000", "Bank Savings")], growth_assumptions={"cash_growth_pct": "0"},
        loans=[loan(principal="20000", rate="0", tenure=20)], annual_inflation_rate_pct="5",
    )

    assert result.opening_liabilities_inr == Decimal("20000.00")
    assert result.final_projection.projected_liabilities_inr == Decimal("8000.00")
    assert result.final_projection.nominal_net_worth_inr == Decimal("92000.00")
    assert result.final_projection.real_net_worth_in_today_inr == Decimal("87619.05")


@pytest.mark.parametrize(("category", "key"), [
    ("Stocks", "equity_growth_pct"), ("ETFs", "etf_growth_pct"), ("Mutual Funds", "mutual_fund_growth_pct"),
    ("Gold", "gold_growth_pct"), ("Bank Savings", "cash_growth_pct"), ("Savings Account", "cash_growth_pct"),
    ("Fixed Deposits", "fixed_deposit_growth_pct"), ("Liquid Fund", "liquid_fund_growth_pct"),
    ("Other Investments", "other_investments_growth_pct"), ("Residential Flat", "property_growth_pct"),
    ("House", "property_growth_pct"), ("Plot / Land", "property_growth_pct"), ("Commercial Property", "property_growth_pct"),
    ("Vehicle", "vehicle_growth_pct"), ("Other Assets", "other_assets_growth_pct"),
])
def test_canonical_categories_use_their_configured_growth_keys(category, key):
    result = project(assets=[asset(1, "100", category)], horizon_months=1, growth_assumptions={key: "12"})
    assumption = result.category_assumptions[category]

    assert assumption.assumption_key == key
    assert assumption.assumption_source == "user_supplied"
    assert assumption.compounding_convention == "nominal_annual_divided_by_12"
    assert assumption.annual_nominal_growth_pct == Decimal("12")
    assert assumption.monthly_growth_fraction == Decimal("0.01")
    assert result.final_projection.asset_values_by_category_inr == {category: Decimal("101.00")}
    assert result.insufficient_data == ()


def test_only_explicit_equity_etfs_use_the_equity_assumption():
    fields = {"assets": [asset(1, "100", "ETFs")], "horizon_months": 1}
    equity = project(**fields, growth_assumptions={"equity_growth_pct": "12", "etfs_classified_as_equity": True})
    missing = project(**fields, growth_assumptions={"equity_growth_pct": "12"})

    assert equity.category_assumptions["ETFs"].assumption_key == "equity_growth_pct"
    assert equity.final_projection.asset_values_by_category_inr["ETFs"] == Decimal("101.00")
    assert missing.category_assumptions["ETFs"].assumption_key == "etf_growth_pct"
    assert missing.final_projection.asset_values_by_category_inr["ETFs"] is None


def test_cash_and_liquid_fund_categories_stay_separate_and_contributions_are_applied_once():
    result = project(
        assets=[asset(1, "100", "Bank Savings"), asset(2, "100", " savings ACCOUNT "), asset(3, "100", "Liquid Fund")],
        horizon_months=1, monthly_contribution_inr="50",
        contribution_allocations=[allocation("Savings Account", "80"), allocation(" liquid FUND ", "20")],
        growth_assumptions={"cash_growth_pct": "0", "liquid_fund_growth_pct": "24"},
    )

    assert result.final_projection.asset_values_by_category_inr == {
        "Bank Savings": Decimal("100.00"), "Savings Account": Decimal("140.00"), "Liquid Fund": Decimal("112.00"),
    }
    assert result.category_assumptions["Savings Account"].monthly_contribution_inr == Decimal("40.00")
    assert result.category_assumptions["Liquid Fund"].monthly_contribution_inr == Decimal("10.00")
    assert result.final_projection.projected_total_assets_inr == Decimal("352.00")
    assert result.final_projection.cumulative_contributions_inr == Decimal("50.00")
    assert result.final_projection.investment_gain_inr == Decimal("2.00")


def test_allocation_assigns_residual_paisa_once_with_a_stable_tie_break():
    result = project(
        monthly_contribution_inr="0.01",
        contribution_allocations=[allocation("Stocks", "50"), allocation("Bank Savings", "50")],
        growth_assumptions={"cash_growth_pct": "0", "equity_growth_pct": "0"},
    )

    assert result.category_assumptions["Stocks"].monthly_contribution_inr == Decimal("0.00")
    assert result.category_assumptions["Bank Savings"].monthly_contribution_inr == Decimal("0.01")
    assert result.final_projection.asset_values_by_category_inr == {"Stocks": Decimal("0.00"), "Bank Savings": Decimal("0.12")}
    assert result.final_projection.cumulative_contributions_inr == Decimal("0.12")
    assert result.final_projection.investment_gain_inr == Decimal("0.00")


def test_new_contributions_post_at_month_end_and_grow_from_the_next_month():
    result = project(
        as_of_date="2028-01-30", horizon_months=3, monthly_contribution_inr="100",
        contribution_allocations=[allocation("Stocks")], growth_assumptions={"equity_growth_pct": "12"},
    )

    assert [point.projection_date for point in result.chart_points] == [
        date(2028, 1, 30), date(2028, 1, 31), date(2028, 2, 29), date(2028, 3, 31),
    ]
    assert [point.projected_total_assets_inr for point in result.chart_points] == [
        Decimal("0.00"), Decimal("100.00"), Decimal("201.00"), Decimal("303.01"),
    ]
    assert [point.cumulative_contributions_inr for point in result.chart_points] == [
        Decimal("0.00"), Decimal("100.00"), Decimal("200.00"), Decimal("300.00"),
    ]


def test_chart_points_include_opening_selected_intervals_and_the_final_month():
    result = project(
        horizon_months=5, chart_interval_months=2, assets=[asset(1, "10000")],
        growth_assumptions={"equity_growth_pct": "0"}, annual_inflation_rate_pct="12",
    )

    assert result.horizon_months == 5
    assert result.chart_interval_months == 2
    assert [point.month for point in result.chart_points] == [0, 2, 4, 5]
    assert [point.projection_date for point in result.chart_points] == [
        date(2026, 12, 31), date(2027, 2, 28), date(2027, 4, 30), date(2027, 5, 31),
    ]
    with financial_context():
        assert [point.years_elapsed for point in result.chart_points] == [
            Decimal(days) / Decimal("365") for days in (0, 59, 120, 151)
        ]
    assert [point.real_net_worth_in_today_inr for point in result.chart_points] == [
        Decimal("10000.00"), Decimal("9818.48"), Decimal("9634.27"), Decimal("9541.98"),
    ]
    assert result.final_projection == result.chart_points[-1]


@pytest.mark.parametrize(("year", "february_end", "elapsed_days", "expected_real"), [
    (2027, 28, (0, 13, 44), ("10000.00", "9959.72", "9864.31")),
    (2028, 29, (0, 14, 45), ("10000.00", "9956.63", "9861.25")),
])
def test_mid_month_start_deflates_each_month_end_from_the_actual_start(year, february_end, elapsed_days, expected_real):
    result = project(
        as_of_date=f"{year}-02-15", horizon_months=2, assets=[asset(1, "10000")],
        growth_assumptions={"equity_growth_pct": "0"}, annual_inflation_rate_pct="12",
    )

    assert [point.projection_date for point in result.chart_points] == [
        date(year, 2, 15), date(year, 2, february_end), date(year, 3, 31),
    ]
    with financial_context():
        assert [point.years_elapsed for point in result.chart_points] == [
            Decimal(days) / Decimal("365") for days in elapsed_days
        ]
    assert [point.real_net_worth_in_today_inr for point in result.chart_points] == [
        Decimal(value) for value in expected_real
    ]


def test_zero_month_horizon_returns_opening_position_without_forward_assumptions():
    result = project(
        as_of_date="2028-02-15", horizon_months=0, assets=[asset(1, "100")],
        loans=[{"id": 1, "outstanding_principal_inr": "30"}],
        monthly_contribution_inr="10", contribution_allocations=[allocation("Stocks")], annual_inflation_rate_pct="6",
    )
    final = result.final_projection

    assert final.projection_date == result.end_date == result.as_of_date == date(2028, 2, 15)
    assert len(result.chart_points) == 1
    assert final.years_elapsed == Decimal("0")
    assert final.projected_total_assets_inr == Decimal("100.00")
    assert final.projected_liabilities_inr == Decimal("30.00")
    assert final.nominal_net_worth_inr == final.real_net_worth_in_today_inr == Decimal("70.00")
    assert final.cumulative_contributions_inr == final.investment_gain_inr == Decimal("0.00")
    assert result.insufficient_data == ()


def test_empty_ledgers_zero_contribution_and_zero_inflation_project_a_known_zero():
    result = project()
    final = result.final_projection

    assert final.asset_values_by_category_inr == final.loan_balances_by_id_inr == {}
    assert final.projected_total_assets_inr == final.projected_liabilities_inr == final.nominal_net_worth_inr == Decimal("0.00")
    assert final.real_net_worth_in_today_inr == final.cumulative_contributions_inr == final.investment_gain_inr == Decimal("0.00")
    assert result.insufficient_data == ()


def test_explicit_zero_growth_keeps_constant_assets_and_negative_growth_can_reduce_them():
    result = project(
        assets=[asset(1, "100", "Other Assets"), asset(2, "100", "Vehicle")], horizon_months=1,
        growth_assumptions={"other_assets_growth_pct": "0", "vehicle_growth_pct": "-12"},
    )

    assert result.final_projection.asset_values_by_category_inr == {"Other Assets": Decimal("100.00"), "Vehicle": Decimal("99.00")}
    assert result.final_projection.investment_gain_inr == Decimal("-1.00")
    assert result.final_projection.real_net_worth_in_today_inr == Decimal("199.00")


def test_missing_growth_flags_categories_in_the_ledger_and_in_new_contributions():
    result = project(
        assets=[asset(1, "100"), asset(2, "50", "Vehicle")], growth_assumptions={"equity_growth_pct": "0"},
        monthly_contribution_inr="10", contribution_allocations=[allocation("Stocks", "50"), allocation("Liquid Fund", "50")],
    )
    final = result.final_projection

    assert {(flag.code, flag.category, flag.field) for flag in result.insufficient_data} == {
        ("assumption_missing", "Vehicle", "growth_assumptions.vehicle_growth_pct"),
        ("assumption_missing", "Liquid Fund", "growth_assumptions.liquid_fund_growth_pct"),
    }
    assert result.chart_points[0].projected_total_assets_inr == Decimal("150.00")
    assert final.asset_values_by_category_inr == {"Stocks": Decimal("160.00"), "Vehicle": None, "Liquid Fund": None}
    assert final.cumulative_contributions_inr == Decimal("120.00")
    assert final.projected_total_assets_inr is final.investment_gain_inr is None
    assert final.projected_liabilities_inr == Decimal("0.00")
    assert final.nominal_net_worth_inr is final.real_net_worth_in_today_inr is None


def test_missing_loan_terms_leave_only_the_affected_future_liabilities_unknown():
    result = project(
        assets=[asset(1, "100")], growth_assumptions={"equity_growth_pct": "0"},
        loans=[{"id": 1, "outstanding_principal_inr": "30"}, loan(2, "24", "0", 24)],
    )

    assert {(flag.code, flag.loan_id, flag.field) for flag in result.insufficient_data} == {
        ("assumption_missing", 1, "annual_interest_rate_pct"),
        ("assumption_missing", 1, "annual_rate_convention"),
        ("assumption_missing", 1, "remaining_tenure_months"),
    }
    assert result.opening_liabilities_inr == Decimal("54.00")
    assert result.chart_points[0].nominal_net_worth_inr == Decimal("46.00")
    assert result.final_projection.loan_balances_by_id_inr == {1: None, 2: Decimal("12.00")}
    assert result.final_projection.projected_liabilities_inr is None
    assert result.final_projection.nominal_net_worth_inr is None
    assert result.final_projection.projected_total_assets_inr == Decimal("100.00")


def test_a_missing_loan_ledger_differs_from_a_supplied_zero_balance():
    missing = project(loans=None)
    repaid = project(loans=[{"id": 1, "outstanding_principal_inr": "0"}])

    assert missing.insufficient_data[0].field == "loans"
    assert missing.opening_liabilities_inr is missing.final_projection.projected_liabilities_inr is None
    assert missing.final_projection.nominal_net_worth_inr is None
    assert repaid.insufficient_data == ()
    assert repaid.final_projection.loan_balances_by_id_inr == {1: Decimal("0.00")}
    assert repaid.final_projection.projected_liabilities_inr == Decimal("0.00")


def test_a_missing_opening_principal_is_reported_as_unknown_for_that_loan():
    result = project(loans=[{"id": 1}, loan(2, "24", "0", 24)])

    assert result.opening_liabilities_inr is None
    assert result.chart_points[0].loan_balances_by_id_inr == {1: None, 2: Decimal("24.00")}
    assert result.final_projection.loan_balances_by_id_inr == {1: None, 2: Decimal("12.00")}
    assert result.final_projection.projected_liabilities_inr is result.final_projection.nominal_net_worth_inr is None
    assert [(flag.code, flag.loan_id, flag.field) for flag in result.insufficient_data] == [
        ("assumption_missing", 1, "outstanding_principal_inr"),
    ]


def test_amortization_closes_at_the_final_payment_and_uses_entered_emi_for_comparison():
    result = project(
        assets=[asset(1, "100000")], growth_assumptions={"equity_growth_pct": "0"},
        monthly_contribution_inr="1000", contribution_allocations=[allocation("Stocks")],
        loans=[loan(entered_emi="1")], horizon_months=13,
    )

    assert result.loan_assumptions[0].emi_comparison.status == "insufficient"
    assert result.loan_assumptions[0].emi_comparison.entered_emi_inr == Decimal("1.00")
    assert result.loan_assumptions[0].emi_comparison.calculated_emi_inr == Decimal("8884.88")
    assert result.loan_assumptions[0].payoff_date == date(2027, 12, 31)
    assert result.chart_points[1].projected_liabilities_inr == Decimal("92115.12")
    assert result.chart_points[1].projected_total_assets_inr == Decimal("101000.00")
    assert result.chart_points[1].nominal_net_worth_inr == Decimal("8884.88")
    assert result.chart_points[11].projected_liabilities_inr == Decimal("8796.88")
    assert result.chart_points[12].projected_liabilities_inr == Decimal("0.00")
    assert result.final_projection.projected_liabilities_inr == Decimal("0.00")
    assert result.final_projection.nominal_net_worth_inr == Decimal("113000.00")


def test_effective_rate_loan_balances_follow_the_phase_3_5_calendar_schedule():
    inputs = loan(convention="effective", entered_emi="8855")
    as_of_date = "2027-01-15"
    schedule = analyze_loan(LoanRequest(as_of_date=as_of_date, **{key: value for key, value in inputs.items() if key != "id"}))
    result = project(as_of_date=as_of_date, loans=[inputs], horizon_months=3)

    assert result.loan_assumptions[0].annual_rate_convention == "effective"
    assert result.loan_assumptions[0].emi_comparison == schedule.emi_comparison
    assert [point.projection_date for point in result.chart_points[1:]] == [row.payment_date for row in schedule.schedule[:3]]
    assert [point.projected_liabilities_inr for point in result.chart_points[1:]] == [
        row.closing_principal_inr for row in schedule.schedule[:3]
    ]


def test_signed_nominal_net_worth_is_deflated_in_todays_rupees():
    result = project(
        assets=[asset(1, "100")], growth_assumptions={"equity_growth_pct": "0"},
        loans=[loan(principal="1200", rate="0", tenure=24)], annual_inflation_rate_pct="5",
    )

    assert result.final_projection.nominal_net_worth_inr == Decimal("-500.00")
    assert result.final_projection.real_net_worth_in_today_inr == Decimal("-476.19")


def test_leap_year_inflation_uses_actual_days_instead_of_months_divided_by_12():
    result = project(
        as_of_date="2027-12-31", assets=[asset(1, "10000")], growth_assumptions={"equity_growth_pct": "0"},
        annual_inflation_rate_pct="12",
    )
    final = result.final_projection

    assert result.inflation_convention == "ACT/365 Fixed"
    assert final.projection_date == date(2028, 12, 31)
    with financial_context():
        assert final.years_elapsed == Decimal("366") / Decimal("365")
    assert final.years_elapsed > Decimal("1")
    assert final.real_net_worth_in_today_inr == Decimal("8925.80")


def test_inflation_uses_the_nominal_amount_before_display_rounding():
    result = project(
        assets=[asset(1, "0.01")], growth_assumptions={"equity_growth_pct": "12"}, annual_inflation_rate_pct="-90",
    )
    final = result.final_projection

    assert final.years_elapsed == Decimal("1")
    assert final.nominal_net_worth_inr == Decimal("0.01")
    assert final.nominal_net_worth_inr / Decimal("0.1") == Decimal("0.10")
    assert final.real_net_worth_in_today_inr == Decimal("0.11")


def deposit_terms(**fields):
    return {
        "asset_id": 1, "maturity_date": "2027-03-15", "compounds_per_year": 4,
        "annual_nominal_rate_pct": "24", "compounding_dates": ["2027-03-15"],
        "maturity_treatment": "hold_nominal_proceeds", **fields,
    }


def test_fixed_deposit_contracts_credit_only_the_supplied_dates_and_hold_matured_proceeds():
    result = project(
        assets=[asset(1, "1000", "Fixed Deposits"), asset(2, "500", "Fixed Deposits")], horizon_months=4,
        fixed_deposit_terms=[deposit_terms()], growth_assumptions={"fixed_deposit_growth_pct": "0"},
        monthly_contribution_inr="100", contribution_allocations=[allocation("Fixed Deposits")],
    )

    assert [point.projected_total_assets_inr for point in result.chart_points] == [
        Decimal("1500.00"), Decimal("1600.00"), Decimal("1700.00"), Decimal("1860.00"), Decimal("1960.00"),
    ]
    assert result.category_assumptions["Fixed Deposits"].compounding_convention == "monthly_and_contract_credit_dates"
    assert result.category_assumptions["Fixed Deposits"].fixed_deposit_asset_ids == (1,)
    assert result.fixed_deposit_terms[0].maturity_treatment == "hold_nominal_proceeds"
    assert result.final_projection.cumulative_contributions_inr == Decimal("400.00")
    assert result.final_projection.investment_gain_inr == Decimal("60.00")


def test_contract_only_fixed_deposit_does_not_require_a_monthly_model_rate():
    result = project(assets=[asset(1, "1000", "Fixed Deposits")], fixed_deposit_terms=[deposit_terms()])

    assert result.category_assumptions["Fixed Deposits"].assumption_source == "fixed_deposit_terms"
    assert result.category_assumptions["Fixed Deposits"].monthly_growth_fraction is None
    assert result.final_projection.projected_total_assets_inr == Decimal("1060.00")
    assert result.insufficient_data == ()


def test_parent_asset_values_include_both_goal_and_emergency_earmarks_once():
    request = projection_request(assets=[asset(1, "50000", "Bank Savings")], growth_assumptions={"cash_growth_pct": "0"})
    validate_asset_earmarks(request.assets, (
        AssetEarmark(asset_id=1, purpose="goal", goal_id=1, amount_inr="30000"),
        AssetEarmark(asset_id=1, purpose="emergency", amount_inr="20000"),
    ))
    result = project_wealth(request)

    assert result.opening_total_assets_inr == Decimal("50000.00")
    assert result.final_projection.projected_total_assets_inr == Decimal("50000.00")


def test_large_balances_keep_paisa_under_a_low_caller_decimal_precision():
    with localcontext() as caller:
        caller.prec = 6
        caller.rounding = ROUND_DOWN
        caller.traps[FloatOperation] = True
        result = project(
            assets=[asset(1, "90071992547409.91"), asset(2, "0.02", "Bank Savings")], horizon_months=1,
            monthly_contribution_inr="0.01", contribution_allocations=[allocation("Stocks")],
            growth_assumptions={"equity_growth_pct": "12", "cash_growth_pct": "0"},
        )
        assert caller.prec == 6
        assert caller.rounding == ROUND_DOWN

    assert result.opening_total_assets_inr == Decimal("90071992547409.93")
    assert result.final_projection.projected_total_assets_inr == Decimal("90972712472884.04")
    assert result.final_projection.investment_gain_inr == Decimal("900719925474.10")
    assert result.final_projection.cumulative_contributions_inr == Decimal("0.01")


def test_the_last_supported_calendar_day_can_be_a_projection_date():
    result = project(as_of_date="9999-12-30", horizon_months=1)

    assert result.end_date == date.max


@pytest.mark.parametrize(("fields", "message"), [
    ({"horizon_months": -1}, "horizon_months"),
    ({"horizon_months": "12"}, "horizon_months"),
    ({"horizon_months": 1.0}, "horizon_months"),
    ({"horizon_months": True}, "horizon_months"),
    ({"chart_interval_months": 0}, "chart_interval_months"),
    ({"as_of_date": "9999-12-31", "horizon_months": 1}, "beyond the supported calendar"),
    ({"monthly_contribution_inr": "-0.01"}, "monthly_contribution_inr"),
    ({"monthly_contribution_inr": "10"}, "exactly 100"),
    ({"assets": [asset(1, "-0.01")]}, "current_value_inr"),
    ({"loans": [loan(principal="-1")]}, "outstanding_principal_inr"),
    ({"loans": [loan(tenure=0)]}, "Remaining tenure must be positive"),
    ({"assets": [asset(1, "10", "Unknown")]}, "Unknown asset allocation category"),
    ({"assets": [asset(1, "10"), asset(1, "20", "Gold")]}, "Duplicate asset IDs"),
    ({"loans": [loan(), loan()]}, "Duplicate loan IDs"),
    ({"contribution_allocations": [allocation("Stocks", "30"), allocation("Gold", "69.99")]}, "exactly 100"),
    ({"contribution_allocations": [allocation("Stocks", "30"), allocation("Gold", "70.01")]}, "exactly 100"),
    ({"contribution_allocations": [allocation("Other Assets", "50"), allocation("Other Physical Assets", "50")]}, "Duplicate contribution allocation categories"),
    ({"contribution_allocations": [allocation("Stocks", "-0.01")]}, "share_pct"),
    ({"contribution_allocations": [allocation("Unknown")]}, "Unknown asset allocation category"),
    ({"growth_assumptions": {"equity_growth_pct": "-100"}}, "equity_growth_pct"),
    ({"growth_assumptions": {"etf_growth_pct": "12", "etfs_classified_as_equity": True}}, "one growth assumption"),
    ({"annual_inflation_rate_pct": "-100"}, "annual_inflation_rate_pct"),
    ({"fixed_deposit_terms": [deposit_terms()]}, "reference a supplied Fixed Deposits asset"),
    ({"assets": [asset(1, "10", "Fixed Deposits")], "fixed_deposit_terms": [deposit_terms(), deposit_terms()]}, "Duplicate fixed deposit"),
    ({"assets": [asset(1, "10", "Fixed Deposits")], "fixed_deposit_terms": [deposit_terms(compounding_dates=["2027-03-16"])]}, "credit dates must increase"),
])
def test_projection_validates_ledger_and_scenario_inputs(fields, message):
    with pytest.raises(ValidationError, match=message):
        projection_request(**fields)


@pytest.mark.parametrize("raw", [1, 1.25, "NaN", "Infinity", "1.001", "1e2"])
def test_projection_money_rates_and_allocation_shares_require_decimal_strings(raw):
    with pytest.raises(ValidationError) as error:
        projection_request(
            assets=[asset(1, raw)], loans=[loan(principal=raw, rate=raw, entered_emi=raw)], monthly_contribution_inr=raw,
            annual_inflation_rate_pct=raw, growth_assumptions={"equity_growth_pct": raw},
            contribution_allocations=[allocation("Stocks", raw)],
        )

    assert {issue["loc"] for issue in error.value.errors(include_input=False)} == {
        ("assets", 0, "current_value_inr"), ("loans", 0, "outstanding_principal_inr"),
        ("loans", 0, "annual_interest_rate_pct"), ("loans", 0, "entered_emi_inr"),
        ("monthly_contribution_inr",), ("annual_inflation_rate_pct",), ("growth_assumptions", "equity_growth_pct"),
        ("contribution_allocations", 0, "share_pct"),
    }


def test_json_serializes_dates_and_exact_inr_amounts():
    request = WealthProjectionRequest.model_validate_json('''{
        "as_of_date": "2026-12-31",
        "assets": [{"id": 1, "category": "Other Physical Assets", "current_value_inr": "100.25"}],
        "loans": [],
        "horizon_months": 1,
        "monthly_contribution_inr": "0",
        "growth_assumptions": {"other_assets_growth_pct": "0"},
        "annual_inflation_rate_pct": "0"
    }''')
    payload = json.loads(project_wealth(request).model_dump_json())

    assert payload["as_of_date"] == "2026-12-31"
    assert payload["end_date"] == "2027-01-31"
    assert payload["inflation_convention"] == "ACT/365 Fixed"
    with financial_context():
        assert payload["final_projection"]["years_elapsed"] == str(Decimal("31") / Decimal("365"))
    assert payload["opening_asset_balances_inr"] == {"Other Assets": "100.25"}
    assert payload["final_projection"]["projected_liabilities_inr"] == "0.00"
    assert payload["final_projection"]["nominal_net_worth_inr"] == "100.25"
    assert payload["final_projection"]["real_net_worth_in_today_inr"] == "100.25"
