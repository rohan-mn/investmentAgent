# Fund dashboard frontend

A premium Next.js chart-verification UI for the FastAPI backend in `backend/`.

## What this UI is optimized for

- Inspect one fund in detail.
- Switch among `1D`, `5D`, `1M`, `3M`, `6M`, `1Y`, `3Y`, `5Y`, and `10Y`.
- Switch INR/USD quote currency.
- Switch between actual price/NAV and Base-100 normalization.
- Run an all-funds visual smoke test with a mini chart for every chartable instrument.
- Show informational instruments such as an unspecified SGB tranche as `Not charted` rather than `Failed`.
- Surface observation counts, provider warnings, first/last dates, actual intervals, and API failures.

## Install

Use Node.js 20.9 or newer. Copy this folder to your project as `frontend/`, then run:

```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
```

The UI opens at `http://localhost:3000` and expects the backend at `http://localhost:8000`.

To point it elsewhere, edit `.env.local`:

```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

Make sure the backend CORS configuration includes `http://localhost:3000`.

## Main files

- `components/FundDashboard.tsx`: data loading, controls, detailed chart, and all-funds QA grid.
- `app/globals.css`: premium dark theme and responsive layout.
- `lib/api.ts`: typed calls to the FastAPI endpoints.
- `lib/types.ts`: response types matching the backend Pydantic models.

## QA interpretation

- **Healthy:** at least two observations and no backend warnings.
- **Review:** fewer than two observations or the backend returned warnings.
- **Failed:** the history request failed.

A one-day mutual-fund request can legitimately have only one NAV point. That will be marked for review rather than treated as a broken provider.
