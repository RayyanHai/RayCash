"""Custom SQLAlchemy column type for transparently encrypted strings.

Why this exists:
- We could encrypt/decrypt manually at every read/write site, but that
  guarantees someone will forget eventually.
- A custom TypeDecorator pushes encryption to the column level, so
  `account.access_token = "abc"` and `account.access_token` Just Work
  while the value at rest in Postgres is ciphertext.

How it works:
- `process_bind_param` runs on the way IN to the DB (encrypt).
- `process_result_value` runs on the way OUT of the DB (decrypt).
- The underlying column is `String` (or `Text`); ciphertext is URL-safe base64.

Important caveats:
- Encrypted columns can't be queried directly by value. WHERE access_token = 'abc'
  won't work, because each encryption produces a different ciphertext.
- The encryption service has to be available when the column is used. We
  fetch it lazily from settings to avoid import-time coupling.
"""

from typing import Any

from sqlalchemy import String, Text
from sqlalchemy.types import TypeDecorator

from app.core.config import get_settings
from app.core.encryption import get_encryption_service


class EncryptedString(TypeDecorator):
    """A string column that is encrypted at rest.

    Use it in a model like a normal column:

        class PlaidItem(Base):
            access_token: Mapped[str] = mapped_column(EncryptedString(500))

    The `length` argument is the length of the CIPHERTEXT column, not the
    plaintext. Fernet ciphertext is roughly 1.3x the plaintext size plus
    overhead, so size generously.
    """

    impl = String
    cache_ok = True  # safe for the SQLAlchemy type cache

    def __init__(self, length: int = 500, **kwargs: Any) -> None:
        super().__init__(length=length, **kwargs)

    def process_bind_param(self, value: str | None, dialect: Any) -> str | None:
        if value is None:
            return None
        return get_encryption_service(get_settings()).encrypt(value)

    def process_result_value(self, value: str | None, dialect: Any) -> str | None:
        if value is None:
            return None
        return get_encryption_service(get_settings()).decrypt(value)


class EncryptedText(EncryptedString):
    """Same as EncryptedString but backed by TEXT for unbounded length."""

    impl = Text
