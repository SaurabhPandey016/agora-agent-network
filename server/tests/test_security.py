"""Tests for API key and webhook secret security helpers."""

import hashlib
import re

from app.core.security import (
    generate_api_key,
    generate_webhook_secret,
    hash_api_key,
)


def test_api_key_generation_and_hashing() -> None:
    """API keys must have the required format and SHA-256 hash."""
    api_key = generate_api_key()
    assert re.fullmatch(r"agr_live_[A-Za-z0-9_-]{32}", api_key)
    assert hash_api_key(api_key) == hashlib.sha256(
        api_key.encode("utf-8")
    ).hexdigest()


def test_webhook_secret_is_32_random_bytes_hex() -> None:
    """Webhook secrets must contain 64 hexadecimal characters."""
    secret = generate_webhook_secret()
    assert re.fullmatch(r"[0-9a-f]{64}", secret)
