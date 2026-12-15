# ADR-0002: Field-level encryption for Plaid access tokens

**Status:** Accepted
**Date:** 2026-05-23

## Context

Plaid `access_token` values are long-lived credentials that grant API access to a user's bank account. Storing them in the database as plain text means a database backup, dump, or read-replica leak would yield usable bank credentials. Even though this is a single-user personal project, the security posture is the headline story and needs to be defensible.

The question is *where* to draw the encryption boundary: at the disk (Postgres TDE), at the column (pgcrypto), or at the application layer.

## Decision

Application-layer field-level encryption using Fernet (from the `cryptography` library), accessed transparently via a custom SQLAlchemy `EncryptedString` column type. Multi-key configuration via `MultiFernet` to support key rotation.

## Alternatives considered

- **Disk-level encryption (TDE / encrypted EBS volumes).** Protects against physical disk theft but not against a logical compromise (stolen credentials, SQL injection, leaked backup file). Useful but not sufficient on its own, and managed Postgres providers handle this by default. Not the right answer to the threat I'm trying to defend against.
- **Postgres `pgcrypto` extension.** Encryption happens in the DB, so the encryption key has to live in the DB (or be passed in queries, which puts it in logs and prepared statement caches). Pulls the key inside the trust boundary I'm trying to put it outside of. Also harder to test from the application side.
- **Plain Fernet without a custom column type.** Works, but requires every read/write site to remember to call `encrypt` and `decrypt`. Eventually someone forgets, and the bug is silent (writes plaintext to the DB). Pushing it to the column type makes encryption the default and decryption automatic.
- **AES-GCM directly.** Theoretically more flexible (authenticated encryption with associated data) but easy to misuse — IV reuse, key derivation mistakes. Fernet wraps AES-128-CBC + HMAC-SHA256 in an opinionated package designed to be hard to misuse. The right tradeoff for this project.

## Consequences

- Encrypted columns cannot be queried by value. We can't `WHERE access_token = ?`; we have to fetch by another column (like `item_id`) and decrypt in application code. Acceptable for tokens because they're never queried by value in practice.
- Ciphertext is ~1.3x the size of plaintext plus overhead. Plaid `access_token` values are short (~40 chars), so this isn't a problem. Column sized at 500 chars for headroom.
- Losing the Fernet key means losing access to all encrypted data — there's no recovery mechanism. Mitigation: the key lives in environment variables and is documented as "treat like a password." For production deployment, key would live in a managed secret store (Railway/Vercel env vars at minimum; KMS/Vault in a more mature setup).
- Key rotation requires keeping old keys around for decryption until all data is re-encrypted. The `FERNET_OLD_KEYS` env var supports this; the rotation playbook is documented in `docs/security.md`.
- Per-row encryption is more CPU per query than a single bulk decrypt. Negligible at this scale.

## Notes

- The custom column type is implemented as a `TypeDecorator` in `apps/api/app/db/types.py`.
- Encryption layer is tested in `apps/api/tests/test_encryption.py`, including the rotation behavior.
- Audit log entries record decryption events but never include the decrypted value.
