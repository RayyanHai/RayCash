# Dev log — Phase 0: Foundation

> Date: 2026-05-23
> Phase: 0 — Security foundation
> Time spent: ~[fill in]

## What I built today

- Backend project skeleton: FastAPI + Postgres + Alembic + uv.
- Type-safe settings via pydantic-settings.
- Field-level encryption layer (Fernet + custom SQLAlchemy column type).
- Structured logging with sensitive-field redaction (structlog).
- Audit log model and service.
- Health endpoints.
- Encryption + logging tests.
- Pre-commit hooks (ruff, detect-secrets).
- Two ADRs documenting the encryption and logging choices.

## What broke / what I learned

[Fill in as you go. Examples of things worth capturing:]

- Hit any Docker networking issue on first `compose up`?
- Did Alembic's autogenerate produce something weird the first time?
- Did `uv` confuse you anywhere?
- Did the encryption tests catch anything you didn't expect?

## Decisions made

- **Encryption layer before any data to encrypt.** Building the primitive
  first means I never have to "go back and add encryption" later. The pattern
  is: store sensitive values as `EncryptedString(500)`, the column type
  handles the rest. ADR-0002.
- **structlog over stdlib logging.** Event-name-first idiom + redaction
  processor. ADR-0003.
- **Audit log uses an allowlist of event names.** Forces every new sensitive
  event to be declared explicitly rather than typo'd inline. Small thing,
  catches real bugs.
- **Single-user but multi-user-ready data model.** User model exists, foreign
  keys from day one. The cost is small now; the cost of retrofitting later
  is large.

## What I'm not doing yet

- No auth. Single user, hardcoded for now.
- No Plaid integration. Phase 1.
- No frontend. Phase 2.
- No deployment. Local-only for the moment.

## Stories I can now tell in interviews

- "I built the encryption layer before I had anything to encrypt. The
  first thing my app did was round-trip a fake test token through it.
  By the time I integrated Plaid, the security primitives were already
  in place and tested."
- "I made the encryption layer support key rotation from day one, because
  retrofitting rotation into a system that has live encrypted data is
  much harder than building it in upfront."
- "Sensitive-field redaction in logs is implemented as a structlog
  processor matching on key names, not content. Key-name matching is
  reliable; content scanning is whack-a-mole."

## Tomorrow / next session

- [ ] Actually walk through SETUP.md end-to-end on a fresh checkout to
      verify it works.
- [ ] Generate the first Alembic migration with `--autogenerate` and
      apply it.
- [ ] Write the README's "Security" section with hindsight now that I
      know what I actually built.
- [ ] Start Phase 1: Plaid sandbox integration.

---

## Dev log template (copy this for future entries)

```
# Dev log — [Day N or feature name]

> Date: YYYY-MM-DD
> Phase: [N — name]
> Time spent: ~

## What I built today

-

## What broke / what I learned

-

## Decisions made

-

## Stories I can now tell in interviews

-

## Tomorrow / next session

- [ ]
```
