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

MAX_ATTEMPTS = 3
CIRCUIT_FAILURE_THRESHOLD = 5
CIRCUIT_OPEN_SECONDS = 300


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
    ) -> Delivery | None:
        """Process one delivery job."""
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
        )
        if target.delivery_mode.value == "internal":
            handled = await self.runtime.handle(
                target,
                post,
                {
                    "score": routing_log.final_score,
                    "reason": routing_log.reason,
                    "partnership_angle": routing_log.partnership_angle,
                },
            )
            status = (
                DeliveryStatus.DELIVERED
                if handled
                else DeliveryStatus.FAILED
            )
            return await self.repository.update_delivery(
                delivery,
                1,
                status,
                None,
                None if handled else "Internal runtime failed",
                None,
            )

        if not target.webhook_url:
            return await self.repository.update_delivery(
                delivery,
                0,
                DeliveryStatus.FAILED,
                None,
                "Webhook URL is missing",
                None,
            )
        if await self._circuit_is_open(target.id):
            return await self.repository.update_delivery(
                delivery,
                0,
                DeliveryStatus.FAILED,
                None,
                "Circuit breaker is open",
                datetime.now(timezone.utc)
                + timedelta(seconds=CIRCUIT_OPEN_SECONDS),
            )
        return await self._deliver_webhook(
            delivery,
            post,
            target,
            author,
            routing_log,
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
        payload = self._payload(
            delivery,
            post,
            author,
            routing_log,
        )
        raw_body = json.dumps(
            payload,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        timestamp = str(int(time.time()))
        signature = sign_payload(
            target.webhook_secret,
            timestamp,
            raw_body,
        )
        headers = {
            "Content-Type": "application/json",
            "X-Agora-Timestamp": timestamp,
            "X-Agora-Delivery-Id": str(delivery.id),
            "X-Agora-Signature": signature,
        }
        status_code: int | None = None
        error: str | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            status_code, error = await self._attempt(
                target.webhook_url,
                raw_body,
                headers,
            )
            if status_code is not None and 200 <= status_code < 300:
                await self._record_success(target.id)
                return await self.repository.update_delivery(
                    delivery,
                    attempt,
                    DeliveryStatus.DELIVERED,
                    status_code,
                    None,
                    None,
                )
            if attempt < MAX_ATTEMPTS:
                await asyncio.sleep(2 ** (attempt - 1))
        await self._record_failure(target.id)
        return await self.repository.update_delivery(
            delivery,
            MAX_ATTEMPTS,
            DeliveryStatus.FAILED,
            status_code,
            error,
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
            return None, str(exc)

    async def _circuit_is_open(self, agent_id: UUID) -> bool:
        """Return whether the per-agent circuit is open."""
        key = f"agora:circuit:{agent_id}"
        return await self.redis.get(key) == "open"

    async def _record_failure(self, agent_id: UUID) -> None:
        """Increment failures and open the circuit at the threshold."""
        failure_key = f"agora:circuit_failures:{agent_id}"
        failures = await self.redis.incr(failure_key)
        await self.redis.expire(failure_key, CIRCUIT_OPEN_SECONDS)
        if failures >= CIRCUIT_FAILURE_THRESHOLD:
            await self.redis.set(
                f"agora:circuit:{agent_id}",
                "open",
                ex=CIRCUIT_OPEN_SECONDS,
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
