# ADR-0001: Tech stack selection

**Status:** Accepted
**Date:** 2026-05-23

## Context

This project has three distinct technical surfaces — a backend that handles Plaid integration and runs an AI agent, a frontend that renders the dashboard, and a database that stores transactions and agent state. Each could be built on multiple reasonable stacks. The choices need to balance personal familiarity, ecosystem fit for the AI/agent work that's central to the project, and how the stack will read on a resume.

## Decision

- **Backend:** FastAPI (Python) with `uv` for dependency management.
- **Database:** Postgres, accessed via SQLAlchemy + Alembic for migrations.
- **Frontend:** Next.js (App Router) with TypeScript.
- **Banking:** Plaid (Development tier for personal use).
- **AI:** Anthropic API with tool use.
- **Deployment:** Railway for backend, Vercel for frontend, Neon for managed Postgres.

## Alternatives considered

- **Node.js + Express backend** — would have unified the JS/TS story across frontend and backend, but Python has a stronger ecosystem for AI/agent work and for any future data-analysis features (Pandas, statsmodels, Prophet). The agent is the headline feature of this project, so the language should be optimized for it.
- **Django backend** — more batteries-included, but the project doesn't need server-rendered templates or Django's admin, and FastAPI's async support and explicit type-driven API contracts fit better for a service that does a lot of I/O (Plaid calls, Anthropic streaming, webhooks).
- **SvelteKit or plain React frontend** — Next.js is the safer bet for resume legibility and for ecosystem support. Familiar from prior projects, which reduces yak-shaving.
- **MongoDB or SQLite for storage** — transactions are inherently relational (transactions belong to accounts, accounts to items, categories form a hierarchy). Postgres also handles the time-series-ish query patterns better than either alternative.
- **OpenAI instead of Anthropic** — tool use is mature on both. Anthropic's Claude is stronger at structured reasoning over numeric data in my own testing, and using Anthropic gives me a deeper familiarity with the API I'm most likely to use professionally.

## Consequences

- Cross-language stack (Python backend, TypeScript frontend) means duplicating type definitions across the boundary. Mitigation: generate TypeScript types from FastAPI's OpenAPI schema.
- `uv` is newer than `pip`/`poetry`; faster but less battle-tested. Acceptable risk for a personal project, and it's worth learning.
- Committing to managed services (Railway, Vercel, Neon) means the deployment story is simple but harder to talk about as "infrastructure" experience. Acceptable — the agent and security work are the resume story, not the ops work.
- Postgres + SQLAlchemy is heavier than the bare minimum for this project's data volume, but the patterns transfer directly to production-scale work, which is part of the point.

## Notes

- Plaid Development tier allows up to 5 live bank connections at no cost, which is sufficient for personal use.
- Anthropic API: planning to use Claude Sonnet for the agent (cost/quality balance) with the option to bump to Opus for harder reasoning if needed.
