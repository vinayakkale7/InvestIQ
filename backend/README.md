# InvestIQ backend

The FastAPI service provides API liveness, environment settings, and optional PostgreSQL connectivity. The [financial calculation specification](../docs/FINANCIAL_CALCULATION_SPEC.md) governs the standalone calculation engine developed in Phase 3.

## Run locally

From the repository root in PowerShell with Python 3.13 installed:

```powershell
Set-Location backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- Swagger UI is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).
- The OpenAPI document is at [http://127.0.0.1:8000/openapi.json](http://127.0.0.1:8000/openapi.json).
- `GET /api/v1/health` returns `{"status":"ok"}` when the API can serve requests. This is a liveness check. It does not probe PostgreSQL.

Run the tests from `backend/` in a separate terminal:

```powershell
.\.venv\Scripts\python.exe -m pytest -W error
```

## Configuration

Local defaults work without a `.env` file. To override settings, copy `.env.example` to the ignored `backend/.env` or set environment variables before starting the server. Environment variables take precedence over file values.

| Setting | Default | Behavior |
| --- | --- | --- |
| `INVESTIQ_CORS_ORIGINS` | `http://localhost:3000` and `http://127.0.0.1:3000` | Supply a JSON array of explicit origins. Use `[]` to disable cross-origin access. |
| `INVESTIQ_DATABASE_URL` | Unset | Optional SQLAlchemy URL with the `postgresql+psycopg` scheme and a database name. URL-encode credentials and keep them private. |

CORS allows `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, and `OPTIONS` for configured origins. Phase 2 exposes `GET /api/v1/health`. Browser preflight approval applies separately from route availability.

When a database URL is configured, the app makes a SQLAlchemy session factory available for its lifespan. SQLAlchemy opens a connection on demand. The health route and automated tests run without PostgreSQL.

## API errors

HTTP failures return an `error` object with `code` and `message`. Request validation failures return HTTP 422 and add `issues` with a field location and validation code. Raw inputs and exception details are excluded from error responses.

## Shared financial utilities

Calculation modules use `financial_context()` for intermediate arithmetic with 50 significant digits. Use `parse_money()` for INR inputs with a caller-supplied range, `quantize_inr()` for displayed amounts and scheduled payments, and `ceil_to_paisa()` for required contributions. Inputs use plain decimal strings such as `"1234.50"`. The parser checks scale and range before rounding.

Use `parse_percentage()` for percentage inputs with field-specific bounds and precision. `percentage_to_fraction()` preserves the rate period. `nominal_annual_to_monthly()` and `effective_annual_to_monthly()` convert annual fractions to monthly fractions using their respective conventions. Date utilities parse ISO calendar dates, convert aware timestamps to the Asia/Kolkata date, enumerate calendar month ends, and compute ACT/365 Fixed year fractions.

## Net worth calculation

Pass a validated `NetWorthRequest` to `app.calculations.net_worth.calculate_net_worth()`. The request takes an ISO `as_of_date`, an asset ledger with `current_value_inr`, and an active loan ledger with `outstanding_principal_inr`. Use decimal strings for INR inputs and the existing positive integer record IDs. Supply jointly owned assets at the value attributable to the owner. The request takes ledger values only, with any earmarked savings already included in their parent assets.

The result contains the snapshot date, input basis, currency, totals, and category subtotals. Loans without a category still count toward total liabilities. The calculator is available as a Python function.

## Income and expense analysis

`analyze_cash_flow()` accepts a `CashFlowRequest` with the first day of a calendar month, an `as_of_date`, and dated transactions. It includes both endpoints of the reporting window and clips the window to the earlier of the cutoff date or calendar month end. A full month on the calendar still has unverified record coverage. The result distinguishes empty and partial reports, includes category totals, and reports savings rates and expense shares in percentage units.

Transactions can reference one positive loan ID on an EMI expense. The link is for reconciliation. The calculation uses the recorded expense amount and works without a loan register. `estimate_future_income()` accepts a separate `FutureIncomeRequest` for recurring profile income. It returns a future surplus only when a monthly expense assumption is supplied. Both calculations are available as Python functions.

## Financial health analysis

Phase 3.4 evaluates a single historical calendar month alongside a current balance-sheet snapshot. Validate the inputs with `app.schemas.financial_health.FinancialHealthRequest` and pass the request to `app.calculations.financial_health.analyze_financial_health()`. The Python function returns six independent indicators with units and source bases. Ratios include their numerator and denominator. The result also provides recorded inputs, data coverage, missing-data flags, and observations with the values compared.

| Indicator | Formula | Unit |
| --- | --- | --- |
| `monthly_surplus` | Monthly transaction income − monthly transaction expenses | INR |
| `savings_rate` | Monthly surplus ÷ monthly income × 100 | Percent |
| `debt_service_ratio` | Contractual monthly EMI ÷ monthly income × 100 | Percent |
| `emergency_fund_coverage` | Eligible emergency savings ÷ essential monthly expenses | Months |
| `liability_to_asset_ratio` | Total outstanding principal ÷ total current asset value × 100 | Percent |
| `net_worth` | Total current asset value − total outstanding principal | INR |

### Inputs and coverage

- Supply `month_start` as the first calendar day of the reporting month and `as_of_date` as an ISO date in Asia/Kolkata. The cutoff includes transactions dated on or before `as_of_date`, through calendar month end. Supply dated `transactions` and set `transactions_complete: true` when the ledger covers all recorded income and expenses for that month. A partial calendar month always has partial coverage. An explicitly complete empty ledger establishes zero income and expenses. Recorded totals remain available for inspection when monthly indicators have insufficient data.
- Supply `contractual_monthly_emi_inr` as the calculated total contractual payment applicable to the selected month. An explicit `"0.00"` means no obligation. Each recorded EMI expense contributes to cash flow once. When a positive contractual EMI has no recorded EMI expense in the window, surplus, savings rate, and category-based essential expenses have insufficient data. The debt service ratio still uses the complete income total when available.
- Supply `essential_categories` to derive essential expenses from recorded expense totals. Use exact ledger category names, with case-insensitive matching for `EMI`. Essential expenses cover unavoidable living costs and contractual debt payments. Include `EMI` explicitly when there is a recorded payment or known obligation. Supply `essential_monthly_expense_override_inr` for the reporting month to replace the derived amount, including when contractual payments are missing from the ledger. The result includes the selected source, the category-derived amount when available, and any flags that qualify that derivation.
- Supply the complete `assets`, `loans`, and `earmarks` ledgers independently. Omission or `null` means the ledger is unavailable, and an empty list confirms it has no records. Assets use current owner-attributable values, and loans use current outstanding principal. Emergency earmarks require a parent asset classified as `Bank Savings`, `Savings Account`, or `Liquid Fund`. Category matching ignores case. Combined goal and emergency earmarks must fit within the parent value. Goal earmarks require a positive `goal_id` whose existence is verified by the caller. Emergency coverage sums only emergency earmarks. Net worth counts the parent assets once.
- Supply INR amounts as non-negative decimal strings within ledger limits and with at most two decimal places. Transaction amounts must be positive. The schemas reject duplicate ledger IDs and unknown request fields. Money results serialize as decimal strings to the paisa using the shared half-up convention. Ratios retain the financial Decimal context's precision and serialize as decimal strings.

Missing required inputs suppress the affected indicator with `status: insufficient_data` and specific flags. A known zero denominator returns `null` with `status: zero_denominator` and an explanation when the remaining inputs are available. A known zero monthly income still permits calculating surplus. Current balance-sheet indicators and emergency coverage based on a manual override can be available even when the historical transaction window is incomplete.

### Observations

| Observation | Condition |
| --- | --- |
| `negative_cash_flow` | Available monthly surplus is below zero. |
| `emi_exceeds_income` | Contractual EMI is greater than complete monthly income. The comparison can use known zero income. |
| `emergency_coverage_below_selected_target` | Available emergency coverage is strictly below `thresholds.emergency_coverage_target_months`, a caller-selected positive integer. |
| `high_liability_to_asset_ratio` | Available liability-to-asset percentage is strictly above `thresholds.high_liability_to_asset_ratio_pct`, a caller-selected decimal string in percent units. The input accepts 0 through 10²⁴ with at most two decimal places. |

Both threshold fields are optional and have no defaults. Equality does not trigger either threshold-based observation. Each observation describes the supplied data and comparison settings.

## Loan and EMI analysis

Validate a `LoanRequest` from `app.schemas.loan` and pass it to `analyze_loan()` in `app.calculations.loan`. The result includes the EMI comparison, amortization schedule, total remaining payments and interest, and estimated payoff date. Use `calculate_emi()` for the regular payment alone or `generate_amortization_schedule()` for just the rows.

### Inputs and rate conventions

- Supply `outstanding_principal_inr`, `annual_interest_rate_pct`, `remaining_tenure_months`, and an ISO `as_of_date` in the Asia/Kolkata calendar. Supply INR amounts and annual percentages as plain decimal strings with at most two decimal places. The loan register's upper bound of `90071992547409.91` applies to each input in its own unit. The schema rejects negative amounts and rates, nonfinite values, numeric money or rate inputs, and unknown fields.
- Supply a positive integer tenure for a nonzero balance. Its scheduled month ends must fit within the supported calendar. A zero balance yields zero EMI and totals, an empty schedule, and a `null` payoff date for any integer tenure.
- Optional `original_principal_inr` must be positive and at least as large as the outstanding principal. Optional `entered_emi_inr` accepts a non-negative amount, including zero.
- Payment frequency is `monthly`. Convert an annual percentage to a fraction `a` by dividing by 100. With the default `annual_rate_convention` of `nominal`, the monthly rate is `r = a / 12`. Set the convention to `effective` for `r = (1 + a)^(1/12) − 1`. The result returns the convention and monthly rate fraction.

### Payments and outstanding principal

For opening principal `P` and remaining months `n`, the fixed reducing-balance EMI is calculated as follows.

```text
EMI = P × r × (1 + r)^n / ((1 + r)^n − 1)    when r > 0
EMI = P / n                                 when r = 0
```

The calculator uses the shared financial Decimal context and rounds the regular payment and each month's interest to paisa with `ROUND_HALF_UP`. Each row contains `installment_number`, `payment_date`, `opening_principal_inr`, `scheduled_payment_inr`, `interest_inr`, `principal_repayment_inr`, and `closing_principal_inr`.

Interest uses the opening outstanding principal. Principal repaid is the payment minus rounded interest, and closing principal is opening principal minus principal repaid. Before the last month, the payment is capped at principal plus rounded interest. A payment at or below interest is rejected while principal remains. On the last month, the payment equals all remaining principal plus rounded interest and closes the balance at exactly zero. An earlier payoff ends the schedule. Totals use the rounded rows, with total principal equal to the opening balance and total payments equal to principal plus total interest.

Payments fall on calendar month ends strictly after `as_of_date`. The estimate assumes a fixed rate and zero fees, prepayments, rate changes, and arrears. Actual lender due dates and day-count interest may differ. Use `calculate_outstanding_principal(result, payments_made)` to look up the opening balance at zero payments or the closing balance after a count of full scheduled payments made in order. The count ranges from zero through the number of schedule rows.

### Entered EMI comparison

The signed difference is the entered EMI minus the calculated regular EMI, both rounded to paisa. The baseline schedule uses the calculated EMI. Both amounts and the difference serialize as INR decimal strings when available. A one-paisa discrepancy is reported.

| Status | Condition |
| --- | --- |
| `not_entered` | The entered EMI is omitted or `null`. |
| `matches` | The displayed regular payments agree exactly. |
| `insufficient` | An active loan's entered EMI is at or below the first month's rounded interest. |
| `below_calculated` | The entered EMI is lower and exceeds the first month's rounded interest. |
| `above_calculated` | The entered EMI is higher. |

Each discrepancy includes an explanation to check the lender's terms. A match confirms the two displayed monthly amounts. The schedule still follows the specified month-end and interest conventions.

Run the backend suite from `backend/`.

```powershell
.\.venv\Scripts\python.exe -m pytest -W error
```

## Emergency fund analysis

Validate an `EmergencyFundRequest` from `app.schemas.emergency_fund` and pass it to `app.calculations.emergency_fund.analyze_emergency_fund()`. The result shows how much cash a selected coverage period requires, how much is already reserved, and the monthly contribution for an optional funding period. It includes the snapshot date, reporting period, input basis, assumptions, and data flags.

### Inputs and eligibility

- Supply `as_of_date` and the first day of the selected reporting month as `month_start`, both as ISO dates in the Asia/Kolkata calendar. Supply a positive integer `coverage_months` and, optionally, a positive integer `months_to_close`.
- Supply `essential_monthly_expense_override_inr` as the full monthly amount for the reporting period, or select `essential_categories` and supply dated `transactions` with `transactions_complete: true`. Category derivation uses one complete calendar month and includes only selected expense categories. Use exact ledger category names, with case-insensitive matching for `EMI`. The result shows the derived and effective amounts and identifies which source supplied the effective amount. Removing an override restores the category-derived basis when it has complete data.
- Include contractual debt payments in the override or explicitly select the recorded `EMI` category. Supply `contractual_monthly_emi_inr` when known to help identify a missing obligation. Each recorded EMI contributes once. A missing recorded payment or an unclassified EMI is flagged on the category derivation. A manual override can still supply the effective expenses.
- Supply the `assets` ledger and the full `earmarks` ledger, including goal earmarks, as of the snapshot date. Emergency earmarks can use `Bank Savings`, `Savings Account`, and explicitly classified `Liquid Fund` assets. Asset category matching ignores case. Only `purpose: emergency` amounts contribute to emergency savings. Goal earmarks require a positive `goal_id` whose existence the caller verifies. All earmarks on an asset must fit within its current owner-attributable value. Net worth and asset allocation count the parent asset value once.
- Supply INR inputs as plain decimal strings within the shared ledger limits. Expense overrides, asset values, and earmark amounts are non-negative and have at most two decimal places. Recorded transactions require positive amounts. The request rejects duplicate asset and transaction IDs.
- Optional `provisional_off_ledger_savings_inr` gives a provisional months-of-coverage estimate using that amount alone. It is excluded from eligible savings, funding calculations, net worth, and asset allocation.

### Calculations and missing data

| Result | Formula | Unit |
| --- | --- | --- |
| `target_inr` | Essential monthly expenses × selected coverage months | INR |
| `eligible_emergency_savings_inr` | Sum of validated emergency earmarks | INR |
| `gap_inr` | max(target − eligible savings, 0) | INR |
| `funded_percent` | min(eligible savings ÷ target × 100, 100) | Percent |
| `actual_coverage_months` | Eligible savings ÷ essential monthly expenses | Months |
| `monthly_contribution_inr` | Gap ÷ months to close, rounded up to the paisa | INR per month |
| `surplus_inr` | max(eligible savings − target, 0) | INR |

With zero or missing essential expenses, the target and its dependent metrics are `null` and the result includes `insufficient_data` flags. Missing assets or earmarks leave eligible savings and savings-dependent metrics `null`. Two supplied ledgers can establish zero savings, including when both are empty. A missing funding period leaves the contribution `null`. A known zero gap and a supplied funding period yield a `0.00` contribution.

The contribution uses a fixed target with zero investment growth and inflation. Money outputs serialize as decimal strings to the paisa, and funded percentage is rounded half-up to two decimal places. Coverage in months retains the shared Decimal precision.

Run the emergency fund tests from `backend/`.

```powershell
.\.venv\Scripts\python.exe -m pytest -W error tests/test_emergency_fund.py
```
