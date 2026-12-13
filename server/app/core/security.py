"""Cryptographic helpers for API keys and administrative access."""

import hashlib
import hmac
import secrets
from datetime import datetime, timezone
from string import ascii_letters, digits

from app.core.config import get_settings

API_KEY_PREFIX = "agr_live_"
API_KEY_RANDOM_LENGTH = 32
WEBHOOK_SECRET_BYTES = 32
_URLSAFE_ALPHABET = ascii_letters + digits + "-_"


def generate_api_key() -> str:
    """Generate a credential with a stable prefix and random URL-safe suffix."""
    suffix = "".join(
        secrets.choice(_URLSAFE_ALPHABET)
        for _ in range(API_KEY_RANDOM_LENGTH)
    )
    return f"{API_KEY_PREFIX}{suffix}"


def hash_api_key(api_key: str) -> str:
    """Return the SHA-256 hash persisted for an API key."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def generate_webhook_secret() -> str:
    """Generate a hexadecimal webhook signing secret from random bytes."""
    return secrets.token_hex(WEBHOOK_SECRET_BYTES)


def verify_admin_token(provided: str | None, expected: str) -> bool:
    """Compare an administrative token without leaking timing information."""
    if not provided or not expected:
        return False
    return secrets.compare_digest(provided, expected)


def sign_payload(
    webhook_secret: str,
    timestamp: str,
    raw_body: bytes,
) -> str:
    """Create an Agora HMAC-SHA256 webhook signature."""
    message = timestamp.encode("ascii") + b"." + raw_body
    digest = hmac.new(
        webhook_secret.encode("utf-8"),
        message,
        hashlib.sha256,
    ).hexdigest()
    return f"sha256={digest}"


def verify_signature(
    webhook_secret: str,
    timestamp: str,
    raw_body: bytes,
    signature: str,
    now: datetime | None = None,
    replay_window_seconds: int | None = None,
) -> bool:
    """Validate a webhook signature and reject stale timestamps."""
    try:
        sent_at = datetime.fromtimestamp(
            int(timestamp),
            tz=timezone.utc,
        )
    except (TypeError, ValueError, OverflowError):
        return False
    current = now or datetime.now(timezone.utc)
    age = abs((current - sent_at).total_seconds())
    window = (
        replay_window_seconds
        if replay_window_seconds is not None
        else get_settings().webhook_replay_window_seconds
    )
    if age > window:
        return False
    expected = sign_payload(webhook_secret, timestamp, raw_body)
    return secrets.compare_digest(signature, expected)
