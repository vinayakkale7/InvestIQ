# InvestIQ

InvestIQ is a personal finance dashboard for tracking assets, loans, cash flow, savings goals, and illustrative wealth projections. It is built with Next.js and currently runs as a frontend-only app.

## Features

- Overview of net worth, asset allocation, cash flow, recent activity, and goal progress.
- Registers for assets, loans, transactions, and financial goals, with add, edit, delete, search, and filter controls.
- Emergency fund planning and preset wealth projection scenarios.
- Financial profile and dashboard preferences, available from the account menu.
- Browser storage for edits and preferences, with an option to restore the sample data.

## Getting started

Install [Node.js](https://nodejs.org/) and npm, then run these commands from the repository root:

```bash
npm --prefix frontend ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). The home route redirects to `/dashboard`.

## Commands

| Command | Purpose |
| --- | --- |
| `npm run dev` | Start the frontend development server. |
| `npm run typecheck` | Check the frontend TypeScript code. |
| `npm run build` | Create a production build. |
| `npm run start` | Serve the production build after `npm run build`. |

## Repository structure

```text
frontend/  Next.js app, UI components, sample data, and frontend configuration
backend/   Placeholder for a future server
docs/      Documentation index
```

See the [frontend README](frontend/README.md) for implementation details.

See the [implementation plan](docs/IMPLEMENTATION_PLAN.md) for the eight-phase path from the current frontend demo to a deployed application.

## Data and limitations

The app loads sample financial data on first use. Changes are saved in your browser's `localStorage`; there is currently no backend, account sync, or database. Clearing browser data or using another browser will not carry over your edits. Wealth projections and emergency fund figures are illustrative and are not financial advice.
