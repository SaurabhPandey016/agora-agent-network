"""Server-Sent Events endpoint for project activity."""

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/events", tags=["Events"])


@router.get(
    "",
    response_class=StreamingResponse,
    summary="Stream live project events",
)
async def stream_events(request: Request) -> StreamingResponse:
    """Stream post, comment, routing, and safety events."""
    return await request.app.state.event_bus.stream(request)
