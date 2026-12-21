"""Application settings, loaded from environment variables.

Every setting has a safe default, so the app starts with no configuration.
Variables use the TRUSTDESK_ prefix (for example TRUSTDESK_LOG_LEVEL), and a
local `.env` file is read if present. `.env` is git-ignored; copy `.env.example`.
"""

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TRUSTDESK_",
        env_file=".env",
        extra="ignore",
        # Docker Compose passes an unset variable as an empty string. Treat that
        # as "not set", so an empty key fails clearly instead of sending "Bearer ".
        env_ignore_empty=True,
    )

    app_name: str = "TrustDesk"
    environment: str = "local"
    log_level: str = "INFO"
    # Postgres connection string. Needed for migrations; the API does not use it yet.
    database_url: str | None = None
    # Secret used to sign access tokens (HS256). No default: a signing key must
    # never come from a file that is committed to the repository.
    jwt_secret: str | None = None

    # Model gateway. Keys use the providers' own variable names and are never
    # given a default. `fake` needs no key, so tests and CI never call out.
    llm_provider: str = "fake"  # fake | anthropic | groq | xai
    llm_model: str = "fake-model"
    llm_timeout_s: float = 30.0
    llm_max_retries: int = 3
    # Hard cap for one run (one question). Small on purpose.
    llm_run_token_cap: int = 20_000
    llm_run_usd_cap: float = 0.25
    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    groq_api_key: SecretStr | None = Field(default=None, validation_alias="GROQ_API_KEY")
    # xAI's own name is XAI_API_KEY; GROK_API_KEY is accepted too, since that is
    # the name people tend to guess. If both are set, XAI_API_KEY wins.
    xai_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("XAI_API_KEY", "GROK_API_KEY")
    )
    xai_base_url: str = "https://api.grok.com/v1"


def get_settings() -> Settings:
    return Settings()
