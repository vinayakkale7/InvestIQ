import json
from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, localcontext

import pytest
from pydantic import ValidationError

from app.calculations.asset_allocation import analyze_asset_allocation
from app.schemas.asset_allocation import AssetAllocationRequest
from app.schemas.emergency_fund import AssetEarmark, validate_asset_earmarks
from app.schemas.net_worth import AssetValuation

AS_OF_DATE = "2026-12-20"


def asset(id, value, category="Bank Savings"):
    return {"id": id, "category": category, "current_value_inr": value}


def allocation_request(assets=(), **fields):
    return AssetAllocationRequest.model_validate({"as_of_date": AS_OF_DATE, "assets": assets, **fields})


def analyze(assets=()):
    return analyze_asset_allocation(allocation_request(assets))


def test_first_specification_example_counts_stocks_and_gold_as_financial_assets():
    result = analyze([asset(1, "80000", "Stocks"), asset(2, "20000", "Gold")])

    assert result.as_of_date == date(2026, 12, 20)
    assert result.currency == "INR"
    assert result.total_assets_inr == Decimal("100000.00")
    assert result.category_values_inr == {"Stocks": Decimal("80000.00"), "Gold": Decimal("20000.00")}
    assert result.category_shares_pct == {"Stocks": Decimal("80"), "Gold": Decimal("20")}
    assert result.financial_assets_inr == Decimal("100000.00")
    assert result.financial_share_pct == Decimal("100")
    assert result.physical_assets_inr == Decimal("0.00")
    assert result.physical_share_pct == Decimal("0")
    assert result.is_empty is False


@pytest.mark.parametrize("purpose", ["goal", "emergency"])
def test_second_specification_example_counts_the_parent_asset_once(purpose):
    request = allocation_request([asset(1, "50000"), asset(2, "150000", "Residential Flat")])
    earmark = AssetEarmark(
        asset_id=1, purpose=purpose, goal_id=7 if purpose == "goal" else None, amount_inr="30000",
    )
    validate_asset_earmarks(request.assets, (earmark,))
    result = analyze_asset_allocation(request)

    assert result.total_assets_inr == Decimal("200000.00")
    assert result.category_values_inr == {"Bank Savings": Decimal("50000.00"), "Residential Flat": Decimal("150000.00")}
    assert result.category_shares_pct == {"Bank Savings": Decimal("25"), "Residential Flat": Decimal("75")}
    assert result.financial_assets_inr == Decimal("50000.00")
    assert result.financial_share_pct == Decimal("25")
    assert result.physical_assets_inr == Decimal("150000.00")
    assert result.physical_share_pct == Decimal("75")


@pytest.mark.parametrize(("category", "group"), [
    ("Stocks", "financial"), ("Mutual Funds", "financial"), ("ETFs", "financial"), ("Gold", "financial"),
    ("Bank Savings", "financial"), ("Savings Account", "financial"), ("Fixed Deposits", "financial"),
    ("Liquid Fund", "financial"), ("Other Investments", "financial"), ("Residential Flat", "physical"),
    ("House", "physical"), ("Plot / Land", "physical"), ("Commercial Property", "physical"),
    ("Vehicle", "physical"), ("Other Assets", "physical"),
])
def test_canonical_category_groups_and_totals(category, group):
    result = analyze([asset(1, "12.34", category)])
    expected_group_amounts = {"financial": Decimal("0.00"), "physical": Decimal("0.00")}
    expected_group_amounts[group] = Decimal("12.34")

    assert result.category_classification[category] == group
    assert result.category_values_inr == {category: Decimal("12.34")}
    assert result.category_shares_pct == {category: Decimal("100")}
    assert result.financial_assets_inr == expected_group_amounts["financial"]
    assert result.physical_assets_inr == expected_group_amounts["physical"]


def test_savings_accounts_and_liquid_funds_have_separate_financial_breakdowns():
    result = analyze([
        asset(1, "40", "Bank Savings"), asset(2, "10", " savings ACCOUNT "),
        asset(3, "25", "Mutual Funds"), asset(4, "25", " liquid FUND "),
    ])

    assert result.category_values_inr == {
        "Bank Savings": Decimal("40.00"), "Savings Account": Decimal("10.00"),
        "Mutual Funds": Decimal("25.00"), "Liquid Fund": Decimal("25.00"),
    }
    assert result.financial_assets_inr == Decimal("100.00")
    assert result.physical_assets_inr == Decimal("0.00")


def test_aggregation_merges_legacy_other_physical_assets_into_other_assets():
    existing_asset = AssetValuation.model_validate(asset(3, "20.06", "Other Physical Assets"))
    result = analyze([
        asset(1, "25.02"), asset(2, "10.01", " bank SAVINGS "), existing_asset, asset(4, "8.94", "Other Assets"),
    ])

    assert existing_asset.category == "Other Physical Assets"
    assert result.category_values_inr == {"Bank Savings": Decimal("35.03"), "Other Assets": Decimal("29.00")}
    assert result.category_classification["Other Assets"] == "physical"
    assert "Other Physical Assets" not in result.category_classification
    assert result.total_assets_inr == Decimal("64.03")


@pytest.mark.parametrize(("raw_category", "canonical_category"), [
    (" savings ACCOUNT ", "Savings Account"),
    (" liquid FUND ", "Liquid Fund"),
    (" bank SAVINGS ", "Bank Savings"),
    (" other PHYSICAL assets ", "Other Assets"),
])
def test_existing_asset_categories_are_normalized_on_a_copy(raw_category, canonical_category):
    validated_asset = AssetValuation.model_validate(asset(1, "25", canonical_category))
    existing_asset = validated_asset.model_copy(update={"category": raw_category})
    request = allocation_request([existing_asset])

    assert existing_asset.category == raw_category
    assert request.assets[0] is not existing_asset
    assert request.assets[0].category == canonical_category
    assert analyze_asset_allocation(request).category_values_inr == {canonical_category: Decimal("25.00")}


@pytest.mark.parametrize(("assets", "categories"), [
    ([], ()),
    ([asset(1, "0"), asset(2, "0.00", "Vehicle")], ("Bank Savings", "Vehicle")),
])
def test_empty_or_zero_valued_ledgers_have_null_shares(assets, categories):
    result = analyze(assets)

    assert result.is_empty is True
    assert result.total_assets_inr == result.financial_assets_inr == result.physical_assets_inr == Decimal("0.00")
    assert result.category_values_inr == dict.fromkeys(categories, Decimal("0.00"))
    assert result.category_shares_pct == dict.fromkeys(categories)
    assert result.financial_share_pct is result.physical_share_pct is None


def test_zero_value_assets_contribute_zero_in_a_nonempty_portfolio():
    result = analyze([asset(1, "100"), asset(2, "0", "Vehicle")])

    assert result.is_empty is False
    assert result.total_assets_inr == Decimal("100.00")
    assert result.category_values_inr["Vehicle"] == Decimal("0.00")
    assert result.category_shares_pct["Vehicle"] == result.physical_share_pct == Decimal("0")


def test_duplicate_ids_are_rejected_across_categories_and_aliases():
    with pytest.raises(ValidationError, match="Duplicate asset IDs"):
        allocation_request([asset(1, "50", "Other Assets"), asset(1, "5", "Other Physical Assets")])


@pytest.mark.parametrize("category", ["Unknown", "", " ", 1, None])
def test_invalid_categories_are_rejected(category):
    with pytest.raises(ValidationError, match="category"):
        allocation_request([asset(1, "100", category)])


@pytest.mark.parametrize("id", [0, -1, True, "1", 1.0])
def test_ids_must_be_strict_positive_integers(id):
    with pytest.raises(ValidationError, match=r"assets\.0\.id"):
        allocation_request([asset(id, "100")])


@pytest.mark.parametrize("raw", ["-0.01", "1.001", "NaN", "Infinity", "90071992547409.92", "1e3", 1, 1.25])
def test_asset_values_reuse_nonnegative_decimal_string_validation(raw):
    with pytest.raises(ValidationError, match="current_value_inr"):
        allocation_request([asset(1, raw)])


@pytest.mark.parametrize("as_of_date", ["2026-02-29", "2026-12-20T00:00:00Z", "2026-2-01"])
def test_as_of_date_is_an_iso_calendar_date(as_of_date):
    with pytest.raises(ValidationError, match="as_of_date"):
        allocation_request(as_of_date=as_of_date)


def test_a_missing_asset_ledger_is_a_validation_error():
    with pytest.raises(ValidationError, match="assets"):
        AssetAllocationRequest.model_validate({"as_of_date": AS_OF_DATE})


def test_allocation_accepts_the_asset_ledger_without_an_earmark_input():
    with pytest.raises(ValidationError, match="Extra inputs are not permitted") as error:
        allocation_request(
            [asset(1, "50000")], earmarks=[{"asset_id": 1, "purpose": "goal", "goal_id": 7, "amount_inr": "30000"}],
        )

    assert error.value.errors(include_input=False)[0]["loc"] == ("earmarks",)


@pytest.mark.parametrize(("values", "display_total"), [(("1", "1", "1"), "99.99"), (("1", "1", "4"), "100.01")])
def test_category_shares_keep_precision_until_rounded_independently_for_display(values, display_total):
    result = analyze([
        asset(id, value, category)
        for id, (value, category) in enumerate(zip(values, ("Stocks", "Gold", "House"), strict=True), 1)
    ])

    stock_share = result.category_shares_pct["Stocks"]
    assert stock_share != stock_share.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    displayed = sum(share.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) for share in result.category_shares_pct.values())
    assert displayed == Decimal(display_total)


def test_large_assets_and_small_shares_keep_precision_with_a_low_caller_context():
    with localcontext() as context:
        context.prec = 5
        context.rounding = ROUND_DOWN
        result = analyze([asset(1, "90071992547409.91"), asset(2, "0.01"), asset(3, "0.01", "House")])

    assert result.total_assets_inr == Decimal("90071992547409.93")
    assert result.financial_assets_inr == Decimal("90071992547409.92")
    assert result.physical_assets_inr == Decimal("0.01")
    assert Decimal("0") < result.physical_share_pct < Decimal("0.000000000001")
    assert result.physical_share_pct == result.category_shares_pct["House"]
    assert result.financial_share_pct < Decimal("100")


def test_json_serializes_dates_money_full_precision_shares_and_empty_state():
    request = AssetAllocationRequest.model_validate_json('''{
        "as_of_date": "2026-12-20",
        "assets": [{"id": 1, "category": "Bank Savings", "current_value_inr": "1"},
                   {"id": 2, "category": "House", "current_value_inr": "2"}]
    }''')
    payload = json.loads(analyze_asset_allocation(request).model_dump_json())
    empty = json.loads(analyze([asset(1, "0")]).model_dump_json())

    assert payload["as_of_date"] == AS_OF_DATE
    assert payload["timezone"] == "Asia/Kolkata"
    assert payload["currency"] == "INR"
    assert payload["input_basis"] == "total_current_asset_values"
    assert payload["total_assets_inr"] == "3.00"
    assert payload["category_values_inr"]["Bank Savings"] == "1.00"
    assert payload["financial_share_pct"] == "33." + "3" * 48
    assert empty["is_empty"] is True
    assert empty["category_shares_pct"] == {"Bank Savings": None}
