# InvestIQ implementation plan

This plan takes the existing Next.js dashboard from a browser-only demo to a deployed personal finance application. Complete each phase's exit criteria before treating the next phase as finished. Mock records may remain available as a clearly labelled demo throughout development.

## Current starting point

- `frontend/` contains the Next.js App Router dashboard, forms, charts, and navigation.
- `frontend/lib/mock-data.ts` supplies sample assets, loans, transactions, goals, and profile data. `frontend/lib/projection-data.ts` supplies preset projection snapshots.
- `frontend/lib/demo-storage.ts` validates records and persists edits in `localStorage`; `frontend/components/dashboard-app.tsx` coordinates those records across pages.
- `backend/` has no API yet. There is no database, account system, or server-side calculation engine.

## Phase 1 — Frontend audit and finalization

1. Walk through every route listed in `frontend/README.md`, including account-menu routes, at desktop and mobile widths. Check navigation, empty states, loading states, chart labels, and error messages.
2. Exercise add, edit, delete, search, and filter flows for assets, loans, transactions, and goals. Check profile, emergency fund, settings, and projection controls. Record missing fields or broken interactions in an audit checklist before changing them.
3. Agree on the input contract for each form: units, required fields, allowed ranges, dates, and whether an amount is monthly or annual. Resolve gaps such as the source of emergency-fund savings, goal contributions, and whether loan EMI is user-entered or calculated.
4. Keep sample data for the demo, but label preset projections as illustrative until the calculation API replaces them.

**Exit criteria:** Every route and form has been reviewed; missing fields and defects have tracked fixes; `npm run typecheck` and `npm run build` pass; the demo still works without a backend.

## Phase 2 — FastAPI foundation

1. Create `backend/app/` with `main.py`, `api/routers/`, `schemas/`, `services/`, and `calculations/`, plus `backend/tests/`.
2. Add a documented Python virtual environment setup, pinned dependency file, `.env.example`, and commands to run Uvicorn and pytest. Do not commit secrets or the virtual environment.
3. Add `/api/v1/health` and versioned routers. Define Pydantic request and response schemas and consistent validation/error responses. Configure CORS for the local Next.js origin through environment settings.
4. Use temporary in-memory/sample inputs for API exploration. Verify endpoint schemas and example requests in FastAPI's `/docs` Swagger UI.

**Exit criteria:** A clean checkout can start the API, open `/docs`, call the health endpoint, and run its initial tests.

## Phase 3 — Financial calculation engine

Implement pure Python functions first, then expose them through `/api/v1/calculations/*`. Use `Decimal` for money and documented rounding rules. Return both values and assumptions so charts and recommendations can explain their results.

| Calculation | Required inputs and rule to specify |
| --- | --- |
| Net worth and health | Sum current asset values minus outstanding loan principal. Define health indicators from cash flow, debt burden, and emergency coverage; do not present an unexplained score. |
| Income and expenses | Aggregate dated transactions by month and category. Savings = income − expenses; savings rate uses income as the denominator and handles zero income. |
| Emergency fund | Target = chosen coverage months × monthly essential expenses; gap = max(target − earmarked savings, 0). Define whether EMI is included in essential expenses. |
| Loan EMI and interest | Calculate EMI from principal, annual rate, and remaining months; handle zero interest, zero balance, and invalid terms. Produce total remaining interest and an amortization schedule. |
| Goal planning | Inflate today's target to the goal date, subtract saved amount grown under stated assumptions, and calculate the required monthly contribution. Handle past dates and impossible inputs. |
| Asset allocation | Group current asset values into agreed categories and calculate each share of total assets; handle an empty portfolio. |
| Inflation adjustment | State whether output is future nominal value or today's purchasing power, with years and inflation rate included in the response. |
| Wealth projection | Project opening balances and monthly contributions over a chosen horizon using explicit return, inflation, and debt assumptions; provide chart points and separate nominal/real values. |

**Exit criteria:** Formula tests cover normal values, zero rates, empty data, boundary dates, and rounding. API outputs match independently checked examples. The existing preset snapshots are never described as calculated results.

## Phase 4 — PostgreSQL persistence

1. Add SQLAlchemy models and Alembic migrations for users, profiles, assets, loans, transactions, goals, emergency-fund settings, and preferences. Give each financial record a user owner, timestamps, and appropriate constraints.
2. Configure PostgreSQL through environment variables. Keep a local development database and a separate test database; migrations, not automatic table creation, define schema changes.
3. Add repository/service methods and CRUD endpoints for each record type. Keep calculated summaries derived from stored inputs unless there is a clear reason to cache them.
4. Test migration up/down paths, foreign keys, deletion behavior, and record isolation by user ID.

**Exit criteria:** Records survive an API restart, migrations work on a fresh database, and CRUD plus ownership tests pass.

## Phase 5 — Connect the frontend

1. Define the API contract for profile, assets, loans, transactions, goals, emergency settings, dashboard summaries, and calculation results. Generate or maintain matching TypeScript types from the OpenAPI schema.
2. Add a typed frontend API client with a configurable base URL. Replace each `useDemoStorage` data path in `dashboard-app.tsx` with loading, read, create, update, and delete calls. Keep UI-only settings local if they do not belong to an account.
3. Replace chart fixtures and preset projection snapshots with API result series. Show loading, empty, validation, and network-error states; refresh displayed totals after mutations.
4. Decide explicitly whether existing `localStorage` records are imported once, exported for backup, or left as demo-only data. Never silently overwrite user records or mix sample and real data.

**Exit criteria:** A user can complete CRUD workflows, reload the browser, and see persisted records and recalculated dashboard figures. Demo mode remains clearly separate from live data.

## Phase 6 — Authentication and security

1. Add registration and login with password hashing, short-lived JWT access tokens, and a documented refresh/session policy. Add logout and password reset if required for the first release.
2. Require authentication on every user-data and personalized calculation endpoint. Derive ownership from the authenticated identity, not a client-supplied user ID. Test cross-user reads, writes, and deletes.
3. Validate numeric ranges and dates server-side; restrict CORS, protect secrets, use HTTPS in deployment, and add login rate limiting and safe error messages.
4. Connect frontend session handling and protected routes. Keep tokens out of `localStorage`; use an appropriate secure cookie/session design.

**Release gate:** Phases 4–5 can be developed locally with test identities, but no real financial records should be exposed in a shared environment until this phase's ownership and security checks pass.

## Phase 7 — Recommendations

1. Build deterministic, explainable rules from the verified calculations: emergency coverage, savings rate, debt burden, goal funding gap, and allocation concentration.
2. Return each insight with its input figures, assumption, reason, priority, and a specific action. Make goal feasibility and debt suggestions conditional on available data.
3. Add tests for thresholds, missing inputs, contradictory advice, and stable ordering. Present recommendations as guidance, not guarantees.
4. Consider AI-generated explanations later, using the rule outputs as facts and avoiding unsupported numeric claims.

**Exit criteria:** Recommendations update when underlying records change and users can see why each one appeared.

## Phase 8 — Testing and deployment

1. Run unit tests for formulas, API integration tests against the test database, frontend checks, and end-to-end journeys covering registration, CRUD, dashboard updates, and account isolation.
2. Automate type checking, build, backend tests, migrations, and security checks in CI. Fix failing gates before release.
3. Deploy Next.js, FastAPI, and PostgreSQL with environment-specific configuration, HTTPS, managed secrets, database backups, and migration steps. Add health checks, logging, and a rollback procedure.
4. Perform a staging walkthrough with realistic non-sensitive data; verify calculations, mobile layouts, failure states, and backup restore before production rollout.

**Exit criteria:** CI passes, staging workflows pass, backups can be restored, and production health checks confirm the deployed services are working.

## Suggested delivery order

Work in small vertical slices after the API foundation: profile and one CRUD resource, then dashboard summary, cash flow, loans, goals, projections, and recommendations. Complete authentication and ownership before any shared release with real data. Keep API schemas, calculation assumptions, and frontend labels aligned as each slice lands.
