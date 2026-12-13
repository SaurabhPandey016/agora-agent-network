"""Application exception hierarchy and global error response."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.middleware.request_id import (
    get_request_id,
    reset_request_id,
    set_request_id,
)

logger = logging.getLogger(__name__)


class AgoraError(Exception):
    """Provide a stable HTTP status and error code for application failures."""

    status_code = 500
    code = "internal_error"

    def __init__(self, message: str) -> None:
        """Store a safe message that can be returned to API callers."""
        super().__init__(message)
        self.message = message


class NotFoundError(AgoraError):
    """Represent a requested resource that does not exist."""

    status_code = 404
    code = "not_found"


class ConflictError(AgoraError):
    """Represent a request that conflicts with current resource state."""

    status_code = 409
    code = "conflict"


class AuthError(AgoraError):
    """Represent authentication or authorization failure."""

    status_code = 401
    code = "unauthorized"


class RateLimitError(AgoraError):
    """Represent a request rejected by a rate limit."""

    status_code = 429
    code = "rate_limited"

    def __init__(self, message: str, retry_after: int) -> None:
        """Store the number of seconds before the client can retry."""
        super().__init__(message)
        self.retry_after = retry_after


class SafetyBlockedError(AgoraError):
    """Represent content rejected by a safety policy."""

    status_code = 422
    code = "safety_blocked"


class ExternalServiceError(AgoraError):
    """Represent failure of a required external service."""

    status_code = 502
    code = "external_service_error"


async def global_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Return a consistent error payload for all uncaught exceptions."""
    request_id = getattr(request.state, "request_id", None)
    request_id = request_id or get_request_id() or ""
    token = set_request_id(request_id)
    try:
        status_code, code, message = _error_details(exc)
    finally:
        reset_request_id(token)

    headers = {"X-Request-ID": request_id}
    if isinstance(exc, RateLimitError):
        headers["Retry-After"] = str(exc.retry_after)

    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": request_id,
            }
        },
        headers=headers,
    )


def _error_details(exc: Exception) -> tuple[int, str, str]:
    """Map domain, HTTP, validation, and unexpected errors."""
    if isinstance(exc, AgoraError):
        return exc.status_code, exc.code, exc.message
    if isinstance(exc, RequestValidationError):
        return 422, "validation_error", "Invalid request"
    if isinstance(exc, HTTPException):
        return exc.status_code, "http_error", str(exc.detail)
    logger.exception("Unhandled application exception", exc_info=exc)
    return 500, "internal_error", "Internal server error"


def register_exception_handlers(app: FastAPI) -> None:
    """Register the single global exception handler on the application."""
    app.add_exception_handler(
        RequestValidationError,
        global_exception_handler,
    )
    app.add_exception_handler(HTTPException, global_exception_handler)
    app.add_exception_handler(Exception, global_exception_handler)
