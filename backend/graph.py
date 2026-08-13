"""LangGraph-based durable workflow execution.

The graph pauses between steps when the *next* step requires human approval:
``check_approval`` sets ``pending_approval=True`` on the state and the router
sends the run to END. After ``POST /api/workflows/{id}/approve`` we invoke the
graph again with ``approved=True`` and the current step cursor read from the
durable Postgres workflow tables (the source of truth for state).

Checkpoints are persisted via LangGraph's ``PostgresSaver`` — this is what the
problem statement calls "durable execution" — but the workflow tables also
store cursor/state so the system is durable even without a running LangGraph.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any, TypedDict

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from psycopg_pool import AsyncConnectionPool

from audit import log_event
from db import SessionLocal
from models import Workflow, WorkflowStep
from tools import UnknownToolError, execute_tool
from validation import validate_workflow

log = logging.getLogger(__name__)

_PG_DSN = os.environ["DATABASE_URL_SYNC"]


class GraphState(TypedDict, total=False):
    workflow_id: str
    cursor: int
    total_steps: int
    approved: bool
    pending_approval: bool


_saver: AsyncPostgresSaver | None = None
_pool: AsyncConnectionPool | None = None


async def get_saver() -> AsyncPostgresSaver:
    global _saver, _pool
    if _saver is None:
        _pool = AsyncConnectionPool(
            conninfo=_PG_DSN,
            max_size=5,
            open=False,
            kwargs={"autocommit": True, "prepare_threshold": None},
        )
        await _pool.open()
        _saver = AsyncPostgresSaver(_pool)  # type: ignore[arg-type]
        await _saver.setup()
    return _saver


async def _load_step(session: AsyncSession, workflow_id: str, step_number: int) -> WorkflowStep | None:
    q = select(WorkflowStep).where(
        WorkflowStep.workflow_id == workflow_id, WorkflowStep.step_number == step_number
    )
    return (await session.execute(q)).scalar_one_or_none()


async def node_check_approval(state: GraphState) -> GraphState:
    if state["cursor"] >= state["total_steps"]:
        state["pending_approval"] = False
        return state
    async with SessionLocal() as session:
        step = await _load_step(session, state["workflow_id"], state["cursor"] + 1)
        if step is None:
            state["pending_approval"] = False
            return state
        if step.requires_approval and not state.get("approved"):
            wf = await session.get(Workflow, state["workflow_id"])
            wf.state = "WAITING_FOR_APPROVAL"
            await log_event(
                session, state["workflow_id"], "approval_requested",
                step_number=step.step_number, system=step.system,
                tool_name=step.tool_name, status="WAITING_FOR_APPROVAL",
            )
            await session.commit()
            state["pending_approval"] = True
        else:
            wf = await session.get(Workflow, state["workflow_id"])
            if wf.state in ("PLANNED", "APPROVED"):
                wf.state = "RUNNING"
            await session.commit()
            state["pending_approval"] = False
    return state


def route_after_check(state: GraphState) -> str:
    if state["cursor"] >= state["total_steps"]:
        return "validate"
    if state.get("pending_approval"):
        return "pause"
    return "execute_step"


async def node_execute_step(state: GraphState) -> GraphState:
    cursor = state["cursor"]
    next_num = cursor + 1
    async with SessionLocal() as session:
        step = await _load_step(session, state["workflow_id"], next_num)
        if step is None:
            return state
        wf = await session.get(Workflow, state["workflow_id"])
        wf.state = "RUNNING"
        await log_event(
            session, state["workflow_id"], "tool_execution_started",
            step_number=step.step_number, system=step.system, tool_name=step.tool_name, status="RUNNING",
        )
        started = time.time()
        try:
            output = await execute_tool(step.tool_name, step.inputs or {})
            step.output = output
            step.status = "COMPLETED"
            step.duration_ms = int((time.time() - started) * 1000)
            await log_event(
                session, state["workflow_id"], "tool_execution_completed",
                step_number=step.step_number, system=step.system, tool_name=step.tool_name,
                status="COMPLETED", payload={"output": output, "duration_ms": step.duration_ms},
            )
        except (UnknownToolError, Exception) as e:  # noqa: BLE001
            step.status = "FAILED"
            step.duration_ms = int((time.time() - started) * 1000)
            wf.state = "FAILED"
            await log_event(
                session, state["workflow_id"], "tool_execution_failed",
                step_number=step.step_number, system=step.system, tool_name=step.tool_name,
                status="FAILED", payload={"error": str(e)},
            )
            await session.commit()
            raise
        await session.commit()
    state["cursor"] = next_num
    state["approved"] = False  # each subsequent WRITE re-requires approval
    return state


async def node_validate(state: GraphState) -> GraphState:
    async with SessionLocal() as session:
        q = (
            select(WorkflowStep)
            .where(WorkflowStep.workflow_id == state["workflow_id"])
            .order_by(WorkflowStep.step_number)
        )
        steps = (await session.execute(q)).scalars().all()
        passed, reasons = validate_workflow(steps)
        wf = await session.get(Workflow, state["workflow_id"])
        wf.validation_status = "PASSED" if passed else "FAILED"
        wf.state = "COMPLETED" if passed else "FAILED"
        wf.result = {
            "outputs": [s.output for s in steps],
            "validation": {"passed": passed, "reasons": reasons},
        }
        await log_event(
            session, state["workflow_id"],
            "workflow_completed" if passed else "workflow_failed",
            status=wf.state,
            payload={"validation_status": wf.validation_status, "reasons": reasons},
        )
        await session.commit()
    return state


def build_graph():
    g = StateGraph(GraphState)
    g.add_node("check_approval", node_check_approval)
    g.add_node("execute_step", node_execute_step)
    g.add_node("validate", node_validate)
    g.set_entry_point("check_approval")
    g.add_conditional_edges(
        "check_approval",
        route_after_check,
        {"execute_step": "execute_step", "validate": "validate", "pause": END},
    )
    g.add_edge("execute_step", "check_approval")
    g.add_edge("validate", END)
    return g


async def get_compiled_graph():
    saver = await get_saver()
    return build_graph().compile(checkpointer=saver)
