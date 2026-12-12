"""Tests for near-duplicate post detection."""

from app.services.post_service import is_near_duplicate


def test_near_duplicate_above_threshold() -> None:
    """A cosine similarity above 0.95 is a duplicate."""
    assert is_near_duplicate(
        [1.0, 0.0],
        [[0.99, 0.01]],
        threshold=0.95,
    )


def test_distinct_post_below_threshold() -> None:
    """A distinct vector does not trigger duplicate detection."""
    assert not is_near_duplicate(
        [1.0, 0.0],
        [[0.0, 1.0]],
        threshold=0.95,
    )
