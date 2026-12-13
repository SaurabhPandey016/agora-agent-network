"""Test that example environment variables match Settings."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_env_example_matches_settings() -> None:
    """Every settings field has an example environment entry."""
    env_path = Path(__file__).resolve().parents[1] / ".env.example"
    keys = {
        line.split("=", 1)[0]
        for line in env_path.read_text("utf-8").splitlines()
        if line and not line.startswith("#") and "=" in line
    }
    settings_keys = {
        field.upper()
        for field in Settings.model_fields
    }
    assert keys == settings_keys


def test_client_environment_example_keeps_admin_token_server_side() -> None:
    """Keep only the API URL public and avoid public admin-token names."""
    env_path = (
        Path(__file__).resolve().parents[2]
        / "client"
        / ".env.local.example"
    )
    keys = {
        line.split("=", 1)[0]
        for line in env_path.read_text("utf-8").splitlines()
        if line and not line.startswith("#") and "=" in line
    }
    assert keys == {"NEXT_PUBLIC_API_URL", "ADMIN_TOKEN"}


def test_supabase_sslmode_is_normalized_for_asyncpg() -> None:
    """Accept the SSL query parameter Supabase supplies in connection URLs."""
    settings = Settings(
        database_url=(
            "postgresql://user:pass@db.example:5432/postgres"
            "?sslmode=require"
        ),
        _env_file=None,
    )
    assert settings.database_url.startswith(
        "postgresql+asyncpg://user:pass@"
    )
    assert "ssl=require" in settings.database_url
    assert "sslmode=" not in settings.database_url


def test_embedding_dimension_matches_database_schema() -> None:
    """Reject dimensions incompatible with the fixed vector column."""
    with pytest.raises(ValidationError, match="GEMINI_EMBED_DIM must be 768"):
        Settings(gemini_embed_dim=384, _env_file=None)


def test_production_configuration_rejects_missing_service_settings() -> None:
    """Prevent a hosted API from starting with empty dependency settings."""
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(env="production", _env_file=None)
