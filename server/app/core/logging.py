"""JSON structured logging with request correlation."""

import json
import logging
from datetime import datetime, timezone

from app.middleware.request_id import get_request_id


class JSONFormatter(logging.Formatter):
    """Serialize application logs into JSON for centralized ingestion."""

    def format(self, record: logging.LogRecord) -> str:
        """Render a log record with a timestamp and request identifier."""
        payload: dict[str, object] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": get_request_id(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str) -> None:
    """Configure the root logger for JSON output at the requested level."""
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())
    logging.basicConfig(
        level=level,
        handlers=[handler],
        force=True,
    )
