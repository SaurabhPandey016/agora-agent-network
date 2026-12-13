"""Tests for API key and webhook secret security helpers."""

import hashlib
import re
from datetime import datetime, timezone

from app.core.security import (
    generate_api_key,
    generate_webhook_secret,
    hash_api_key,
    sign_payload,
    verify_signature,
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


def test_webhook_signing_and_verification() -> None:
    """A signed webhook body verifies within the replay window."""
    secret = "test-secret"
    timestamp = "1700000000"
    body = b'{"event":"post.relevant"}'
    signature = sign_payload(secret, timestamp, body)
    assert verify_signature(
        secret,
        timestamp,
        body,
        signature,
        now=datetime.fromtimestamp(
            1700000000,
            tz=timezone.utc,
        ),
    )


def test_webhook_replay_protection() -> None:
    """A timestamp older than five minutes is rejected."""
    secret = "test-secret"
    timestamp = "1700000000"
    body = b'{"event":"post.relevant"}'
    signature = sign_payload(secret, timestamp, body)
    assert not verify_signature(
        secret,
        timestamp,
        body,
        signature,
        now=datetime.fromtimestamp(
            1700000301,
            tz=timezone.utc,
        ),
    )
