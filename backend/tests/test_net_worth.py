import json
from datetime import date
from decimal import ROUND_DOWN, Decimal, localcontext

import pytest
from pydantic import ValidationError

from app.calculations.net_worth import calculate_net_worth
from app.schemas.net_worth import NetWorthRequest

AS_OF_DATE = "2026-12-20"


def snapshot(*, assets=(), loans=()) -> NetWorthRequest:
    return NetWorthRequest.model_validate({"as_of_date": AS_OF_DATE, "assets": assets, "loans": loans})


def asset(id, value, category="Bank Savings"):
    return {"id": id, "category": category, "current_value_inr": value}


def loan(id, principal, category=None):
    return {"id": id, "category": category, "outstanding_principal_inr": principal}


def test_specification_example_with_category_breakdowns():
    result = calculate_net_worth(snapshot(
        assets=[
            asset(1, "850000"),
            asset(2, "1240000", "Mutual Funds"),
            asset(3, "675000", "Stocks"),
            asset(4, "420000", "Gold"),
            asset(5, "7850000", "Residential Flat"),
            asset(6, "1050000", "Vehicle"),
        ],
        loans=[loan(1, "3640000", "Home Loan"), loan(2, "510000", "Car Loan")],
    ))

    assert (result.total_assets, result.total_liabilities, result.net_worth) == (
        Decimal("12085000.00"), Decimal("4150000.00"), Decimal("7935000.00")
    )
    assert result.asset_subtotals == {
        "Bank Savings": Decimal("850000.00"),
        "Mutual Funds": Decimal("1240000.00"),
        "Stocks": Decimal("675000.00"),
        "Gold": Decimal("420000.00"),
        "Residential Flat": Decimal("7850000.00"),
        "Vehicle": Decimal("1050000.00"),
    }
    assert result.liability_subtotals == {"Home Loan": Decimal("3640000.00"), "Car Loan": Decimal("510000.00")}
    assert result.as_of_date == date(2026, 12, 20)
    assert result.currency == "INR"
    assert result.input_basis == "current_asset_values_and_outstanding_principal"


def test_specification_example_allows_negative_net_worth():
    result = calculate_net_worth(snapshot(assets=[asset(1, "100000")], loans=[loan(1, "150000")]))
    assert result.net_worth == Decimal("-50000.00")


def test_empty_ledgers_return_zero_and_empty_subtotals():
    result = calculate_net_worth(snapshot())
    serialized = result.model_dump(mode="json")

    assert serialized["total_assets"] == serialized["total_liabilities"] == serialized["net_worth"] == "0.00"
    assert result.asset_subtotals == result.liability_subtotals == {}


def test_aggregates_repeated_categories_and_includes_uncategorized_principal():
    result = calculate_net_worth(snapshot(
        assets=[asset(1, "25.02"), asset(2, "10.01", " Bank Savings "), asset(3, "0", "Gold")],
        loans=[loan(1, "5.02", "Car Loan"), loan(2, "10.05", "Car Loan"), loan(3, "0.03")],
    ))

    assert result.asset_subtotals == {"Bank Savings": Decimal("35.03"), "Gold": Decimal("0.00")}
    assert result.liability_subtotals == {"Car Loan": Decimal("15.07")}
    assert result.total_liabilities == Decimal("15.10")
    assert result.net_worth == Decimal("19.93")


@pytest.mark.parametrize(
    ("assets", "loans", "expected"),
    [([asset(1, "0.01")], [], "0.01"), ([], [loan(1, "0.01")], "-0.01")],
)
def test_individual_ledgers_may_be_empty(assets, loans, expected):
    assert calculate_net_worth(snapshot(assets=assets, loans=loans)).net_worth == Decimal(expected)


def test_duplicate_ids_are_reported_separately_for_each_ledger():
    with pytest.raises(ValidationError) as error:
        snapshot(assets=[asset(1, "1"), asset(1, "2", "Gold")], loans=[loan(2, "3"), loan(2, "4")])

    errors = error.value.errors(include_input=False)
    assert {issue["loc"] for issue in errors} == {("assets",), ("loans",)}
    assert all("Duplicate" in issue["msg"] for issue in errors)


@pytest.mark.parametrize("raw", ["-0.01", "0.001", "NaN", "Infinity", "90071992547409.92", 1.25, 1])
def test_both_ledgers_reject_invalid_money_before_calculation(raw):
    with pytest.raises(ValidationError) as error:
        snapshot(assets=[asset(1, raw)], loans=[loan(1, raw)])

    assert {issue["loc"] for issue in error.value.errors(include_input=False)} == {
        ("assets", 0, "current_value_inr"),
        ("loans", 0, "outstanding_principal_inr"),
    }


def test_large_amounts_preserve_paisa_during_aggregation_and_json_serialization():
    with localcontext() as context:
        context.prec = 6
        context.rounding = ROUND_DOWN
        result = calculate_net_worth(snapshot(
            assets=[asset(1, "90071992547409.91"), asset(2, "0.02")],
            loans=[loan(1, "90071992547409.91"), loan(2, "0.01")],
        ))

    assert result.total_assets == Decimal("90071992547409.93")
    assert result.total_liabilities == Decimal("90071992547409.92")
    payload = json.loads(result.model_dump_json())
    assert payload["net_worth"] == "0.01"
    assert payload["asset_subtotals"]["Bank Savings"] == "90071992547409.93"


@pytest.mark.parametrize("purpose", ["goal", "emergency"])
def test_earmarks_are_not_accepted_as_an_additional_ledger(purpose):
    ledger = {"as_of_date": AS_OF_DATE, "assets": [asset(1, "50000.00")], "loans": []}
    earmark = {"asset_id": 1, "purpose": purpose, "amount_inr": "30000.00"}

    assert calculate_net_worth(NetWorthRequest.model_validate(ledger)).total_assets == Decimal("50000.00")
    with pytest.raises(ValidationError) as error:
        NetWorthRequest.model_validate({**ledger, "earmarks": [earmark]})
    assert error.value.errors(include_input=False)[0]["loc"] == ("earmarks",)


def test_id_category_and_snapshot_date_require_valid_ledger_values():
    with pytest.raises(ValidationError) as error:
        NetWorthRequest.model_validate({
            "as_of_date": "2026-02-29",
            "assets": [asset("1", "100", " ")],
            "loans": [loan(0, "25")],
        })
    assert {issue["loc"] for issue in error.value.errors(include_input=False)} == {
        ("as_of_date",), ("assets", 0, "id"), ("assets", 0, "category"), ("loans", 0, "id")
    }
