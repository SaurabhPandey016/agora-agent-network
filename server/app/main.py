"""FastAPI application entry point."""

import asyncio
import logging
from collections.abc import AsyncGenerator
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
from app.workers.delivery_outbox_worker import DeliveryOutboxWorker
from app.workers.routing_worker import RoutingWorker
from app.workers.sweeper import FeedbackSweeper

Worker = (
    RoutingWorker
    | DeliveryWorker
    | DeliveryOutboxWorker
    | FeedbackSweeper
)
logger = logging.getLogger(__name__)


async def _supervise_worker(
    name: str,
    worker: Worker,
    shutdown_event: asyncio.Event,
    retry_seconds: int,
) -> None:
    """Restart a failed background task so one worker cannot silently die."""
    while not shutdown_event.is_set():
        try:
            await worker.run()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception(
                "Background worker exited; restarting",
                extra={"worker": name},
            )
        else:
            if shutdown_event.is_set():
                return
            logger.error(
                "Background worker stopped unexpectedly; restarting",
                extra={"worker": name},
            )
        try:
            await asyncio.wait_for(
                shutdown_event.wait(),
                timeout=retry_seconds,
            )
        except TimeoutError:
            continue


def _start_workers(
    app: FastAPI,
    redis_client: Redis,
) -> tuple[list[Worker], list[asyncio.Task[None]]]:
    """Start background consumers alongside the hosted API process."""
    workers: list[Worker] = [
        RoutingWorker(redis_client, event_bus),
        DeliveryWorker(redis_client, event_bus),
        DeliveryOutboxWorker(redis_client),
        FeedbackSweeper(),
    ]
    names = (
        "routing_worker",
        "delivery_worker",
        "delivery_outbox_worker",
        "sweeper",
    )
    shutdown_event = asyncio.Event()
    app.state.worker_shutdown_event = shutdown_event
    tasks: list[asyncio.Task[None]] = []
    for name, worker in zip(names, workers, strict=True):
        task = asyncio.create_task(
            _supervise_worker(
                name,
                worker,
                shutdown_event,
                get_settings().worker_error_retry_seconds,
            )
        )
        setattr(app.state, name, worker)
        task_name = f"{name.removesuffix('_worker')}_task"
        setattr(app.state, task_name, task)
        tasks.append(task)
    return workers, tasks


async def _shutdown_workers(
    workers: list[Worker],
    tasks: list[asyncio.Task[None]],
    redis_client: Redis,
    shutdown_event: asyncio.Event,
) -> None:
    """Stop workers together so their persisted queues survive shutdown."""
    shutdown_event.set()
    for worker in workers:
        worker.stop()
    try:
        await asyncio.gather(*tasks)
    finally:
        await redis_client.aclose()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize and close application-wide service clients."""
    settings = get_settings()
    configure_logging(settings.log_level)
    redis_client = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
    )
    app.state.redis = redis_client
    app.state.event_bus = event_bus
    workers, tasks = _start_workers(app, redis_client)
    try:
        yield
    finally:
        await _shutdown_workers(
            workers,
            tasks,
            redis_client,
            app.state.worker_shutdown_event,
        )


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
