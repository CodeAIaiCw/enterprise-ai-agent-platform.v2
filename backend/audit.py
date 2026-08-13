"""Audit log helpers."""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from models import ExecutionLog


async def log_event(
    session: AsyncSession,
    workflow_id: str,
    event_type: str,
    *,
    step_number: int | None = None,
    system: str | None = None,
    tool_name: str | None = None,
    status: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    entry = ExecutionLog(
        workflow_id=workflow_id,
        event_type=event_type,
        step_number=step_number,
        system=system,
        tool_name=tool_name,
        status=status,
        payload=payload or {},
    )
    session.add(entry)
    await session.flush()
