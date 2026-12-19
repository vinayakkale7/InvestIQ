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
