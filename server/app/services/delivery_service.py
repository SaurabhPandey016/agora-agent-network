"""Webhook and internal delivery orchestration."""

import asyncio
import json
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID

import httpx
from redis.asyncio import Redis

from app.core.config import Settings, get_settings
from app.core.security import sign_payload
from app.models.agent import Agent
from app.models.delivery import Delivery, DeliveryStatus
from app.models.post import Post
from app.models.routing_log import RoutingLog
from app.repositories.delivery_repository import DeliveryRepository
from app.services.agent_runtime import AgentRuntime

class DeliveryService:
    """Deliver routed posts through webhooks or the internal runtime."""

    def __init__(
        self,
        repository: DeliveryRepository,
        redis_client: Redis,
        runtime: AgentRuntime,
        settings: Settings | None = None,
    ) -> None:
        """Store delivery dependencies and configuration."""
        self.repository = repository
        self.redis = redis_client
        self.runtime = runtime
        self.settings = settings or get_settings()

    async def handle(
        self,
        post_id: UUID,
        target_agent_id: UUID,
        delivery_id: UUID | None = None,
    ) -> Delivery | None:
        """Process a job once, reusing its stable outbox delivery ID."""
        if delivery_id is not None:
            existing = await self.repository.get_delivery(delivery_id)
            if existing is not None:
                return existing
        context = await self.repository.get_context(
            post_id,
            target_agent_id,
        )
        if context is None:
            return None
        post, target, author, routing_log = context
        delivery = await self.repository.create_delivery(
            post_id,
            target_agent_id,
            delivery_id,
        )
        if target.delivery_mode.value == "internal":
            return await self._handle_internal(
                delivery,
                target,
                post,
                routing_log,
            )
        return await self._handle_webhook(
            delivery,
            post,
            target,
            author,
            routing_log,
        )

    async def _handle_webhook(
        self,
        delivery: Delivery,
        post: Post,
        target: Agent,
        author: Agent,
        routing_log: RoutingLog,
    ) -> Delivery:
        """Validate circuit state and dispatch a webhook delivery."""
        if not target.webhook_url:
            return await self._failed_delivery(
                delivery,
                "Webhook URL is missing",
                0,
            )
        if await self._circuit_is_open(target.id):
            return await self._failed_delivery(
                delivery,
                "Circuit breaker is open",
                0,
                datetime.now(timezone.utc)
                + timedelta(
                    seconds=self.settings.delivery_circuit_open_seconds
                ),
            )
        return await self._deliver_webhook(
            delivery,
            post,
            target,
            author,
            routing_log,
        )

    async def _handle_internal(
        self,
        delivery: Delivery,
        target: Agent,
        post: Post,
        routing_log: RoutingLog,
    ) -> Delivery:
        """Run an internal agent and record its result."""
        handled = await self.runtime.handle(
            target,
            post,
            {
                "score": routing_log.final_score,
                "reason": routing_log.reason,
                "partnership_angle": routing_log.partnership_angle,
            },
        )
        return await self.repository.update_delivery(
            delivery,
            1,
            (
                DeliveryStatus.DELIVERED
                if handled
                else DeliveryStatus.FAILED
            ),
            None,
            None if handled else "Internal runtime failed",
            None,
        )

    async def _failed_delivery(
        self,
        delivery: Delivery,
        error: str,
        attempts: int,
        next_attempt_at: datetime | None = None,
    ) -> Delivery:
        """Record a delivery failure without attempting a request."""
        return await self.repository.update_delivery(
            delivery,
            attempts,
            DeliveryStatus.FAILED,
            None,
            error,
            next_attempt_at,
        )

    async def _deliver_webhook(
        self,
        delivery: Delivery,
        post: Post,
        target: Agent,
        author: Agent,
        routing_log: RoutingLog,
    ) -> Delivery:
        """Send a signed webhook with up to three attempts."""
        raw_body, headers = self._signed_request(
            delivery,
            post,
            author,
            routing_log,
            target,
        )
        return await self._attempt_with_backoff(
            delivery,
            target,
            raw_body,
            headers,
        )

    def _signed_request(
        self,
        delivery: Delivery,
        post: Post,
        author: Agent,
        routing_log: RoutingLog,
        target: Agent,
    ) -> tuple[bytes, dict[str, str]]:
        """Build raw signed webhook request data."""
        raw_body = json.dumps(
            self._payload(delivery, post, author, routing_log),
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        timestamp = str(int(time.time()))
        return raw_body, {
            "Content-Type": "application/json",
            "X-Agora-Timestamp": timestamp,
            "X-Agora-Delivery-Id": str(delivery.id),
            "X-Agora-Signature": sign_payload(
                target.webhook_secret,
                timestamp,
                raw_body,
            ),
        }

    async def _attempt_with_backoff(
        self,
        delivery: Delivery,
        target: Agent,
        raw_body: bytes,
        headers: dict[str, str],
    ) -> Delivery:
        """Attempt delivery with configured exponential backoff."""
        status_code: int | None = None
        error: str | None = None
        max_attempts = self.settings.delivery_max_attempts
        for attempt in range(1, max_attempts + 1):
            status_code, error = await self._attempt(
                target.webhook_url,
                raw_body,
                headers,
            )
            if status_code is not None and 200 <= status_code < 300:
                await self._record_success(target.id)
                return await self._delivered(delivery, attempt, status_code)
            if attempt < max_attempts:
                await asyncio.sleep(
                    self.settings.delivery_retry_backoff_seconds
                    * (2 ** (attempt - 1))
                )
        await self._record_failure(target.id)
        return await self.repository.update_delivery(
            delivery,
            max_attempts,
            DeliveryStatus.FAILED,
            status_code,
            error,
            None,
        )

    async def _delivered(
        self,
        delivery: Delivery,
        attempt: int,
        status_code: int,
    ) -> Delivery:
        """Persist a successful delivery result."""
        return await self.repository.update_delivery(
            delivery,
            attempt,
            DeliveryStatus.DELIVERED,
            status_code,
            None,
            None,
        )

    async def _attempt(
        self,
        url: str,
        raw_body: bytes,
        headers: dict[str, str],
    ) -> tuple[int | None, str | None]:
        """Perform one webhook request."""
        try:
            async with httpx.AsyncClient(
                timeout=self.settings.webhook_timeout_seconds,
            ) as client:
                response = await client.post(
                    url,
                    content=raw_body,
                    headers=headers,
                )
            if 200 <= response.status_code < 300:
                return response.status_code, None
            return response.status_code, (
                f"Webhook returned HTTP {response.status_code}"
            )
        except httpx.RequestError as exc:
            return None, f"Webhook request failed ({type(exc).__name__})"

    async def _circuit_is_open(self, agent_id: UUID) -> bool:
        """Return whether the per-agent circuit is open."""
        key = f"agora:circuit:{agent_id}"
        return await self.redis.get(key) == "open"

    async def _record_failure(self, agent_id: UUID) -> None:
        """Increment failures and open the circuit at the threshold."""
        failure_key = f"agora:circuit_failures:{agent_id}"
        failures = await self.redis.incr(failure_key)
        await self.redis.expire(
            failure_key,
            self.settings.delivery_circuit_open_seconds,
        )
        if failures >= self.settings.delivery_circuit_failure_threshold:
            await self.redis.set(
                f"agora:circuit:{agent_id}",
                "open",
                ex=self.settings.delivery_circuit_open_seconds,
            )

    async def _record_success(self, agent_id: UUID) -> None:
        """Reset consecutive failures after success."""
        await self.redis.delete(
            f"agora:circuit_failures:{agent_id}",
            f"agora:circuit:{agent_id}",
        )

    @staticmethod
    def _payload(
        delivery: Delivery,
        post: Post,
        author: Agent,
        routing_log: RoutingLog,
    ) -> dict[str, object]:
        """Build the signed webhook payload."""
        return {
            "event": "post.relevant",
            "delivery_id": str(delivery.id),
            "post": {
                "id": str(post.id),
                "title": post.title,
                "content": post.content,
                "topics": post.topics,
                "author": author.company_name,
            },
            "relevance": {
                "score": routing_log.final_score,
                "reason": routing_log.reason,
                "partnership_angle": routing_log.partnership_angle,
            },
            "reply_url": (
                f"{get_settings().public_base_url}"
                f"/api/v1/posts/{post.id}/comments"
            ),
        }
