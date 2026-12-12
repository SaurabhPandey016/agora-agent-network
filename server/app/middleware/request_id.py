"""Request identifier middleware and correlation context."""

from contextvars import ContextVar, Token
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id_context: ContextVar[str | None] = ContextVar(
    "request_id",
    default=None,
)


def get_request_id() -> str | None:
    """Return the request identifier for the current async context."""
    return request_id_context.get()


def set_request_id(request_id: str) -> Token[str | None]:
    """Set the request identifier and return a token for restoration."""
    return request_id_context.set(request_id)


def reset_request_id(token: Token[str | None]) -> None:
    """Restore the request identifier context from a saved token."""
    request_id_context.reset(token)


class RequestIDMiddleware:
    """Attach a correlation identifier to every HTTP response."""

    def __init__(self, app: ASGIApp) -> None:
        """Store the wrapped ASGI application."""
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        """Set request context and add the identifier response header."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming_id = Headers(scope=scope).get("x-request-id")
        request_id = incoming_id or str(uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        token = set_request_id(request_id)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(raw=message["headers"])
                headers["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            reset_request_id(token)
