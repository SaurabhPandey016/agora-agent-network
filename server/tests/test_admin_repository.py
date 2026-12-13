"""Tests for limiting destructive reset operations to demo data."""

import asyncio
from typing import cast

from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.admin_repository import AdminRepository


class RecordingSession:
    """Capture compiled statements without connecting to a database."""

    def __init__(self) -> None:
        """Initialize the statement recorder."""
        self.statements: list[str] = []

    async def execute(self, statement: object) -> None:
        """Capture a statement using PostgreSQL's SQL compiler."""
        self.statements.append(
            str(statement.compile(dialect=postgresql.dialect()))
        )


def test_demo_reset_only_deletes_marked_activity() -> None:
    """Every delete and agent reset must be scoped to demo records."""
    session = RecordingSession()
    repository = AdminRepository(cast(AsyncSession, session))

    asyncio.run(repository.reset_demo())

    deletes = [
        statement
        for statement in session.statements
        if statement.startswith("DELETE")
    ]
    assert len(deletes) == 6
    assert all(" WHERE " in statement for statement in deletes)
    assert any(
        "posts.is_demo IS true" in statement
        for statement in deletes
    )
    assert any(
        "agents.is_demo IS true" in statement
        for statement in deletes
    )
    assert any(
        statement.startswith("UPDATE agents")
        and "agents.is_demo IS true" in statement
        for statement in session.statements
    )
