# RayCash

A personal finance dashboard with an AI agent ("Ray") that answers questions about your spending by calling real tools over your transaction data.

> **Status:** being rebuilt as a portfolio project. It runs on mock and sandbox data only and never connects to a real bank. The roadmap below tracks what's done.

## What's in here

| Path | What it is |
|---|---|
| `apps/api` | FastAPI + Postgres backend: REST API, finance engine, Claude tool-calling agent (streams over SSE), Plaid adapter with a mock mode |
| `apps/web` | React 19 + Vite + Tailwind dashboard, wired to the API |
| `apps/nudge-agent` | Weekly "nudge" agent that writes a short spending summary and logs it for evals |
| `docs/` | Architecture notes, security notes, and decision records (`docs/decisions/`) |
| `devlog/` | Build log |

## How the agent works

The agent never does math itself. Each tool (`get_transactions`, `get_recurring_charges`, `forecast_cashflow`, ...) queries Postgres and runs the numbers through `apps/api/app/services/finance_engine.py`, the same code the dashboard uses, so chat answers and dashboard numbers always agree. Claude decides which tools to call and explains the results. See [`docs/agent.md`](docs/agent.md).

## Try it without a backend

The frontend has a demo mode that serves sample data for a made-up college student from the browser, with a scripted version of Ray that shows the same tool calls. Any production build without `VITE_API_URL` (like the Vercel preview) uses it automatically. Locally: `cd apps/web && VITE_DEMO_MODE=true npm run dev`. The data layer lives in [`apps/web/src/lib/demo.ts`](apps/web/src/lib/demo.ts).

## Run it locally

```bash
# Backend (needs Docker for Postgres)
cd apps/api
cp .env.example .env          # set PLAID_ENV=mock; add ANTHROPIC_API_KEY for the agent
docker compose up -d
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload

# Frontend
cd apps/web
npm install
npm run dev                   # http://localhost:3000
```

## Roadmap

- [x] Consolidate three repos into this monorepo
- [ ] Synthetic demo data and one-command `docker compose up`
- [ ] CI (lint, type-check, tests) and OpenAPI-generated frontend types
- [ ] Dashboard polish: charts, visible agent tool calls
- [ ] MCP server, agent evals in CI, semantic search with pgvector, tracing
- [ ] Hosted demo, architecture diagram, screenshots
