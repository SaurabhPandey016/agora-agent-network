"""In-process asynchronous event bus."""

import asyncio
import json
from collections import defaultdict
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import Request
from fastapi.responses import StreamingResponse

from app.core.config import get_settings

EventHandler = Callable[[dict[str, object]], Awaitable[None]]


class EventBus:
    """Publish named events to all subscribed async handlers."""

    def __init__(self) -> None:
        """Initialize an empty subscriber registry."""
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)
        self._queues: set[asyncio.Queue[dict[str, object]]] = set()
        self._settings = get_settings()

    def subscribe(
        self,
        event_name: str,
        handler: EventHandler,
    ) -> None:
        """Register an async handler for an event name."""
        self._subscribers[event_name].append(handler)

    async def publish(
        self,
        event_name: str,
        payload: dict[str, object],
    ) -> None:
        """Notify every subscriber for an event."""
        handlers = tuple(self._subscribers.get(event_name, []))
        if handlers:
            await asyncio.gather(
                *(handler(payload) for handler in handlers)
            )
        event = {
            "event": event_name,
            "payload": payload,
        }
        for queue in tuple(self._queues):
            await queue.put(event)

    def subscribe_queue(
        self,
    ) -> asyncio.Queue[dict[str, object]]:
        """Create a queue for an SSE listener."""
        queue: asyncio.Queue[dict[str, object]] = asyncio.Queue(
            maxsize=self._settings.event_queue_maxsize
        )
        self._queues.add(queue)
        return queue

    def unsubscribe_queue(
        self,
        queue: asyncio.Queue[dict[str, object]],
    ) -> None:
        """Remove an SSE listener queue."""
        self._queues.discard(queue)

    async def stream(
        self,
        request: Request,
    ) -> StreamingResponse:
        """Return a Server-Sent Events stream for project events."""
        queue = self.subscribe_queue()

        async def generator() -> AsyncIterator[str]:
            try:
                while not await request.is_disconnected():
                    try:
                        event = await asyncio.wait_for(
                            queue.get(),
                            timeout=self._settings.sse_heartbeat_seconds,
                        )
                    except TimeoutError:
                        yield ": heartbeat\n\n"
                        continue
                    yield (
                        f"event: {event['event']}\n"
                        f"data: {json.dumps(event['payload'])}\n\n"
                    )
            finally:
                self.unsubscribe_queue(queue)

        # Multi-instance deployments would use Redis pub/sub instead.
        return StreamingResponse(
            generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )


event_bus = EventBus()
