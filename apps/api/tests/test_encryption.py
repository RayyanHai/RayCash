"""Tests for the encryption layer.

These tests prove three properties that matter:
1. Encrypt → decrypt is the identity function.
2. Each encryption of the same plaintext produces different ciphertext
   (Fernet uses a random IV).
3. Key rotation works: a value encrypted with an old key decrypts after
   we've added a newer primary key.

If any of these break, something is very wrong with the security layer.
"""

import pytest
from cryptography.fernet import InvalidToken

from app.core.encryption import EncryptionService

# Two distinct, valid Fernet keys for testing. Generated specifically for
# this test file — never used for anything else.
KEY_A = "seg0_tP7w1k5ltGSGvYsOc78v0EvpXbArdt_tRsoBuU="
KEY_B = "mrvGIrcdViLba7zAm-TgOTi8WZjGmV0rE7l2jLgk9_A="


def test_encrypt_decrypt_roundtrip() -> None:
    svc = EncryptionService(primary_key=KEY_A)
    plaintext = "access-sandbox-abc-123"
    ciphertext = svc.encrypt(plaintext)
    assert ciphertext != plaintext
    assert svc.decrypt(ciphertext) == plaintext


def test_each_encryption_produces_unique_ciphertext() -> None:
    """Same plaintext should encrypt to DIFFERENT ciphertext each time.

    This is what makes encrypted columns non-queryable by value, but
    it's also what makes the encryption secure against pattern analysis.
    """
    svc = EncryptionService(primary_key=KEY_A)
    plaintext = "secret"
    a = svc.encrypt(plaintext)
    b = svc.encrypt(plaintext)
    assert a != b
    assert svc.decrypt(a) == plaintext
    assert svc.decrypt(b) == plaintext


def test_decrypt_fails_with_wrong_key() -> None:
    """A value encrypted with one key cannot be decrypted with another.

    InvalidToken is the expected, safe failure mode.
    """
    encrypter = EncryptionService(primary_key=KEY_A)
    wrong = EncryptionService(primary_key=KEY_B)

    ciphertext = encrypter.encrypt("secret")
    with pytest.raises(InvalidToken):
        wrong.decrypt(ciphertext)


def test_key_rotation_old_key_still_decrypts() -> None:
    """After rotating to a new primary, old data still decrypts.

    This is the whole reason we built MultiFernet-based rotation: we
    can introduce a new key without re-encrypting every existing row
    in a single shot.
    """
    # Original config: KEY_A is primary.
    original = EncryptionService(primary_key=KEY_A)
    ciphertext_under_a = original.encrypt("legacy-value")

    # Rotated config: KEY_B is now primary, KEY_A kept for reads.
    rotated = EncryptionService(primary_key=KEY_B, old_keys=[KEY_A])

    # Old ciphertext still decrypts.
    assert rotated.decrypt(ciphertext_under_a) == "legacy-value"

    # New encryptions use KEY_B.
    new_ciphertext = rotated.encrypt("new-value")
    # An EncryptionService that only knows KEY_A can't read the new value.
    only_a = EncryptionService(primary_key=KEY_A)
    with pytest.raises(InvalidToken):
        only_a.decrypt(new_ciphertext)


def test_encrypt_requires_string() -> None:
    svc = EncryptionService(primary_key=KEY_A)
    with pytest.raises(TypeError):
        svc.encrypt(12345)  # type: ignore[arg-type]


def test_empty_primary_key_rejected() -> None:
    with pytest.raises(ValueError, match="primary"):
        EncryptionService(primary_key="")
