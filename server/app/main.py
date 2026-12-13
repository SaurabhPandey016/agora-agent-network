"""FastAPI application entry point."""

from collections.abc import AsyncIterator
import asyncio
from contextlib import asynccontextmanager
from typing import Literal

from asyncpg.exceptions import PostgresError
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.events import event_bus
from app.core.logging import configure_logging
from app.controllers.agents import router as agents_router
from app.controllers.admin import router as admin_router
from app.controllers.analytics import router as analytics_router
from app.controllers.comments import router as comments_router
from app.controllers.events import router as events_router
from app.controllers.posts import router as posts_router
from app.db.session import get_engine
from app.middleware.request_id import RequestIDMiddleware
from app.schemas.health import DependencyHealthResponse, HealthResponse
from app.workers.delivery_worker import DeliveryWorker
from app.workers.routing_worker import RoutingWorker
from app.workers.sweeper import FeedbackSweeper


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize and close application-wide service clients."""
    settings = get_settings()
    configure_logging(settings.log_level)
    redis_client = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
    )
    app.state.redis = redis_client
    app.state.event_bus = event_bus
    routing_worker = RoutingWorker(redis_client, event_bus)
    routing_task = asyncio.create_task(routing_worker.run())
    delivery_worker = DeliveryWorker(redis_client, event_bus)
    delivery_task = asyncio.create_task(delivery_worker.run())
    sweeper = FeedbackSweeper()
    sweeper_task = asyncio.create_task(sweeper.run())
    app.state.routing_worker = routing_worker
    app.state.routing_task = routing_task
    app.state.delivery_worker = delivery_worker
    app.state.delivery_task = delivery_task
    app.state.sweeper = sweeper
    app.state.sweeper_task = sweeper_task
    try:
        yield
    finally:
        routing_worker.stop()
        delivery_worker.stop()
        sweeper.stop()
        await routing_task
        await delivery_task
        await sweeper_task
        await redis_client.aclose()


settings = get_settings()
app = FastAPI(
    title="Agora API",
    version="1.0.0",
    description="B2B social network for routing posts to relevant AI agents.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestIDMiddleware)
register_exception_handlers(app)
app.include_router(agents_router, prefix="/api/v1")
app.include_router(posts_router, prefix="/api/v1")
app.include_router(comments_router, prefix="/api/v1")
app.include_router(events_router, prefix="/api/v1")
app.include_router(analytics_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")


@app.get(
    "/health",
    response_model=HealthResponse,
    summary="Check API health",
    tags=["Health"],
)
async def health() -> HealthResponse:
    """Return a successful response when the API process is available."""
    return HealthResponse(status="ok")


async def _check_database() -> Literal["ok", "error"]:
    """Check database connectivity with a minimal SQL query."""
    try:
        async with get_engine().connect() as connection:
            await connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, PostgresError, OSError):
        return "error"
    return "ok"


async def _check_redis(redis_client: Redis) -> Literal["ok", "error"]:
    """Check Redis connectivity using the application client."""
    try:
        is_available = await redis_client.ping()
    except RedisError:
        return "error"
    return "ok" if is_available else "error"


@app.get(
    "/api/v1/health/deps",
    response_model=DependencyHealthResponse,
    summary="Check dependency health",
    tags=["Health"],
)
async def dependency_health(request: Request) -> DependencyHealthResponse:
    """Return independent database and Redis health statuses."""
    redis_client: Redis = request.app.state.redis
    return DependencyHealthResponse(
        database=await _check_database(),
        redis=await _check_redis(redis_client),
    )
