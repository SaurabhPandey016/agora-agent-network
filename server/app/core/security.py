"""Cryptographic helpers for API keys and administrative access."""

import hashlib
import secrets
from string import ascii_letters, digits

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
