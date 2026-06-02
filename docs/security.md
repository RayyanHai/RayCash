# Security Model

> This document captures the full threat model and security decisions for the project. It is a working document — entries are added as decisions are made.

## In scope

The threats this project is designed to defend against:

- **Compromise of the database backup or dump.** Plaid `access_tokens` are encrypted at the application layer before being persisted, so a stolen database alone does not yield usable bank credentials.
- **Accidental secret commits.** A pre-commit hook scans for high-entropy strings and known secret formats. `.env` files are gitignored. `.env.example` documents shape only.
- **Webhook spoofing.** All Plaid webhooks are signature-verified before any side effect is performed.
- **Sensitive data leaking into logs.** Structured logging with explicit redaction; tokens, full transaction descriptions, and personally identifying fields are never logged at info level.
- **Replay of authenticated requests.** [TODO — document the approach once auth is in.]

## Out of scope

Explicit non-goals. This is a personal tool, not a regulated platform:

- **PCI compliance.** No card data is stored; Plaid handles the bank-side authentication.
- **Multi-tenant isolation.** Single-user system. Database-level row security is not implemented.
- **DDoS protection.** Behind Railway/Vercel's default protections; not separately hardened.
- **Compliance audits.** No SOC2, no formal pen test. This is an explicit limitation, called out so the gap is acknowledged rather than hidden.

## Encryption details

[TODO — fill in during Phase 0 implementation.]

## Secret management

[TODO — fill in during Phase 0 implementation.]

## Logging policy

[TODO — fill in during Phase 0 implementation.]

## Webhook verification

[TODO — fill in during Phase 1 implementation.]
