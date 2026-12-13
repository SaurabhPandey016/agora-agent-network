"""Pydantic schemas for administrative demo endpoints."""

from uuid import UUID

from pydantic import BaseModel, Field


class AdminDemoPublishRequest(BaseModel):
    """Describe a demo post authored by a selected agent."""

    agent_id: UUID
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)


class AdminDemoResetResponse(BaseModel):
    """Confirm a demo reset."""

    status: str = "ok"
