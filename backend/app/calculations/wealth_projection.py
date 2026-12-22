from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import MAX_EMAX, ROUND_DOWN, Decimal

from app.calculations.dates import act_365_fixed
from app.calculations.loan import analyze_loan, calculate_outstanding_principal
from app.calculations.money import PAISA, quantize_inr
from app.calculations.net_worth import calculate_net_worth
from app.calculations.precision import financial_context
from app.calculations.rates import nominal_annual_to_monthly, percentage_to_fraction
from app.schemas.loan import LoanRequest, LoanResult
from app.schemas.net_worth import NetWorthRequest
from app.schemas.wealth_projection import (
    CategoryProjectionAssumption,
    FixedDepositTerms,
    LoanProjectionAssumption,
    MissingProjectionAssumption,
    WealthProjectionPoint,
    WealthProjectionRequest,
    WealthProjectionResult,
    projection_date_at,
)

_ZERO_INR = Decimal("0.00")
_MONTHS_PER_YEAR = Decimal("12")
_FIXED_DEPOSITS = "Fixed Deposits"
_GROWTH_KEYS = {
    "Stocks": "equity_growth_pct",
    "ETFs": "etf_growth_pct",
    "Mutual Funds": "mutual_fund_growth_pct",
    "Gold": "gold_growth_pct",
    "Bank Savings": "cash_growth_pct",
    "Savings Account": "cash_growth_pct",
    _FIXED_DEPOSITS: "fixed_deposit_growth_pct",
    "Liquid Fund": "liquid_fund_growth_pct",
    "Other Investments": "other_investments_growth_pct",
    "Residential Flat": "property_growth_pct",
    "House": "property_growth_pct",
    "Plot / Land": "property_growth_pct",
    "Commercial Property": "property_growth_pct",
    "Vehicle": "vehicle_growth_pct",
    "Other Assets": "other_assets_growth_pct",
}


@dataclass(frozen=True)
class _FixedDepositProjection:
    terms: FixedDepositTerms
    opening_balance: Decimal
    periodic_growth_factor: Decimal

    def value_on(self, projection_date: date) -> Decimal:
        credited_periods = bisect_right(self.terms.compounding_dates, projection_date)
        return self.opening_balance * self.periodic_growth_factor ** credited_periods


@dataclass(frozen=True)
class _CategoryProjection:
    opening_balance: Decimal
    monthly_opening_balance: Decimal
    annual_growth_fraction: Decimal | None
    assumption: CategoryProjectionAssumption
    deposits: tuple[_FixedDepositProjection, ...]

    def value_on(self, month: int, projection_date: date) -> Decimal | None:
        if month == 0:
            return self.opening_balance
        if self.assumption.assumption_source == "missing":
            return None

        value = sum((deposit.value_on(projection_date) for deposit in self.deposits), _ZERO_INR)
        if self.annual_growth_fraction is not None:
            value += _monthly_asset_value(
                self.monthly_opening_balance, self.assumption.monthly_contribution_inr, self.annual_growth_fraction, month,
            )
        return value


@dataclass(frozen=True)
class _LoanProjection:
    assumption: LoanProjectionAssumption
    amortization: LoanResult | None

    def balance_after(self, month: int) -> Decimal | None:
        principal = self.assumption.opening_principal_inr
        if month == 0 or principal in (None, 0):
            return principal
        if self.amortization is None:
            return None
        return calculate_outstanding_principal(self.amortization, min(month, len(self.amortization.schedule)))


def project_wealth(request: WealthProjectionRequest) -> WealthProjectionResult:
    """Project one dated balance sheet under the supplied growth and repayment assumptions."""
    opening = calculate_net_worth(NetWorthRequest(
        as_of_date=request.as_of_date.isoformat(), assets=request.assets, loans=(),
    ))
    missing: list[MissingProjectionAssumption] = []
    inflation_fraction = percentage_to_fraction(request.annual_inflation_rate_pct)
    chart_months = (*range(0, request.horizon_months, request.chart_interval_months), request.horizon_months)

    with financial_context() as context:
        context.Emax = MAX_EMAX
        categories = _plan_assets(request, opening.asset_subtotals, missing)
        loans = _plan_loans(request, missing)
        points = tuple(
            _project_point(request, month, categories, loans, opening.total_assets, inflation_fraction)
            for month in chart_months
        )

    return WealthProjectionResult(
        as_of_date=request.as_of_date,
        end_date=points[-1].projection_date,
        horizon_months=request.horizon_months,
        chart_interval_months=request.chart_interval_months,
        annual_inflation_rate_pct=request.annual_inflation_rate_pct,
        monthly_contribution_inr=request.monthly_contribution_inr,
        debt_repayment_basis=request.debt_repayment_basis,
        opening_asset_balances_inr=opening.asset_subtotals,
        opening_total_assets_inr=opening.total_assets,
        opening_liabilities_inr=points[0].projected_liabilities_inr,
        category_assumptions={category: plan.assumption for category, plan in categories.items()},
        fixed_deposit_terms=request.fixed_deposit_terms,
        loan_assumptions=tuple(loan.assumption for loan in loans or ()),
        insufficient_data=tuple(missing),
        final_projection=points[-1],
        chart_points=points,
    )


def _allocate_contributions(request: WealthProjectionRequest) -> dict[str, Decimal]:
    exact = {
        allocation.category: request.monthly_contribution_inr * percentage_to_fraction(allocation.share_pct)
        for allocation in request.contribution_allocations
    }
    allocated = {category: amount.quantize(PAISA, rounding=ROUND_DOWN) for category, amount in exact.items()}
    remainder_paisa = int((request.monthly_contribution_inr - sum(allocated.values(), _ZERO_INR)) / PAISA)
    # Ascending category names resolve ties in fractional paisa.
    priority = sorted(exact, key=lambda category: (allocated[category] - exact[category], category))
    for category in priority[:remainder_paisa]:
        allocated[category] += PAISA
    return allocated


def _plan_assets(
    request: WealthProjectionRequest,
    opening_balances: dict[str, Decimal],
    missing: list[MissingProjectionAssumption],
) -> dict[str, _CategoryProjection]:
    allocations = _allocate_contributions(request)
    shares = {allocation.category: allocation.share_pct for allocation in request.contribution_allocations}
    assets_by_id = {asset.id: asset for asset in request.assets}
    deposits = tuple(_FixedDepositProjection(
        terms=terms,
        opening_balance=assets_by_id[terms.asset_id].current_value_inr,
        periodic_growth_factor=1 + percentage_to_fraction(terms.annual_nominal_rate_pct) / terms.compounds_per_year,
    ) for terms in request.fixed_deposit_terms)
    deposit_ids = {deposit.terms.asset_id for deposit in deposits}
    monthly_opening_categories = {asset.category for asset in request.assets if asset.id not in deposit_ids}

    result: dict[str, _CategoryProjection] = {}
    for category in dict.fromkeys([*opening_balances, *allocations]):
        category_deposits = deposits if category == _FIXED_DEPOSITS else ()
        opening = opening_balances.get(category, _ZERO_INR)
        monthly_opening = opening - sum((deposit.opening_balance for deposit in category_deposits), _ZERO_INR)
        contribution = allocations.get(category, _ZERO_INR)
        uses_monthly_model = category in monthly_opening_categories or contribution > 0
        key = _GROWTH_KEYS[category]
        if category == "ETFs" and request.growth_assumptions.etfs_classified_as_equity:
            key = "equity_growth_pct"
        rate = getattr(request.growth_assumptions, key) if uses_monthly_model else None

        convention = "nominal_annual_divided_by_12"
        if category_deposits:
            convention = "monthly_and_contract_credit_dates" if uses_monthly_model else "contract_credit_dates"
        source = "not_required"
        if rate is not None:
            source = "user_supplied"
        elif uses_monthly_model and request.horizon_months > 0:
            source = "missing"
            missing.append(MissingProjectionAssumption(field=f"growth_assumptions.{key}", category=category))
        elif category_deposits:
            source = "fixed_deposit_terms"

        annual_fraction = percentage_to_fraction(rate) if rate is not None else None
        result[category] = _CategoryProjection(
            opening_balance=opening,
            monthly_opening_balance=monthly_opening,
            annual_growth_fraction=annual_fraction,
            deposits=category_deposits,
            assumption=CategoryProjectionAssumption(
                assumption_key=key,
                assumption_source=source,
                compounding_convention=convention,
                annual_nominal_growth_pct=rate,
                monthly_growth_fraction=nominal_annual_to_monthly(annual_fraction) if annual_fraction is not None else None,
                contribution_share_pct=shares.get(category, Decimal("0")),
                monthly_contribution_inr=contribution,
                fixed_deposit_asset_ids=tuple(deposit.terms.asset_id for deposit in category_deposits),
            ),
        )
    return result


def _plan_loans(
    request: WealthProjectionRequest, missing: list[MissingProjectionAssumption],
) -> tuple[_LoanProjection, ...] | None:
    if request.loans is None:
        missing.append(MissingProjectionAssumption(field="loans"))
        return None

    projections: list[_LoanProjection] = []
    for loan in request.loans:
        principal = loan.outstanding_principal_inr
        amortization = None
        if principal is None:
            missing.append(MissingProjectionAssumption(field="outstanding_principal_inr", loan_id=loan.id))
        elif principal > 0 and request.horizon_months > 0:
            rate = loan.annual_interest_rate_pct
            convention = loan.annual_rate_convention
            tenure = loan.remaining_tenure_months
            for field, value in (
                ("annual_interest_rate_pct", rate), ("annual_rate_convention", convention), ("remaining_tenure_months", tenure),
            ):
                if value is None:
                    missing.append(MissingProjectionAssumption(field=field, loan_id=loan.id))
            if rate is not None and convention is not None and tenure is not None:
                try:
                    amortization = analyze_loan(LoanRequest(
                        as_of_date=request.as_of_date.isoformat(),
                        outstanding_principal_inr=format(principal, "f"),
                        annual_interest_rate_pct=format(rate, "f"),
                        annual_rate_convention=convention,
                        remaining_tenure_months=tenure,
                        payment_frequency=loan.payment_frequency,
                        entered_emi_inr=format(loan.entered_emi_inr, "f") if loan.entered_emi_inr is not None else None,
                    ))
                except ValueError as error:
                    raise ValueError(f"Loan {loan.id} cannot be projected. {error}") from error
        projections.append(_LoanProjection(
            amortization=amortization,
            assumption=LoanProjectionAssumption(
                loan_id=loan.id,
                opening_principal_inr=principal,
                annual_interest_rate_pct=loan.annual_interest_rate_pct,
                annual_rate_convention=loan.annual_rate_convention,
                remaining_tenure_months=loan.remaining_tenure_months,
                entered_emi_inr=loan.entered_emi_inr,
                emi_comparison=amortization.emi_comparison if amortization is not None else None,
                payoff_date=amortization.payoff_date if amortization is not None else None,
            ),
        ))
    return tuple(projections)


def _monthly_asset_value(
    opening: Decimal, contribution: Decimal, annual_rate: Decimal, months: int,
) -> Decimal:
    if annual_rate == 0:
        return opening + contribution * months
    if opening == 0 and contribution == 0:
        return _ZERO_INR

    # Scale (1 + R/12)^m before taking the two powers to preserve the nominal rate.
    growth = (_MONTHS_PER_YEAR + annual_rate) ** months
    scale = _MONTHS_PER_YEAR ** months
    return (opening * growth + contribution * _MONTHS_PER_YEAR * (growth - scale) / annual_rate) / scale


def _project_point(
    request: WealthProjectionRequest,
    month: int,
    categories: dict[str, _CategoryProjection],
    loans: tuple[_LoanProjection, ...] | None,
    opening_assets: Decimal,
    inflation_fraction: Decimal,
) -> WealthProjectionPoint:
    projection_date = projection_date_at(request.as_of_date, month)
    years = act_365_fixed(request.as_of_date, projection_date)
    assets = {category: plan.value_on(month, projection_date) for category, plan in categories.items()}
    loan_balances = None if loans is None else {loan.assumption.loan_id: loan.balance_after(month) for loan in loans}
    total_assets = _known_total(assets.values())
    liabilities = None if loan_balances is None else _known_total(loan_balances.values())
    contributions = request.monthly_contribution_inr * month
    invested_balance = opening_assets + contributions
    gain = total_assets - invested_balance if total_assets is not None else None
    nominal, real = _net_worth_values(total_assets, liabilities, inflation_fraction, years)

    return WealthProjectionPoint(
        month=month,
        projection_date=projection_date,
        years_elapsed=years,
        asset_values_by_category_inr={category: _display_inr(value) for category, value in assets.items()},
        projected_total_assets_inr=_display_inr(total_assets),
        loan_balances_by_id_inr=loan_balances,
        projected_liabilities_inr=_display_inr(liabilities),
        nominal_net_worth_inr=nominal,
        real_net_worth_in_today_inr=real,
        cumulative_contributions_inr=quantize_inr(contributions),
        invested_balance_inr=quantize_inr(invested_balance),
        investment_gain_inr=_display_inr(gain),
    )


def _known_total(amounts: Iterable[Decimal | None]) -> Decimal | None:
    total = _ZERO_INR
    for amount in amounts:
        if amount is None:
            return None
        total += amount
    return total


def _net_worth_values(
    assets: Decimal | None, liabilities: Decimal | None, inflation_fraction: Decimal, years: Decimal,
) -> tuple[Decimal | None, Decimal | None]:
    if assets is None or liabilities is None:
        return None, None
    nominal = assets - liabilities
    real = nominal / (1 + inflation_fraction) ** years
    return quantize_inr(nominal), quantize_inr(real)


def _display_inr(amount: Decimal | None) -> Decimal | None:
    return quantize_inr(amount) if amount is not None else None
