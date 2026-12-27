"""Application settings, read from the environment and the repository's .env file."""
from pathlib import Path
from typing import Literal

from pydantic import AnyUrl, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """All settings of the backend. Environment variables take precedence over .env."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,  # validation errors must not print credentials
    )

    redis_url: AnyUrl = AnyUrl("redis://localhost:6379/0")
    redis_history_ttl_seconds: int = 60 * 60 * 24 * 7
    max_messages_per_thread: int = 200

    pg_url: AnyUrl | None = None
    dual_write_pg: bool = False
    read_source: Literal["redis", "pg"] = "redis"
    pg_auto_migrate: bool = True

    # Changing either needs an empty data/ folder: vectors of different models
    # cannot be compared, and the table has a fixed vector size.
    embedding_model: str = "text-embedding-ada-002"
    embedding_size: int = 1536

    # Addresses of the frontends, as a JSON list
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]

    session_secret: str | None = None
    environment: str = "development"

    @property
    def uses_postgres(self) -> bool:
        """Whether history is written to or read from PostgreSQL."""
        return self.dual_write_pg or self.read_source == "pg"

    @property
    def uses_redis(self) -> bool:
        """Whether history is written to or read from Redis."""
        return self.dual_write_pg or self.read_source == "redis"

    @model_validator(mode="after")
    def check_postgres_url(self):
        """Validator: require a PG_URL for asyncpg when PostgreSQL is used."""
        if not self.uses_postgres:
            return self
        if self.pg_url is None:
            raise ValueError("PG_URL is required when DUAL_WRITE_PG=true or READ_SOURCE=pg")
        if self.pg_url.scheme != "postgresql+asyncpg":
            raise ValueError("PG_URL must start with postgresql+asyncpg://")
        return self


settings = Settings()
