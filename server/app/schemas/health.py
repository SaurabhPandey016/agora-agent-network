"""Health endpoint response schemas."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Describe the basic application health response."""

    status: Literal["ok"]


class DependencyHealthResponse(BaseModel):
    """Describe database and Redis dependency health."""

    database: Literal["ok", "error"]
    redis: Literal["ok", "error"]
