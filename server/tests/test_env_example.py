"""Test that example environment variables match Settings."""

from pathlib import Path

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
