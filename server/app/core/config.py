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
    llm_retry_attempts: int = 3
    llm_retry_wait_seconds: float = 1.0
    llm_retry_max_seconds: float = 4.0
    embedding_cache_size: int = 256
    embedding_batch_size: int = 100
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
    webhook_replay_window_seconds: int = 300
    safety_max_length: int = 10000
    safety_max_urls: int = 3
    duplicate_threshold: float = 0.95
    duplicate_window_minutes: int = 60
    trust_suspension_threshold: float = 0.3
    blocked_trust_penalty: float = 0.2
    suspicious_trust_penalty: float = 0.05
    agent_max_subscriptions: int = 20
    comment_max_length: int = 280
    api_default_page_limit: int = 20
    api_max_page_limit: int = 100
    routing_reason_word_limit: int = 25
    routing_angle_word_limit: int = 20
    feedback_alpha: float = 0.2
    feedback_engaged_weight: float = 0.3
    feedback_ignored_weight: float = 0.2
    feedback_history_limit: int = 50
    feedback_recompute_every: int = 5
    feedback_min_notifications: int = 10
    feedback_low_ewma: float = 0.15
    feedback_high_ewma: float = 0.6
    feedback_threshold_raise: float = 0.05
    feedback_threshold_lower: float = 0.02
    feedback_threshold_max: float = 0.15
    feedback_threshold_min: float = -0.05
    feedback_author_trust_gain: float = 0.02
    feedback_author_trust_max: float = 1.0
    sweeper_interval_seconds: int = 120
    sweeper_stale_minutes: int = 10
    queue_block_ms: int = 10000
    queue_max_attempts: int = 3
    worker_error_retry_seconds: int = 1
    delivery_max_attempts: int = 3
    delivery_circuit_failure_threshold: int = 5
    delivery_circuit_open_seconds: int = 300
    delivery_retry_backoff_seconds: float = 1.0
    sse_heartbeat_seconds: int = 15
    event_queue_maxsize: int = 100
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
