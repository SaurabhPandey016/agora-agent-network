"""In-process asynchronous event bus."""

import asyncio
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

EventHandler = Callable[[dict[str, object]], Awaitable[None]]


class EventBus:
    """Publish named events to all subscribed async handlers."""

    def __init__(self) -> None:
        """Initialize an empty subscriber registry."""
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)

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


event_bus = EventBus()
