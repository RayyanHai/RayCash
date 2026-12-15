# RayCash — Frontend

React + Vite single-page app for RayCash, wired to the FastAPI backend in
`../backend` (Plaid + the Anthropic finance agent).

## Run locally

**Prerequisites:** the backend running on `http://localhost:8000`
(see `../backend/SETUP.md`).

```bash
npm install
npm run dev          # serves on http://localhost:3000
```

The port is fixed to `3000` to match the backend's CORS allowlist. Override
the backend URL with `VITE_API_URL` (see `.env.example`).

## How it talks to the backend

- `src/lib/api.ts` — typed client for every backend endpoint, plus the
  streaming agent chat (`/agent/chat` SSE).
- `src/lib/adapters.ts` — maps backend (Plaid taxonomy) shapes to the UI types.
- `src/lib/identity.ts` — first-run identity (`POST /users`), stored locally,
  since the backend is a single-user personal tool with no auth.

Tabs source real data: transactions (Plaid sync + manual entries), computed
budgets, the monthly report, and "Ray" (the server-side Anthropic agent).
