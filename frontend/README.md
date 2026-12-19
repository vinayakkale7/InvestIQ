# InvestIQ frontend

The frontend is a Next.js App Router application using TypeScript, Tailwind CSS, Recharts, and Lucide icons. It powers the [InvestIQ dashboard](../README.md).

## Run locally

From this directory:

```bash
npm ci
npm run dev
```

Visit [http://localhost:3000](http://localhost:3000). You can also run `npm run dev` from the repository root after installing the frontend dependencies.

## Pages

| Page | Route |
| --- | --- |
| Overview | `/dashboard` |
| Assets and investments | `/dashboard/assets` |
| Income and expenses | `/dashboard/cashflow` |
| Liabilities and loans | `/dashboard/liabilities` |
| Emergency fund | `/dashboard/emergency-fund` |
| Financial goals | `/dashboard/goals` |
| Wealth projection | `/dashboard/projections` |
| Financial profile | `/dashboard/profile` |
| Settings | `/dashboard/settings` |

Financial profile and Settings are reached through the account menu. The other dashboard pages appear in the sidebar.

## Implementation notes

- `app/` contains routes and styles; `components/` contains dashboard views and controls.
- `lib/mock-data.ts` supplies the initial sample records.
- `lib/demo-storage.ts` validates and saves edits in browser `localStorage`.
- `lib/projection-data.ts` contains the preset projection figures. The scenarios are illustrative, not live forecasts.

Run `npm run build` and then `npm run start` to serve a production build. From the repository root, `npm run typecheck` checks the TypeScript code.
