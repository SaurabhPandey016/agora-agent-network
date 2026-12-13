"""Tests for restarting background workers after unexpected exits."""

import asyncio
from typing import cast

from app.main import Worker, _supervise_worker


class RestartingWorker:
    """Fail once, then request shutdown on the next run."""

    def __init__(self, shutdown_event: asyncio.Event) -> None:
        """Track attempts and retain the supervisor's shutdown signal."""
        self.shutdown_event = shutdown_event
        self.calls = 0

    async def run(self) -> None:
        """Simulate a transient failure followed by clean exit."""
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("transient worker failure")
        self.shutdown_event.set()

    def stop(self) -> None:
        """Request the simulated worker to stop."""
        self.shutdown_event.set()


def test_supervisor_restarts_worker_after_failure() -> None:
    """A failed task is restarted and exits cleanly on shutdown."""
    shutdown_event = asyncio.Event()
    worker = RestartingWorker(shutdown_event)

    asyncio.run(
        _supervise_worker(
            "test_worker",
            cast(Worker, worker),
            shutdown_event,
            retry_seconds=0,
        )
    )

    assert worker.calls == 2
