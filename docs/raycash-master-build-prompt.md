# RayCash — Master Build Prompt (for Claude Code)

> Single source of truth for the next build cycle. Read this **entirely** before writing any code.
> The build is designed to run as **multiple agents in parallel** — see §10. Do not start parallel work until the Contract (§4) is locked and committed.

---

## 0. How to use this document

1. Read the whole thing first. Do not skim.
2. **Phase 0 (one agent, sequential):** implement and commit the Contract in §4 — DB models, Pydantic schemas, compute-function *signatures/stubs*, API endpoint shapes, and the mirrored frontend types. Nothing else.
3. Once the Contract is committed and frozen, **fan out** into the parallel tracks in §10. Each track owns a disjoint set of files.
4. A single **lead agent** owns the Contract and the integration passes. Sub-agents code against the frozen Contract and never edit it; if a track needs a Contract change, it pauses and asks the lead.
5. Ask the human before any irreversible action (force-push, history rewrite, dropping tables/data, deleting branches).

---

## 1. Project context

**RayCash** is a personal finance app for a single user (extensible to many later). It pulls bank transactions via Plaid, stores them, and exposes an AI agent that answers questions grounded in that data. The goal of this cycle is to evolve it from "transactions + chatbot" into a **personalized financial copilot for college students**: budgets, savings goals, recurring-cost tracking, charts, a guided onboarding, and a proactive weekly agent that nudges the user when they drift off track.

### Current state (already built — do not break)
- **Backend:** FastAPI + Postgres. Endpoints under `app/api/`: `plaid.py`, `transactions.py`, `users.py`, `agent.py`. Services under `app/services/`: `plaid.py`, `plaid_mock.py`, `transactions.py`, `agent.py`, `agent_tools.py`, `audit.py`, `webhook_verifier.py`. Models: `user.py`, `item.py`, `transaction.py`, `audit.py`. Alembic migrations in `alembic/`.
- **Existing agent:** a working tool-use loop over Claude with **SSE streaming** to the frontend. Tools today: `get_transactions`, `get_spending_by_category`, `get_monthly_summary`, all scoped to `user_id`. **This must keep working at every step.**
- **Frontend:** Next.js + TypeScript + shadcn/ui. Dashboard at `app/dashboard/` with `_components/`: `Dashboard.tsx`, `TransactionTable.tsx`, `LinkedAccounts.tsx`, `PlaidLinkButton.tsx`, `AgentChat.tsx` (the SSE chat client).
- **Security posture to preserve:** every data query is scoped by `user_id`; Plaid tokens are encrypted (Fernet); webhooks are verified (`webhook_verifier.py`). Maintain all of this in new code.

### Tooling / conventions
- **Python:** managed with `uv` (`uv.lock`, `pyproject.toml`). Use `uv` for deps and running.
- **DB migrations:** **Alembic**. Every schema change ships with a migration. Never edit the DB by hand.
- **Frontend:** **pnpm** (`pnpm-lock.yaml`, `pnpm-workspace.yaml`). Charts: **Recharts**. UI: existing **shadcn/ui** components in `components/ui/`.
- **Streaming:** keep the existing **SSE** pattern for any agent/AI responses.

### ⚠️ Repo layout gotcha (critical)
- The GitHub repo `RayyanHai/RayCash` tracks the **`frontend/` directory only**. `frontend/` is its own git clone (origin = HTTPS, pushes via the `gh` credential helper; SSH key auth is not configured in this environment).
- The **`backend/`, `docs/`, and monorepo root are NOT under version control yet.** Do not assume a single repo. If backend version control is wanted, treat it as a separate, explicit decision — ask first.
- When committing frontend changes, commit only intended files (a stray `README.md` boilerplate change has appeared before — verify the diff before committing).

---

## 2. Core philosophy — non-negotiables

1. **The deterministic layer is the source of truth. The AI interprets — it never invents a number.** Every figure an AI feature states (spent, remaining, projected, saved, required-weekly) is computed by the engine in §5 and passed *into* the model. The model's job is explanation, prioritization, tone, and judgment on fuzzy things (e.g. labeling an ambiguous merchant) — not arithmetic.
2. **Provider-agnostic LLM layer.** All model calls route through one client module (§8). Switching between direct-Anthropic and Azure Foundry is a config change, not a rewrite.
3. **Never break the working agent.** The existing SSE chat must function after every phase.
4. **`user_id` scoping on every query.** No new endpoint or tool may read another user's data. This is a security invariant.
5. **The engine is unit-tested.** Compute functions ship with tests (deterministic, no network, no LLM).
6. **Monthly period for MVP**, but design `period` as a field so weekly/biweekly can be added without a schema rewrite.
7. **Ask before destructive ops** (history rewrite, data deletion, permission changes).

---

## 3. Domain model decisions (locked)

- **A budget ≠ a goal.** They are separate models with different math.
  - **Budget** = a recurring *spending limit* on a category that resets each period ("≤ $300/month on food"). You want spend to stay **below** the limit.
  - **Goal** = a *savings target* that accumulates toward an amount, optionally by a deadline ("save $500 for spring break by March"). You want saved to climb **toward** the target.
- **Goal progress is tracked via explicit contributions** (a `GoalContribution` log), not derived from transactions. `saved = sum(contributions)`. Auto-derivation can be added later.

---

## 4. THE CONTRACT (Phase 0 — lock & commit before any parallel work)

This section defines the interfaces every track codes against. Implement as **models + schemas + stubs** first, commit, then freeze.

### 4.1 Database models (SQLAlchemy + Alembic migration)

```
Budget
  id              PK
  user_id         FK -> users.id, indexed, NOT NULL
  category        str            # matches transaction category taxonomy
  limit_amount    Decimal(12,2)
  period          str = "monthly"   # design for future: weekly/biweekly
  active          bool = True
  created_at / updated_at

Goal
  id              PK
  user_id         FK -> users.id, indexed, NOT NULL
  name            str
  target_amount   Decimal(12,2)
  deadline        date | null
  status          str = "active"    # active | achieved | archived
  created_at / updated_at

GoalContribution
  id              PK
  goal_id         FK -> goals.id, indexed, NOT NULL
  amount          Decimal(12,2)
  date            date
  note            str | null
  created_at

Profile  (extend existing user profile, or create 1:1 table if none exists)
  income_pattern        JSON | text   # sources, cadence, rough monthly amount
  nudge_aggressiveness  str = "weekly"   # off | weekly | daily-digest
  onboarded_at          datetime | null
  raw_onboarding        JSON | null      # raw answers, for later re-edit/debug
```

All money is `Decimal`, never float. All queries filter by `user_id` (Budget/Goal) or by ownership join (GoalContribution -> Goal -> user).

### 4.2 Compute-function signatures (stubs in Phase 0, real in §5)

```python
# app/services/finance_engine.py   (NEW, pure functions, no I/O, no LLM)

def compute_budget_status(budget, transactions, today) -> BudgetStatus
def compute_goal_status(goal, contributions, today) -> GoalStatus
def detect_recurring(transactions) -> list[RecurringCandidate]
def build_monthly_report(transactions, budgets, today) -> MonthlyReport
```

```
BudgetStatus      category, limit, spent, remaining, pct_used,
                  projected_end_of_period, status("under"|"warning"|"over")
GoalStatus        goal_id, name, target, saved, remaining, pct,
                  deadline, weeks_left, required_weekly, on_track(bool)
RecurringCandidate merchant, typical_amount, cadence_days, confidence, sample_count
MonthlyReport     period, totals_by_category, total_spent, vs_prior_month(delta + pct),
                  budgets: list[BudgetStatus], top_movers
```

### 4.3 API endpoints (FastAPI)

```
# Budgets
GET    /budgets                      -> list[BudgetStatus]   (computed)
POST   /budgets                      -> create
PATCH  /budgets/{id}                 -> update
DELETE /budgets/{id}                 -> soft-delete (active=false)

# Goals
GET    /goals                        -> list[GoalStatus]     (computed)
POST   /goals                        -> create
PATCH  /goals/{id}                   -> update
POST   /goals/{id}/contributions     -> add contribution
GET    /goals/{id}/contributions     -> list

# Reports & insight
GET    /reports/monthly?period=YYYY-MM     -> MonthlyReport
GET    /insights/recurring                 -> list[RecurringCandidate]
GET    /insights/forecast                  -> forecast payload (AI-narrated, §8)

# Onboarding
GET    /onboarding/state             -> progress + prefill suggestions (from Plaid history)
POST   /onboarding/step              -> persist a step's answers to real tables
POST   /onboarding/complete          -> set Profile.onboarded_at
```

Every endpoint requires the authenticated `user_id` and scopes all reads/writes to it.

### 4.4 Frontend types
Mirror §4.1–§4.3 in `frontend/lib/types.ts` (or existing types location). Frontend tracks code against these types and may use a mock fixture until the real API lands.

---

## 5. Deterministic engine spec (`finance_engine.py`)

- **`compute_budget_status`**: `spent` = sum of transactions in `category` within the current period. `remaining = limit - spent`. `projected_end_of_period = spent / days_elapsed * days_in_period`. `status`: `under` (<80% projected), `warning` (80–100%), `over` (>100%). The `projected` field flags overspend *before* it happens — this is the first forecast primitive.
- **`compute_goal_status`**: `saved = sum(contributions)`. `weeks_left` from `deadline` (null deadline -> `required_weekly = null`, `on_track = true` if not regressing). `required_weekly = (target - saved) / weeks_left`. `on_track` = current weekly contribution pace ≥ required.
- **`detect_recurring`**: group transactions by normalized merchant; a candidate is a merchant with ≥3 charges at roughly stable amount and a near-constant gap (~28–31 days, etc.). Return cadence + confidence. The user names/categorizes/confirms; the algorithm only proposes.
- **`build_monthly_report`**: totals by category for the period, total, delta vs. prior month, the per-budget `BudgetStatus` list, and `top_movers` (largest category deltas). Pure computation — this powers the "monthly report" button with no LLM.

All functions: pure, deterministic, fully unit-tested with fixture transactions. No DB or network access inside them — callers fetch data and pass it in.

---

## 6. Onboarding spec (the make-or-break flow)

**Principle:** onboarding is **not a separate data silo** — it is a guided first *write* to the same Budget / Goal / Profile tables the settings screens edit later. Completing it just sets `Profile.onboarded_at`. This makes "edit later" free.

**Two UX rules:** (a) **pre-fill from real Plaid data** wherever possible — never ask what the data already knows; (b) **skippable + resumable** — save partial progress, allow finishing later from settings.

Steps (each maps to a table):
1. **Income pattern** -> `Profile.income_pattern` (sources, cadence, rough monthly amount).
2. **Fixed commitments** -> seed budgets/recurring (rent, phone, subscriptions).
3. **Pick categories to budget** -> which `Budget` rows to create.
4. **Set limits** -> `Budget.limit_amount`, **pre-filled from the user's last 1–2 months of actual spend** ("you spent ~$340 on food last month — set that as the budget?").
5. **Goals** -> `Goal` + first `GoalContribution` (what you're saving for, target, deadline).
6. **Nudge aggressiveness** -> `Profile.nudge_aggressiveness` (off / weekly / daily-digest).

Backend: `/onboarding/state` returns progress + the Plaid-derived prefill suggestions; `/onboarding/step` persists each step; `/onboarding/complete` finalizes.

---

## 7. Frontend spec

**Information architecture — Insight vs. Archive:**
- **Insight** (forward-looking): budgets + progress, goals + pace, forecast, on-track/off-track alerts, trends.
- **Archive** (backward-looking): transaction history, monthly reports, search, "this time last year" style lookbacks.

**Components to build (Recharts + shadcn/ui):**
- Spending **over time** (line/area), with selectable range.
- Spending **by category** (bar or donut).
- **Calendar heatmap** of daily spend.
- **Budgets** view: per-category progress bars driven by `BudgetStatus` (color by `status`).
- **Goals** view: progress toward target, `required_weekly`, on-track indicator; add-contribution action.
- **Monthly report** view: the `MonthlyReport` payload, this-vs-prior, top movers.
- **Onboarding wizard** (multi-step, resumable, prefilled).
- **Settings** screens that edit the same records onboarding created.

Keep `AgentChat.tsx` as-is functionally; it stays the conversational entry point alongside these structured features (chat is one feature, not the product).

---

## 8. Azure + AI layer spec

### 8.1 LLM provider abstraction (do this before wiring Azure)
Create one client module (e.g. `app/services/llm_client.py`) that all model calls go through. It exposes a single `stream_messages(...)` / `create_message(...)` surface and selects the backend from config/env:
- `LLM_PROVIDER=anthropic` -> direct Anthropic endpoint (current behavior).
- `LLM_PROVIDER=azure_foundry` -> Azure Foundry endpoint.

Refactor the existing agent (`services/agent.py`) to call this client instead of the SDK/endpoint directly. Behavior must be unchanged when `LLM_PROVIDER=anthropic`.

### 8.2 Azure Foundry wiring
- Claude is available on **Microsoft Foundry** and the Azure integration **uses the same Messages API shape as Anthropic** (`/v1/messages` request/response identical). So this is an endpoint + auth + model-deployment-name swap, not a rewrite.
- Config via env only — never hardcode keys or model strings:
  ```
  LLM_PROVIDER=azure_foundry
  AZURE_FOUNDRY_ENDPOINT=...
  AZURE_FOUNDRY_API_KEY=...          # or Azure AD token auth
  AZURE_FOUNDRY_DEPLOYMENT=...       # the deployment name for the Claude model
  ```
- Acceptance test: existing SSE chat works end-to-end through Foundry with only env changes.

### 8.3 AI features (all grounded in §5 outputs)
- **Forecast narration** (`GET /insights/forecast`): the engine computes the projection; the model turns the numbers into a short, student-framed explanation and flags risk. The model receives the computed figures; it does not compute them.
- **Existing agent tools**: refactor `get_*` tools to call the `finance_engine` functions so chat answers match the dashboard exactly (one source of truth).

### 8.4 Proactive weekly agent (marquee feature)
- Runs on **Azure Functions (timer trigger)** on the user's `nudge_aggressiveness` cadence.
- Pipeline: timer fires -> call backend (or shared service) to run `compute_budget_status` / `compute_goal_status` for the user -> pass the computed numbers to Claude via the Foundry client -> generate a short nudge ("food is at 140% of budget with 9 days left; this risks your spring-break goal") -> send via **Resend** email.
- **Log every forecast/nudge and later compare to actuals** -> this is the evals story (accuracy over time), and it's a strong AI-engineering talking point.

### 8.5 Optional Azure surface (bonus, not required)
- **Key Vault** for Plaid/API secrets (fits the security posture).
- **Azure Database for PostgreSQL** as a managed swap for local Postgres.
- **Container Apps / App Service** to host the FastAPI backend.
- **Application Insights** for observability of agent runs.

---

## 9. Phases & Definition of Done

**Phase 0 — Contract** (§4). DoD: models + migration + schemas + engine stubs + endpoint stubs + frontend types, committed. Existing app still runs.

**Phase 1 — Deterministic backbone.** Implement `compute_budget_status`, `compute_goal_status`; real CRUD for budgets/goals/contributions. DoD: engine unit tests pass; endpoints return computed statuses; all scoped by `user_id`.

**Phase 2 — Onboarding + charts.** Wizard (prefilled, resumable) writing to real tables; settings screens; Recharts over-time + by-category + heatmap; budgets/goals UI. DoD: a fresh user can onboard from real Plaid data and see populated budgets/goals/charts.

**Phase 3 — Deterministic guided features.** `detect_recurring` + recurring/subscription UI; `build_monthly_report` + monthly report view. DoD: recurring charges auto-proposed and confirmable; monthly report shows this-vs-prior + top movers, no LLM involved.

**Phase 4 — Azure + AI layer.** LLM client abstraction; Foundry wiring; refactor agent tools onto the engine; forecast narration. DoD: existing chat works via Foundry with only env changes; forecast endpoint returns grounded, narrated output.

**Phase 5 — Proactive agent.** Azure Functions weekly job -> engine -> Claude via Foundry -> Resend email; forecast/nudge logging for evals. DoD: a scheduled run produces and sends a grounded nudge; runs are logged for later accuracy comparison.

Each phase must leave the app shippable and demoable.

---

## 10. Parallelization strategy (multi-agent)

**The enabling rule: lock the Contract (§4) first, then fan out into tracks with disjoint file ownership.** Sub-agents code against the frozen Contract; only the lead agent edits it.

### After Phase 0 commits, run these tracks in parallel:

| Track | Owns (files/dirs) | Builds | Depends on |
|------|-------------------|--------|------------|
| **A — Engine** | `app/services/finance_engine.py`, `tests/test_finance_engine.py` | §5 compute functions + unit tests | Contract only |
| **B — API/DB** | `app/api/budgets.py`, `app/api/goals.py`, `app/api/reports.py`, `app/api/onboarding.py`, Alembic migration, related services | endpoints, persistence, Plaid prefill query | Contract; consumes A's signatures (stubs OK until A lands) |
| **C — Dashboard FE** | `frontend/app/dashboard/_components/` charts + budgets/goals views, `frontend/lib/types.ts` | Recharts, budget/goal UI, monthly report view | Contract types; mock fixtures until B lands |
| **D — Onboarding FE** | `frontend/app/onboarding/**` + settings screens | wizard, settings | Contract types; mock `/onboarding/*` until B lands |
| **E — LLM/Azure** | `app/services/llm_client.py`, agent refactor, Foundry config, Functions skeleton | provider abstraction, Foundry wiring, weekly-job scaffold | Contract; independent of finance UI |

**Coordination rules for sub-agents:**
- Disjoint ownership: a track edits only its files. If two tracks need the same file, that file belongs to the lead and changes go through the lead.
- The Contract is frozen during parallel work. A track needing a Contract change pauses and requests it from the lead; the lead updates §4 + the shared types, commits, and notifies tracks.
- Tracks blocked on another track's real code **mock against the Contract** and proceed (C/D mock the API; B stubs the engine). Swap mocks for real wiring in the integration pass.
- Mind the repo split (§1): frontend tracks (C, D) commit to the `RayCash` frontend repo; backend tracks (A, B, E) are not yet versioned — coordinate with the human before initializing backend VCS.

**Dispatch:** the lead agent should spawn one sub-agent per track via the Task tool, or the human can run tracks in separate **git worktrees** for true isolation. Sequence the dependent bits last:
1. Phase 0 (lead, alone).
2. Parallel: A, B, C, D, E.
3. Integration pass (lead): wire FE to real API, run end-to-end, confirm existing agent + Foundry path both work.
4. AI features (depends on A + E): forecast narration, then the Phase 5 weekly job.

---

## 11. Guardrails recap — what NOT to do

- Do **not** let any AI feature output a number the engine didn't compute.
- Do **not** break the existing SSE agent at any point.
- Do **not** drop `user_id` scoping anywhere.
- Do **not** use floats for money — `Decimal` only.
- Do **not** hardcode API keys or model/deployment strings — env only.
- Do **not** edit the Contract from a sub-agent — route through the lead.
- Do **not** assume one repo — `frontend/` is the only versioned tree today.
- Do **not** perform irreversible git/DB actions (force-push, history rewrite, data/table deletion, permission changes) without asking the human first.
- Verify diffs before committing frontend changes (watch for stray boilerplate files).
