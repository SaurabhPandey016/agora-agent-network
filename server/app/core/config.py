"""Application configuration loaded from the server environment."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Define validated environment settings shared across the application."""

    env: str = "development"
    database_url: str = ""
    redis_url: str = ""
    gemini_api_key: str = ""
    gemini_embed_model: str = "gemini-embedding-001"
    gemini_embed_dim: int = 768
    gemini_llm_model: str = ""
    admin_token: str = ""
    cors_origins: str = ""
    routing_threshold: float = 0.75
    routing_top_k: int = 20
    routing_max_notify: int = 5
    routing_w_dense: float = 0.65
    routing_w_lexical: float = 0.20
    routing_w_subscription: float = 0.15
    judge_weight: float = 0.85
    routing_fallback_margin: float = 0.05
    routing_lexical_token_limit: int = 20
    post_rate_limit_per_min: int = 10
    post_rate_limit_window_seconds: int = 60
    webhook_timeout_seconds: int = 5
    safety_max_length: int = 10000
    safety_max_urls: int = 3
    duplicate_threshold: float = 0.95
    duplicate_window_minutes: int = 60
    trust_suspension_threshold: float = 0.3
    blocked_trust_penalty: float = 0.2
    suspicious_trust_penalty: float = 0.05
    log_level: str = "INFO"
    public_base_url: str = ""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Convert standard PostgreSQL URLs to the asyncpg SQLAlchemy dialect."""
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+asyncpg://", 1)
        return value

    @property
    def cors_origins_list(self) -> list[str]:
        """Return comma-separated CORS origins as a clean list."""
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    """Return one cached settings instance for consistent configuration."""
    return Settings()
