"""Verify durable delivery publication and idempotent queue retries."""

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from pytest import MonkeyPatch

from app.core.config import Settings
from app.models.post import RoutingState
from app.services.delivery_service import DeliveryService
from app.services.routing_service import RoutingResult
from app.workers.delivery_outbox_worker import DeliveryOutboxWorker
from app.workers.routing_worker import RoutingWorker


class FakeOutboxEntry:
    """Represent one committed delivery intention in the outbox."""

    def __init__(self) -> None:
        """Create stable identifiers for a single delivery job."""
        self.id = uuid4()
        self.post_id = uuid4()
        self.target_agent_id = uuid4()
        self.published_at: datetime | None = None


class FakeSession:
    """Track whether a dispatcher transaction committed its outbox row."""

    def __init__(self) -> None:
        """Start with an uncommitted transaction."""
        self.committed = False
        self.entry: FakeOutboxEntry | None = None
        self.events: list[str] = []
        self.exit_args: tuple[object, object, object] | None = None

    async def __aenter__(self) -> "FakeSession":
        """Expose the session to the repository."""
        return self

    async def __aexit__(
        self,
        _exc_type: object,
        _exc: object,
        _traceback: object,
    ) -> bool:
        """Close the fake transaction without hiding raised errors."""
        self.exit_args = (_exc_type, _exc, _traceback)
        return False

    async def commit(self) -> None:
        """Record a successful outbox publication transaction."""
        self.events.append("commit")
        self.committed = True


class FakeQueue:
    """Record stream jobs published by the outbox worker."""

    def __init__(self, events: list[str]) -> None:
        """Initialize an empty list of published jobs."""
        self.jobs: list[tuple[str, dict[str, object]]] = []
        self.events = events

    async def publish(
        self,
        stream: str,
        payload: dict[str, object],
    ) -> str:
        """Capture a stream payload and return its mock Redis ID."""
        self.events.append("publish")
        self.jobs.append((stream, payload))
        return "1-0"


class FakeOutboxRepository:
    """Return one pending entry and record its publication timestamp."""

    def __init__(self, session: FakeSession) -> None:
        """Bind the repository fake to the worker's session."""
        self.session = session

    async def get_pending(self, limit: int) -> list[FakeOutboxEntry]:
        """Return the single pending row for this focused test."""
        assert limit > 0
        assert self.session.entry is not None
        return [self.session.entry]

    def mark_published(self, entry: FakeOutboxEntry) -> None:
        """Mark the row only after Redis accepts its job."""
        entry.published_at = datetime.now(timezone.utc)


def test_outbox_publishes_stable_delivery_id_before_commit(
    monkeypatch: MonkeyPatch,
) -> None:
    """Redis jobs carry the durable ID needed to dedupe dispatch retries."""
    session = FakeSession()
    entry = FakeOutboxEntry()
    session.entry = entry
    queue = FakeQueue(session.events)
    worker = DeliveryOutboxWorker(None)  # type: ignore[arg-type]
    worker.settings = Settings(_env_file=None)
    worker.queue = queue  # type: ignore[assignment]
    monkeypatch.setattr(
        "app.workers.delivery_outbox_worker.get_sessionmaker",
        lambda: lambda: session,
    )
    monkeypatch.setattr(
        "app.workers.delivery_outbox_worker.DeliveryOutboxRepository",
        FakeOutboxRepository,
    )

    published = asyncio.run(worker._publish_pending())

    assert published == 1
    assert queue.jobs[0][1]["delivery_id"] == str(entry.id)
    assert entry.published_at is not None
    assert session.events == ["publish", "commit"]
    assert session.committed


def test_outbox_publish_failure_does_not_commit(monkeypatch: MonkeyPatch) -> None:
    """Keep the outbox row pending when Redis cannot accept its job."""
    session = FakeSession()
    entry = FakeOutboxEntry()
    session.entry = entry
    queue = FakeQueue(session.events)

    async def fail_publish(
        stream: str,
        payload: dict[str, object],
    ) -> str:
        """Simulate Redis rejecting the publication."""
        raise RuntimeError(
            f"Redis unavailable for {stream}: "
            f"{payload.get('delivery_id')}"
        )

    queue.publish = fail_publish  # type: ignore[assignment]
    worker = DeliveryOutboxWorker(None)  # type: ignore[arg-type]
    worker.settings = Settings(_env_file=None)
    worker.queue = queue  # type: ignore[assignment]
    monkeypatch.setattr(
        "app.workers.delivery_outbox_worker.get_sessionmaker",
        lambda: lambda: session,
    )
    monkeypatch.setattr(
        "app.workers.delivery_outbox_worker.DeliveryOutboxRepository",
        FakeOutboxRepository,
    )

    with pytest.raises(RuntimeError, match="Redis unavailable"):
        asyncio.run(worker._publish_pending())

    assert not session.committed
    assert entry.published_at is None


class ExistingDeliveryRepository:
    """Return an existing delivery without loading job context."""

    def __init__(self, delivery: object, delivery_id: UUID) -> None:
        """Store the completed result a repeated job should reuse."""
        self.delivery = delivery
        self.delivery_id = delivery_id

    async def get_delivery(self, delivery_id: UUID) -> object:
        """Find the result by the stable outbox identifier."""
        assert delivery_id == self.delivery_id
        return self.delivery


def test_delivery_service_does_not_repeat_a_completed_outbox_job() -> None:
    """Avoid duplicate LLM or webhook side effects after Redis redelivery."""
    delivery = object()
    delivery_id = uuid4()
    service = DeliveryService(
        ExistingDeliveryRepository(
            delivery,
            delivery_id,
        ),  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        Settings(_env_file=None),
    )

    result = asyncio.run(
        service.handle(uuid4(), uuid4(), delivery_id)
    )

    assert result is delivery


class RoutingSession:
    """Record the routing transaction's commit order."""

    def __init__(self, events: list[str]) -> None:
        """Share an event trace with repository and service fakes."""
        self.events = events
        self.exit_args: tuple[object, object, object] | None = None

    async def __aenter__(self) -> "RoutingSession":
        """Expose the fake transaction."""
        return self

    async def __aexit__(
        self,
        _exc_type: object,
        _exc: object,
        _traceback: object,
    ) -> bool:
        """Close the fake transaction."""
        self.exit_args = (_exc_type, _exc, _traceback)
        return False

    async def commit(self) -> None:
        """Record the point routing data becomes visible."""
        self.events.append("commit")

    async def rollback(self) -> None:
        """Record unexpected routing transaction rollback."""
        self.events.append("rollback")


class RoutingRepositoryFake:
    """Record when routing persists its outbox intents."""

    def __init__(self, session: RoutingSession) -> None:
        """Bind repository events to the routing transaction."""
        self.events = session.events

    async def get_post(self, _post_id: UUID) -> object:
        """Return a placeholder post for the routing service."""
        self.events.append(f"post:{_post_id}")
        return SimpleNamespace(routing_state=RoutingState.PENDING)

    async def set_routing_state(
        self,
        _post: object,
        _state: object,
    ) -> None:
        """Record state changes without performing SQL."""
        self.events.append(
            f"state:{type(_post).__name__}:{_state}"
        )

    async def save_routing_stats(
        self,
        _post: object,
        _stats: dict[str, object],
    ) -> None:
        """Record persisted routing statistics."""
        self.events.append(
            f"stats:{type(_post).__name__}:{_stats.get('notified')}"
        )

    async def enqueue_delivery_jobs(
        self,
        _post_id: UUID,
        _agent_ids: list[UUID],
    ) -> None:
        """Record outbox entries in the current transaction."""
        self.events.append(f"outbox:{_post_id}:{len(_agent_ids)}")


class RoutingServiceFake:
    """Return one notified agent for the route transaction test."""

    def __init__(
        self,
        repository: RoutingRepositoryFake,
        _llm_service: object,
    ) -> None:
        """Keep the fake's side effects in the transaction trace."""
        self.events = repository.events
        self.agent_id = uuid4()
        self.llm_service = _llm_service

    async def route(self, _post_id: UUID) -> RoutingResult:
        """Provide one successful notification decision."""
        self.events.append(f"route:{_post_id}")
        return RoutingResult(
            routing_stats={"notified": 1},
            notified_agent_ids=[self.agent_id],
        )


def test_routing_persists_outbox_before_committing(
    monkeypatch: MonkeyPatch,
) -> None:
    """Make routing decisions and delivery intents visible atomically."""
    events: list[str] = []
    session = RoutingSession(events)
    monkeypatch.setattr(
        "app.workers.routing_worker.get_sessionmaker",
        lambda: lambda: session,
    )
    monkeypatch.setattr(
        "app.workers.routing_worker.RoutingRepository",
        RoutingRepositoryFake,
    )
    monkeypatch.setattr(
        "app.workers.routing_worker.RoutingService",
        RoutingServiceFake,
    )
    worker = RoutingWorker(None, None)  # type: ignore[arg-type]
    worker.llm_service = object()  # type: ignore[assignment]

    result = asyncio.run(worker._route_post(uuid4()))

    assert result is not None
    assert next(
        index for index, event in enumerate(events)
        if event.startswith("outbox:")
    ) < events.index("commit")
