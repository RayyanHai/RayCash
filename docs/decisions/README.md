# Architecture Decision Records

This folder captures the non-trivial decisions made during the build. Each ADR documents *one* decision: what was decided, what alternatives were considered, and what tradeoffs were accepted.

ADRs are not exhaustive. Routine choices ("use React Query for data fetching") don't get one. The bar is: would another engineer reasonably ask "why did you do it that way?" If yes, write an ADR.

## Index

| # | Title | Status |
|---|---|---|
| [0001](./0001-tech-stack.md) | Tech stack selection | Accepted |
| [0002](./0002-encryption.md) | Field-level encryption for Plaid access tokens | Accepted |
| [0003](./0003-logging.md) | Structured logging with sensitive-field redaction | Accepted |
| 0004 | Categorization approach (Plaid taxonomy + LLM correction) | TODO |
| 0005 | Agent tool design | TODO |

## Writing a new ADR

Copy [`template.md`](./template.md) and number it sequentially. Keep it short — 200 to 400 words is the sweet spot.

## Status values

- **Proposed** — under consideration
- **Accepted** — decision made, currently in effect
- **Superseded by ADR-XXXX** — replaced by a later decision
- **Deprecated** — no longer in effect, kept for historical context
