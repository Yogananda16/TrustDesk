"""Application settings, loaded from environment variables.

Every setting has a safe default, so the app starts with no configuration.
Variables use the TRUSTDESK_ prefix (for example TRUSTDESK_LOG_LEVEL), and a
local `.env` file is read if present. `.env` is git-ignored; copy `.env.example`.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TRUSTDESK_",
        env_file=".env",
        extra="ignore",
    )

    app_name: str = "TrustDesk"
    environment: str = "local"
    log_level: str = "INFO"
    # Postgres connection string. Needed for migrations; the API does not use it yet.
    database_url: str | None = None
    # Secret used to sign access tokens (HS256). No default: a signing key must
    # never come from a file that is committed to the repository.
    jwt_secret: str | None = None


def get_settings() -> Settings:
    return Settings()
