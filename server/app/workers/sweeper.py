"""Background sweeper for stale webhook routing notifications."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.repositories.feedback_repository import FeedbackRepository
from app.services.feedback_service import FeedbackService

logger = logging.getLogger(__name__)


class FeedbackSweeper:
    """Periodically mark stale webhook notifications as ignored."""

    def __init__(self) -> None:
        """Initialize the stop signal."""
        self._stop_event = asyncio.Event()

    async def run(self) -> None:
        """Run a sweep immediately and every configured interval."""
        settings = get_settings()
        while not self._stop_event.is_set():
            try:
                await self._sweep(settings.sweeper_stale_minutes)
            except Exception:
                logger.exception("Feedback sweeper failed")
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=settings.sweeper_interval_seconds,
                )
            except TimeoutError:
                continue

    def stop(self) -> None:
        """Request graceful termination."""
        self._stop_event.set()

    async def _sweep(self, stale_minutes: int) -> None:
        """Mark stale webhook logs ignored and apply feedback."""
        cutoff = datetime.now(timezone.utc) - timedelta(
            minutes=stale_minutes
        )
        async with get_sessionmaker()() as session:
            repository = FeedbackRepository(session)
            feedback_service = FeedbackService(repository)
            logs = await repository.stale_webhook_logs(cutoff)
            for routing_log in logs:
                await repository.mark_ignored(routing_log)
                await feedback_service.process(routing_log)
            await session.commit()
            if logs:
                logger.info(
                    "Sweeper ignored stale logs count=%d",
                    len(logs),
                )
