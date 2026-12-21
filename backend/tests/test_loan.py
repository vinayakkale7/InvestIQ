import json
from datetime import date, datetime
from decimal import ROUND_DOWN, Decimal, localcontext

import pytest
from pydantic import ValidationError

from app.calculations.loan import (
    analyze_loan,
    calculate_emi,
    calculate_outstanding_principal,
    generate_amortization_schedule,
)
from app.schemas.loan import LoanRequest

TERMS = {
    "as_of_date": "2026-12-31",
    "outstanding_principal_inr": "100000",
    "annual_interest_rate_pct": "12",
    "remaining_tenure_months": 12,
}


def loan(**overrides) -> LoanRequest:
    return LoanRequest.model_validate({**TERMS, **overrides})


def test_specification_example_reduces_principal_and_reconciles_rounded_totals():
    request = loan(original_principal_inr="125000.50")
    result = analyze_loan(request)
    rows = result.schedule

    assert result.original_principal_inr == Decimal("125000.50")
    assert result.annual_rate_convention == "nominal"
    assert result.monthly_interest_rate_fraction == Decimal("0.01")
    assert result.emi_comparison.calculated_emi_inr == calculate_emi(request) == Decimal("8884.88")
    assert generate_amortization_schedule(request) == rows
    assert len(rows) == 12
    assert [row.installment_number for row in rows] == list(range(1, 13))
    assert rows[0].opening_principal_inr == Decimal("100000.00")
    assert rows[0].scheduled_payment_inr == Decimal("8884.88")
    assert rows[0].interest_inr == Decimal("1000.00")
    assert rows[0].principal_repayment_inr == Decimal("7884.88")
    assert rows[0].closing_principal_inr == Decimal("92115.12")
    assert rows[1].interest_inr == Decimal("921.15")
    assert rows[-1].scheduled_payment_inr == Decimal("8884.85")
    assert rows[-1].interest_inr == Decimal("87.97")
    assert rows[-1].principal_repayment_inr == Decimal("8796.88")
    assert rows[-1].closing_principal_inr == Decimal("0.00")
    assert result.payoff_date == rows[-1].payment_date == date(2027, 12, 31)

    for row, following in zip(rows, rows[1:]):
        assert row.closing_principal_inr == following.opening_principal_inr
        assert row.interest_inr > following.interest_inr
    for row in rows:
        assert row.scheduled_payment_inr == row.principal_repayment_inr + row.interest_inr
        assert 0 <= row.closing_principal_inr == row.opening_principal_inr - row.principal_repayment_inr
        assert row.closing_principal_inr < row.opening_principal_inr
    assert sum(row.principal_repayment_inr for row in rows) == request.outstanding_principal_inr
    assert sum(row.interest_inr for row in rows) == result.total_remaining_interest_inr == Decimal("6618.53")
    assert sum(row.scheduled_payment_inr for row in rows) == result.total_remaining_payments_inr == Decimal("106618.53")


def test_specification_zero_interest_example():
    result = analyze_loan(loan(outstanding_principal_inr="120000", annual_interest_rate_pct="0"))

    assert result.emi_comparison.calculated_emi_inr == Decimal("10000.00")
    assert result.monthly_interest_rate_fraction == 0
    assert result.total_remaining_interest_inr == Decimal("0.00")
    assert result.total_remaining_payments_inr == Decimal("120000.00")
    assert len(result.schedule) == 12
    assert all(row.interest_inr == 0 and row.principal_repayment_inr == Decimal("10000.00") for row in result.schedule)
    assert result.schedule[-1].closing_principal_inr == Decimal("0.00")


def test_effective_annual_rate_uses_monthly_root_and_labels_the_convention():
    result = analyze_loan(loan(annual_rate_convention="effective"))

    assert result.annual_interest_rate_pct == Decimal("12")
    assert result.annual_rate_convention == "effective"
    assert (
        Decimal("0.00948879293458297412635506")
        < result.monthly_interest_rate_fraction
        < Decimal("0.00948879293458297412635508")
    )
    assert result.emi_comparison.calculated_emi_inr == Decimal("8856.21")
    assert result.schedule[0].interest_inr == Decimal("948.88")
    assert result.total_remaining_interest_inr == Decimal("6274.48")
    assert result.schedule[-1].closing_principal_inr == Decimal("0.00")


@pytest.mark.parametrize(("months", "expected"), [(1, "101000.00"), (2, "50751.24"), (60, "2224.44"), (360, "1028.61")])
def test_emi_with_different_tenures(months, expected):
    assert calculate_emi(loan(remaining_tenure_months=months)) == Decimal(expected)


@pytest.mark.parametrize(
    ("principal", "rate", "months", "emi", "interest"),
    [("0.50", "12", 1, "0.51", "0.01"), ("60.00", "0.50", 1, "60.03", "0.03"), ("100.50", "12", 2, "51.01", "1.01")],
)
def test_exact_half_paisa_ties_round_up_in_emi_and_interest(principal, rate, months, emi, interest):
    result = analyze_loan(loan(
        outstanding_principal_inr=principal, annual_interest_rate_pct=rate, remaining_tenure_months=months,
    ))

    assert result.emi_comparison.calculated_emi_inr == Decimal(emi)
    assert result.schedule[0].interest_inr == Decimal(interest)


def test_large_principal_preserves_paisa_under_a_low_precision_caller_context():
    with localcontext() as context:
        context.prec = 6
        context.rounding = ROUND_DOWN
        result = analyze_loan(loan(outstanding_principal_inr="90071992547409.91"))
        assert (context.prec, context.rounding) == (6, ROUND_DOWN)

    assert result.emi_comparison.calculated_emi_inr == Decimal("8002787431681.99")
    assert result.schedule[0].interest_inr == Decimal("900719925474.10")
    assert result.schedule[0].closing_principal_inr == Decimal("82969925041202.02")
    assert result.schedule[-1].closing_principal_inr.as_tuple() == Decimal("0.00").as_tuple()


def test_largest_rate_and_date_supported_tenure_keep_the_formula_finite():
    request = loan(
        as_of_date="0001-01-01", annual_interest_rate_pct="90071992547409.91", remaining_tenure_months=119988,
    )

    assert calculate_emi(request) == Decimal("7505999378950825.83")


def test_final_installment_increases_when_regular_emi_rounds_down():
    request = loan(outstanding_principal_inr="100", annual_interest_rate_pct="0", remaining_tenure_months=3)
    result = analyze_loan(request)

    assert [row.scheduled_payment_inr for row in result.schedule] == [
        Decimal("33.33"), Decimal("33.33"), Decimal("33.34"),
    ]
    assert result.schedule[-1].closing_principal_inr == Decimal("0.00")
    assert result.total_remaining_payments_inr == Decimal("100.00")


def test_payment_is_capped_at_amount_due_and_schedule_stops_at_early_payoff():
    request = loan(outstanding_principal_inr="0.09", annual_interest_rate_pct="0", remaining_tenure_months=6)
    result = analyze_loan(request)

    assert result.emi_comparison.calculated_emi_inr == Decimal("0.02")
    assert len(result.schedule) == 5
    assert result.schedule[-1].opening_principal_inr == result.schedule[-1].scheduled_payment_inr == Decimal("0.01")
    assert result.payoff_date == date(2027, 5, 31)
    assert calculate_outstanding_principal(result, 5) == Decimal("0.00")


@pytest.mark.parametrize(("principal", "rate", "months"), [("0.01", "0", 3), ("1", "1200", 12)])
def test_schedule_rejects_a_rounded_emi_that_leaves_principal_unchanged(principal, rate, months):
    request = loan(outstanding_principal_inr=principal, annual_interest_rate_pct=rate, remaining_tenure_months=months)
    with pytest.raises(ValueError, match="does not reduce principal"):
        generate_amortization_schedule(request)
    with pytest.raises(ValueError, match="does not reduce principal"):
        analyze_loan(request)


@pytest.mark.parametrize(
    ("as_of_date", "payment_dates"),
    [
        ("2027-12-30", (date(2027, 12, 31), date(2028, 1, 31), date(2028, 2, 29))),
        ("2027-12-31", (date(2028, 1, 31), date(2028, 2, 29), date(2028, 3, 31))),
    ],
)
def test_payment_dates_start_at_the_month_end_strictly_after_cutoff(as_of_date, payment_dates):
    result = analyze_loan(loan(as_of_date=as_of_date, remaining_tenure_months=3))

    assert tuple(row.payment_date for row in result.schedule) == payment_dates
    assert result.payoff_date == payment_dates[-1]
    assert result.timezone == "Asia/Kolkata"


def test_last_supported_calendar_date_can_be_a_payment_date():
    result = analyze_loan(loan(as_of_date="9999-12-30", remaining_tenure_months=1))
    assert result.payoff_date == date.max


@pytest.mark.parametrize(
    ("entered", "difference", "status"),
    [
        (None, None, "not_entered"),
        ("8884.88", "0.00", "matches"),
        ("8884.87", "-0.01", "below_calculated"),
        ("8884.89", "0.01", "above_calculated"),
        ("8884.85", "-0.03", "below_calculated"),
        ("1000.01", "-7884.87", "below_calculated"),
        ("1000.00", "-7884.88", "insufficient"),
        ("999.99", "-7884.89", "insufficient"),
        ("0", "-8884.88", "insufficient"),
    ],
)
def test_emi_comparison_preserves_entered_amount_and_exact_signed_difference(entered, difference, status):
    result = analyze_loan(loan(entered_emi_inr=entered))
    baseline = analyze_loan(loan())
    comparison = result.emi_comparison

    assert comparison.calculated_emi_inr == Decimal("8884.88")
    assert comparison.entered_emi_inr == (Decimal(entered) if entered is not None else None)
    assert comparison.emi_difference_inr == (Decimal(difference) if difference is not None else None)
    assert comparison.status == status
    assert comparison.explanation
    if difference is not None and difference != "0.00":
        assert "Check the lender's terms" in comparison.explanation
    assert result.schedule == baseline.schedule
    assert result.total_remaining_interest_inr == baseline.total_remaining_interest_inr


def test_outstanding_principal_uses_the_closing_row_after_each_completed_payment():
    result = analyze_loan(loan(entered_emi_inr="10000"))

    assert calculate_outstanding_principal(result, 0) == Decimal("100000.00")
    assert calculate_outstanding_principal(result, 1) == Decimal("92115.12")
    assert calculate_outstanding_principal(result, 2) == Decimal("84151.39")
    assert calculate_outstanding_principal(result, 11) == Decimal("8796.88")
    assert calculate_outstanding_principal(result, 12).as_tuple() == Decimal("0.00").as_tuple()


@pytest.mark.parametrize("payments_made", [-1, 13, True, 1.0, "1", Decimal("1")])
def test_outstanding_principal_rejects_invalid_installment_counts(payments_made):
    with pytest.raises(ValueError, match="number of scheduled installments"):
        calculate_outstanding_principal(analyze_loan(loan()), payments_made)


@pytest.mark.parametrize("tenure", [-1, 0, 12])
def test_fully_repaid_loan_has_zero_emi_and_no_payoff_date_or_schedule(tenure):
    request = loan(outstanding_principal_inr="0", original_principal_inr="100000", remaining_tenure_months=tenure)
    result = analyze_loan(request)

    assert result.emi_comparison.calculated_emi_inr == calculate_emi(request) == Decimal("0.00")
    assert result.schedule == generate_amortization_schedule(request) == ()
    assert result.total_remaining_interest_inr == result.total_remaining_payments_inr == Decimal("0.00")
    assert calculate_outstanding_principal(result, 0) == Decimal("0.00")
    assert result.payoff_date is None


@pytest.mark.parametrize("field", ["outstanding_principal_inr", "original_principal_inr", "entered_emi_inr"])
@pytest.mark.parametrize(
    "raw", ["-0.01", "0.001", "1.000", "NaN", "Infinity", "1e2", "90071992547409.92", 1, 1.25, True],
)
def test_money_fields_require_valid_decimal_strings_within_ledger_bounds(field, raw):
    with pytest.raises(ValidationError, match=field):
        loan(**{field: raw})


def test_original_principal_must_be_positive_and_at_least_outstanding_principal():
    with pytest.raises(ValidationError, match="original_principal_inr"):
        loan(original_principal_inr="0")
    with pytest.raises(ValidationError, match="Outstanding principal cannot exceed original principal"):
        loan(original_principal_inr="99999.99")


@pytest.mark.parametrize(
    "rate", ["-0.01", "12.001", "12.000", "NaN", "Infinity", "12%", "90071992547409.92", 12, 12.0],
)
def test_rate_requires_a_nonnegative_percentage_string_in_range(rate):
    with pytest.raises(ValidationError, match="annual_interest_rate_pct"):
        loan(annual_interest_rate_pct=rate)


@pytest.mark.parametrize("months", [0, -1, 12.0, 1.5, "12", True, Decimal("12")])
def test_nonzero_balance_requires_strictly_positive_integer_tenure(months):
    with pytest.raises(ValidationError, match="tenure"):
        loan(remaining_tenure_months=months)


def test_zero_balance_still_requires_integer_tenure():
    with pytest.raises(ValidationError, match="remaining_tenure_months"):
        loan(outstanding_principal_inr="0", remaining_tenure_months="0")


@pytest.mark.parametrize(
    "cutoff", ["2027-02-29", "2027-12-1", "2026-12-31T18:30:00Z", date(2026, 12, 31), datetime(2026, 12, 31)],
)
def test_as_of_date_requires_a_valid_iso_calendar_date_string(cutoff):
    with pytest.raises(ValidationError, match="as_of_date"):
        loan(as_of_date=cutoff)


def test_tenure_cannot_extend_past_last_supported_payment_date():
    with pytest.raises(ValidationError, match="supported payment date range"):
        loan(as_of_date="9999-12-30", remaining_tenure_months=2)


@pytest.mark.parametrize(
    ("field", "raw"), [("payment_frequency", "weekly"), ("annual_rate_convention", "annual"), ("prepayment_inr", "50")],
)
def test_rejects_unsupported_terms_and_unknown_fields(field, raw):
    with pytest.raises(ValidationError, match=field):
        loan(**{field: raw})


@pytest.mark.parametrize("field", TERMS)
def test_baseline_loan_terms_are_required(field):
    with pytest.raises(ValidationError, match=field):
        LoanRequest.model_validate({key: value for key, value in TERMS.items() if key != field})


@pytest.mark.parametrize(("field", "value"), [("outstanding_principal_inr", 100000), ("entered_emi_inr", 8884.88)])
def test_json_request_rejects_numeric_money_in_place_of_strings(field, value):
    with pytest.raises(ValidationError, match=field):
        LoanRequest.model_validate_json(json.dumps({**TERMS, field: value}))


def test_json_serializes_dates_and_exact_inr_strings():
    request = LoanRequest.model_validate_json(json.dumps({**TERMS, "entered_emi_inr": "8884.87"}))
    payload = json.loads(analyze_loan(request).model_dump_json())

    assert payload["as_of_date"] == "2026-12-31"
    assert payload["payoff_date"] == "2027-12-31"
    assert payload["currency"] == "INR"
    assert payload["is_estimate"] is True
    assert payload["monthly_interest_rate_fraction"] == "0.01"
    assert payload["emi_comparison"]["entered_emi_inr"] == "8884.87"
    assert payload["emi_comparison"]["emi_difference_inr"] == "-0.01"
    assert payload["total_remaining_interest_inr"] == "6618.53"
    assert payload["total_remaining_payments_inr"] == "106618.53"
    assert payload["schedule"][0] == {
        "installment_number": 1,
        "payment_date": "2027-01-31",
        "opening_principal_inr": "100000.00",
        "scheduled_payment_inr": "8884.88",
        "interest_inr": "1000.00",
        "principal_repayment_inr": "7884.88",
        "closing_principal_inr": "92115.12",
    }
    assert payload["schedule"][-1]["closing_principal_inr"] == "0.00"
