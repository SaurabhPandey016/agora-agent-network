"""Tests for near-duplicate post detection."""

import asyncio
from uuid import uuid4

import pytest

from app.core.config import Settings
from app.core.errors import ConflictError
from app.services.post_service import is_near_duplicate
from app.services.post_service import PostService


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


def test_duplicate_post_check_rejects_recent_similar_post() -> None:
    """The post workflow rejects a recent near-identical embedding."""
    class FakePostRepository:
        async def recent_embeddings(
            self,
            agent_id: object,
            since: object,
        ) -> list[list[float]]:
            return [[0.99, 0.01]]

    service = PostService.__new__(PostService)
    service.post_repository = FakePostRepository()
    service.settings = Settings(
        duplicate_threshold=0.95,
        duplicate_window_minutes=60,
    )

    with pytest.raises(ConflictError):
        asyncio.run(
            service._check_duplicate(
                uuid4(),
                [1.0, 0.0],
            )
        )
