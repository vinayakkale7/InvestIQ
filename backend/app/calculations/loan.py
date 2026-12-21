from datetime import timedelta
from decimal import MAX_EMAX, Decimal

from app.calculations.dates import month_end
from app.calculations.money import quantize_inr
from app.calculations.precision import financial_context
from app.calculations.rates import effective_annual_to_monthly, nominal_annual_to_monthly, percentage_to_fraction
from app.schemas.loan import AmortizationRow, EmiComparison, EmiComparisonStatus, LoanRequest, LoanResult

_ZERO_INR = Decimal("0.00")
_MONTHS_PER_YEAR = Decimal("12")
_ONE_DAY = timedelta(days=1)


def calculate_emi(request: LoanRequest) -> Decimal:
    """Return the formula EMI rounded to paisa."""
    rate_numerator, rate_denominator = _monthly_rate_parts(request)
    return _regular_emi(request, rate_numerator, rate_denominator)


def generate_amortization_schedule(request: LoanRequest) -> tuple[AmortizationRow, ...]:
    """Return monthly reducing-balance payments using the calculated EMI."""
    rate_numerator, rate_denominator = _monthly_rate_parts(request)
    emi = _regular_emi(request, rate_numerator, rate_denominator)
    return _amortize(request, rate_numerator, rate_denominator, emi)


def analyze_loan(request: LoanRequest) -> LoanResult:
    """Calculate the remaining schedule, its totals, and the entered EMI comparison."""
    rate_numerator, rate_denominator = _monthly_rate_parts(request)
    emi = _regular_emi(request, rate_numerator, rate_denominator)
    schedule = _amortize(request, rate_numerator, rate_denominator, emi)
    monthly_rate = (
        nominal_annual_to_monthly(rate_numerator) if request.annual_rate_convention == "nominal" else rate_numerator
    )
    with financial_context():
        principal = sum((row.principal_repayment_inr for row in schedule), _ZERO_INR)
        interest = sum((row.interest_inr for row in schedule), _ZERO_INR)
        payments = sum((row.scheduled_payment_inr for row in schedule), _ZERO_INR)
        if principal != request.outstanding_principal_inr or payments != principal + interest:
            raise ArithmeticError("Amortization totals do not reconcile with the opening principal.")
        comparison = _compare_emi(emi, request.entered_emi_inr, schedule[0].interest_inr if schedule else None)

    return LoanResult(
        as_of_date=request.as_of_date,
        outstanding_principal_inr=request.outstanding_principal_inr,
        original_principal_inr=request.original_principal_inr,
        annual_interest_rate_pct=request.annual_interest_rate_pct,
        annual_rate_convention=request.annual_rate_convention,
        monthly_interest_rate_fraction=monthly_rate,
        remaining_tenure_months=request.remaining_tenure_months,
        payment_frequency=request.payment_frequency,
        emi_comparison=comparison,
        schedule=schedule,
        total_remaining_payments_inr=payments,
        total_remaining_interest_inr=interest,
        payoff_date=schedule[-1].payment_date if schedule else None,
    )


def calculate_outstanding_principal(result: LoanResult, payments_made: int) -> Decimal:
    """Return the balance after that many full scheduled payments, in order."""
    if type(payments_made) is not int or not 0 <= payments_made <= len(result.schedule):
        raise ValueError("Payments made must be an integer between zero and the number of scheduled installments.")
    if payments_made == 0:
        return result.outstanding_principal_inr
    return result.schedule[payments_made - 1].closing_principal_inr


def _monthly_rate_parts(request: LoanRequest) -> tuple[Decimal, Decimal]:
    annual_rate = percentage_to_fraction(request.annual_interest_rate_pct)
    if request.annual_rate_convention == "effective":
        return effective_annual_to_monthly(annual_rate), Decimal("1")
    # Apply the division after multiplying by principal to preserve half-paisa ties.
    return annual_rate, _MONTHS_PER_YEAR


def _regular_emi(request: LoanRequest, rate_numerator: Decimal, rate_denominator: Decimal) -> Decimal:
    principal = request.outstanding_principal_inr
    if principal == 0:
        return _ZERO_INR

    months = request.remaining_tenure_months
    with financial_context() as context:
        if rate_numerator == 0:
            return quantize_inr(principal / months)

        # Scale both powers by the rate denominator to keep the nominal base exact.
        growth_base = rate_denominator + rate_numerator
        context.Emax = MAX_EMAX
        growth = growth_base ** months
        base = rate_denominator ** months
        # The regular payment combines opening interest and the first unrounded principal repayment.
        interest_numerator = principal * rate_numerator
        principal_numerator = interest_numerator * base / (growth - base)
        return quantize_inr((interest_numerator + principal_numerator) / rate_denominator)


def _amortize(
    request: LoanRequest, rate_numerator: Decimal, rate_denominator: Decimal, emi: Decimal,
) -> tuple[AmortizationRow, ...]:
    rows: list[AmortizationRow] = []
    opening = request.outstanding_principal_inr
    payment_date = request.as_of_date

    with financial_context():
        for installment in range(1, request.remaining_tenure_months + 1):
            if opening == 0:
                break
            interest = quantize_inr(opening * rate_numerator / rate_denominator)
            amount_due = opening + interest
            payment = amount_due if installment == request.remaining_tenure_months else min(emi, amount_due)
            if payment <= interest:
                raise ValueError("The rounded EMI does not reduce principal before the final installment.")

            principal_repayment = payment - interest
            closing = opening - principal_repayment
            payment_date = month_end(payment_date + _ONE_DAY)
            rows.append(AmortizationRow(
                installment_number=installment,
                payment_date=payment_date,
                opening_principal_inr=opening,
                scheduled_payment_inr=payment,
                interest_inr=interest,
                principal_repayment_inr=principal_repayment,
                closing_principal_inr=closing,
            ))
            opening = closing

    if opening != 0:
        raise ArithmeticError("The amortization schedule did not close the remaining principal.")
    return tuple(rows)


def _compare_emi(calculated: Decimal, entered: Decimal | None, first_interest: Decimal | None) -> EmiComparison:
    status: EmiComparisonStatus
    if entered is None:
        difference = None
        status = "not_entered"
        explanation = "An entered EMI is required for comparison."
    else:
        difference = entered - calculated
        if difference == 0:
            status = "matches"
            explanation = "The displayed monthly amounts agree. Actual lender schedules may differ."
        elif first_interest is not None and entered <= first_interest:
            status = "insufficient"
            explanation = "The entered EMI is at or below the first month's interest. Check the lender's terms."
        elif difference < 0:
            status = "below_calculated"
            explanation = "The entered EMI is lower than the calculated EMI. Check the lender's terms."
        else:
            status = "above_calculated"
            explanation = "The entered EMI is higher than the calculated EMI. Check the lender's terms."

    return EmiComparison(
        calculated_emi_inr=calculated, entered_emi_inr=entered, emi_difference_inr=difference,
        status=status, explanation=explanation,
    )
