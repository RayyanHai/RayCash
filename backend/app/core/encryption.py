"""Field-level encryption helper.

Why Fernet?
- Symmetric AES-128-CBC + HMAC-SHA256, packaged so you can't misuse it.
- Part of `cryptography` which is the standard Python crypto library.
- Designed by people who think about timing attacks and IV reuse so we
  don't have to.

Why key rotation support?
- Best practice for any system holding sensitive data: rotate keys
  periodically. Without rotation support baked in, rotation becomes a
  scary one-shot migration. With it, rotation is: add new key as primary,
  keep old key around for decryption, eventually drop old key after all
  data is re-encrypted by natural writes.

How to rotate (the playbook this design enables):
1. Generate a new key.
2. Set FERNET_KEY=<new>, FERNET_OLD_KEYS=<previous>.
3. Restart the app. New writes use the new key; old data still decrypts.
4. Optionally run a re-encryption job that reads + writes every encrypted
   row to migrate them to the new key.
5. Remove FERNET_OLD_KEYS once you're confident.
"""

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import Settings


class EncryptionService:
    """Encrypts and decrypts string values.

    Internally uses MultiFernet, which is Fernet's built-in mechanism for
    key rotation:
    - Encryption uses the FIRST key in the list.
    - Decryption tries each key in order until one works.
    """

    def __init__(self, primary_key: str, old_keys: list[str] | None = None) -> None:
        if not primary_key:
            raise ValueError("EncryptionService requires a primary Fernet key.")

        keys = [Fernet(primary_key.encode())]
        for old in old_keys or []:
            keys.append(Fernet(old.encode()))
        self._fernet = MultiFernet(keys)

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a string and return the ciphertext as a string.

        Fernet tokens are URL-safe base64, so they're safe to store in a
        text column without further encoding.
        """
        if not isinstance(plaintext, str):
            raise TypeError(f"encrypt() requires a str; got {type(plaintext).__name__}")
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt a ciphertext string.

        Raises InvalidToken if the value can't be decrypted with any of the
        configured keys. This is intentional: silent failures here would be
        a data-integrity disaster.
        """
        if not isinstance(ciphertext, str):
            raise TypeError(f"decrypt() requires a str; got {type(ciphertext).__name__}")
        try:
            return self._fernet.decrypt(ciphertext.encode()).decode()
        except InvalidToken:
            # Re-raise with context, but DON'T log the ciphertext.
            raise InvalidToken("Could not decrypt value with any configured key.") from None


def get_encryption_service(settings: Settings) -> EncryptionService:
    """Construct an EncryptionService from settings.

    Kept as a free function rather than a method on Settings so the
    encryption logic is independently testable.
    """
    return EncryptionService(
        primary_key=settings.fernet_key.get_secret_value(),
        old_keys=settings.fernet_old_keys_list,
    )
