# [PROJECT_NAME]

> A personal fintech tool that connects to my real bank account via Plaid and uses an AI agent to answer questions like *"will I make rent this month?"*

<!-- Replace this comment with a hero screenshot or GIF.
     Recommended: 1200x600 PNG showing the dashboard with the agent chat open.
     File path: ./docs/images/hero.png -->

![Hero screenshot](./docs/images/hero.png)

**Live demo:** [link to deployed app] · **Video walkthrough:** [Loom link] · **Dev log:** [blog post series link]

---

## Why this exists

Most budget apps assume you have a salary and predictable expenses. As a college student with irregular income — a mix of part-time WFH work and family support — I needed something that could answer real questions about cash flow, not just categorize transactions after the fact. I also wanted to build something with the security posture of a real fintech tool rather than a toy app, because handling real bank credentials forces you to think about threats you can otherwise hand-wave away.

This is that tool. It pulls transactions from my actual bank account in near-real-time, categorizes them with a layered approach (Plaid's taxonomy plus an LLM for ambiguous cases), and lets me chat with an AI agent that can query my spending history to reason about whether I'm on track for the month.

## What it does

Once a bank account is linked, transactions stream in via Plaid webhooks and land in Postgres within seconds. The frontend renders a dashboard with categorized spending, recurring-charge detection, and cash flow over time. The dashboard is intentionally fast and keyboard-driven — built for someone who'll actually use it daily, not for a screenshot.

The headline feature is the AI agent. Rather than a generic chatbot, it's a tool-using agent built on Anthropic's API: it has access to a set of well-defined tools that query the transaction database (`get_transactions`, `get_recurring_charges`, `forecast_cashflow`, `compare_to_previous_period`), and it composes those tools to answer questions. Ask it "am I trending over budget?" and it pulls the data, reasons about it, and gives you an answer grounded in your actual transactions — with the option to inspect which tools it called and why.

Alerts go out by email when spending crosses thresholds or when unusual activity is detected. The forecasting layer projects end-of-month balance based on recurring patterns and recent trend lines, with the forecast accuracy tracked over time so the system gets calibrated rather than just confident.

## Stack

| Layer | Choice | Why |
|---|---|---|
| Backend | FastAPI (Python) | Async-native, great ecosystem for AI/agent work, type hints make the API contract self-documenting. |
| Database | Postgres | Boring, correct, great for the time-series-ish workloads transaction data needs. |
| Frontend | Next.js + TypeScript | App Router for clean server/client split; familiar from prior projects. |
| Banking | Plaid | The default for production fintech in the US; `/transactions/sync` + webhooks give you near-real-time without polling. |
| AI | Anthropic API (Claude) | Tool use is mature and well-documented; Claude is strong at structured reasoning over numeric data. |
| Encryption | Fernet (`cryptography`) | Symmetric encryption for sensitive fields at rest; key managed via environment with a documented path to KMS for production. |
| Email | Resend | Free tier covers personal use; clean API. |
| Deployment | Railway (backend) + Vercel (frontend) + Neon (Postgres) | All have generous free tiers and minimal devops overhead. |

## Architecture

<!-- Replace with actual diagram. Excalidraw or Mermaid both work.
     File path: ./docs/images/architecture.png -->

![Architecture diagram](./docs/images/architecture.png)

The flow: the Next.js frontend opens Plaid Link, which authenticates against the user's bank and returns a short-lived `public_token`. The FastAPI backend exchanges that for a long-lived `access_token`, which is encrypted with Fernet before being persisted. From there, two paths bring transaction data in: a periodic sync job that calls `/transactions/sync` with a stored cursor, and a webhook endpoint that Plaid hits whenever new transactions are available. Both paths verify Plaid's webhook signature before trusting the payload.

The agent runs in the backend. When a chat message comes in, the agent loop calls the Anthropic API with the user's message plus a set of tool definitions; if Claude decides to call a tool, the backend executes it against the database and returns the result; the loop continues until Claude produces a final answer. Tool calls and their results are logged so I can audit what the agent did.

For a full architecture writeup including the data model and request flows, see [`docs/architecture.md`](./docs/architecture.md).

## Security

Connecting to a real bank account is a meaningful threat model upgrade from a typical side project. The decisions I made:

- **Access tokens are encrypted at rest** using Fernet, with the key stored separately from the database and never logged. The encryption boundary is at the application layer rather than the database layer, so a database dump alone doesn't compromise tokens.
- **Webhooks are signature-verified**. Plaid signs every webhook with a JWT; the backend verifies the signature against Plaid's published keys before trusting any payload. Unverified webhooks are dropped silently.
- **Secrets are managed via environment variables**, never committed. A `.env.example` shows the shape; a pre-commit hook scans for accidental secret commits.
- **Logging is explicit about what it does and doesn't capture**. Structured logs with field-level redaction for anything sensitive; tokens and full transaction descriptions are never logged at info level.
- **Least-privilege scopes**. The Plaid integration requests only the `transactions` product, not `auth` or `identity`, even though they're available.

For the full threat model — including what's explicitly *out of scope* (this is a personal tool, not a regulated platform) — see [`docs/security.md`](./docs/security.md).

## Running it locally

```bash
# Backend
cd backend
cp .env.example .env       # fill in Plaid + Anthropic + DB credentials
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload

# Frontend
cd frontend
cp .env.example .env.local
pnpm install
pnpm dev
```

Plaid sandbox credentials work without a real bank — see `docs/architecture.md` for the sandbox walkthrough.

## Decisions

Non-trivial decisions are documented as ADRs (Architecture Decision Records) in [`docs/decisions/`](./docs/decisions/). Each one captures the context, alternatives considered, and tradeoffs accepted. The interesting ones:

- [ADR-0001: Tech stack selection](./docs/decisions/0001-tech-stack.md)
- [ADR-0002: Encryption strategy for Plaid access tokens](./docs/decisions/0002-token-encryption.md) <!-- TODO -->
- [ADR-0003: Categorization approach (Plaid taxonomy + LLM correction)](./docs/decisions/0003-categorization.md) <!-- TODO -->
- [ADR-0004: Agent tool design](./docs/decisions/0004-agent-tools.md) <!-- TODO -->

## Writeups

I wrote about the build along the way:

- [Building a personal fintech tool: why and how](#) <!-- TODO link -->
- [Connecting to my real bank account: a security-first approach to Plaid](#) <!-- TODO link -->
- [Giving Claude tools to reason about my spending](#) <!-- TODO link -->

## What I'd build differently

<!-- Fill this in near the end. Even one paragraph of honest retrospective signals maturity. -->

---

Built by [Rayyan](https://your-personal-site.com) · [LinkedIn](#) · [GitHub](#)
