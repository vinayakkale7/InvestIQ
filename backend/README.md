# InvestIQ backend

The Phase 2 FastAPI service provides API liveness, environment settings, and optional PostgreSQL connectivity. The [financial calculation specification](../docs/FINANCIAL_CALCULATION_SPEC.md) governs the calculation engine planned for Phase 3. NumPy and Pandas can be added when a calculation requires them.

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
.\.venv\Scripts\python.exe -m pytest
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
