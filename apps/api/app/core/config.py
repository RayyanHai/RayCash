"""Application settings.

All environment variables are loaded and validated here. The rest of the app
imports `settings` and reads typed attributes — never `os.getenv` directly.

Loading happens at import time. If required vars are missing, the app refuses
to start. This is intentional: better to crash immediately than to silently
run with broken config.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, PostgresDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    Notes on SecretStr: pydantic's SecretStr type prevents the value from
    being printed in logs, repr output, or error messages. You call
    `.get_secret_value()` to access the underlying string. This is a small
    but real defense against accidentally leaking secrets in stack traces.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # ignore unrelated env vars (e.g. system PATH)
    )

    # --- App ---
    app_env: Literal["local", "test", "staging", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # --- Database ---
    database_url: PostgresDsn = Field(
        default="postgresql+asyncpg://app:localdev_password_change_me@localhost:5432/raycash"
    )

    # Alembic needs a sync driver, derive it from the async URL.
    @property
    def sync_database_url(self) -> str:
        return str(self.database_url).replace("+asyncpg", "+psycopg")

    # --- Encryption ---
    # Primary key used to encrypt new values. Required.
    fernet_key: SecretStr

    # Optional list of older keys for decryption only.
    # Comma-separated when set via env var.
    # Lets you rotate keys without re-encrypting everything at once.
    fernet_old_keys: str = ""

    @property
    def fernet_old_keys_list(self) -> list[str]:
        if not self.fernet_old_keys:
            return []
        return [k.strip() for k in self.fernet_old_keys.split(",") if k.strip()]

    # --- Plaid ---
    # Empty defaults so the app can boot without Plaid credentials (e.g. for
    # tests that don't touch Plaid). Endpoints that actually call Plaid
    # raise at request time if these aren't set — see app/services/plaid.py.
    plaid_client_id: str = ""
    plaid_secret: SecretStr = SecretStr("")
    plaid_env: Literal["sandbox", "development", "production", "mock"] = "mock"

    # --- Anthropic ---
    # Empty default so the app boots without a key. Endpoints that call the
    # agent check at request time and return a clear error if unset.
    anthropic_api_key: SecretStr = SecretStr("")

    # --- LLM provider selection ---
    # "anthropic" (default) uses the Anthropic SDK directly.
    # "azure_foundry" routes calls through Azure Foundry using httpx with the
    # identical Anthropic Messages API shape (different base URL + auth only).
    llm_provider: Literal["anthropic", "azure_foundry"] = "anthropic"

    # --- Azure Foundry (only required when llm_provider=azure_foundry) ---
    azure_foundry_endpoint: str = ""           # e.g. https://<resource>.services.ai.azure.com
    azure_foundry_api_key: SecretStr = SecretStr("")
    azure_foundry_deployment: str = ""         # the Claude model deployment name

    # --- Resend (Phase 5 — weekly nudge emails) ---
    resend_api_key: SecretStr = SecretStr("")
    # Sender address. Resend's shared onboarding@resend.dev works without
    # domain verification (dev/test only). Use a verified domain in prod.
    nudge_from_email: str = "onboarding@resend.dev"


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor.

    Use this in FastAPI dependency injection:
        from fastapi import Depends
        from app.core.config import get_settings

        @router.get("/")
        async def handler(settings: Settings = Depends(get_settings)):
            ...

    The cache means env loading happens once, not on every request.
    """
    return Settings()  # type: ignore[call-arg]


# Module-level shortcut for non-FastAPI code (e.g. Alembic, scripts).
settings = get_settings()
