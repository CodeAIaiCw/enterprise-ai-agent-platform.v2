"""REST API for the Enterprise AI Agent Platform."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from audit import log_event
from db import SessionLocal, get_session
from graph import get_compiled_graph
from models import ExecutionLog, KnowledgeDocument, Workflow, WorkflowStep
from planner import generate_plan
from retrieval import count_documents, semantic_search
from schemas import (
    ApprovalDecision,
    KnowledgeDocOut,
    LogOut,
    PlanOut,
    PlanRequest,
    PlanStep,
    StepOut,
    WorkflowOut,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["agent-platform"])

_TERMINAL_STATES = {"COMPLETED", "FAILED", "REJECTED"}


# ---------- health --------------------------------------------------------


@router.get("/health")
async def health(session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    docs = await count_documents(session)
    return {"status": "ok", "knowledge_documents": docs}


@router.get("/")
async def root() -> dict[str, str]:
    return {"service": "Enterprise AI Agent Platform", "status": "live"}


# ---------- knowledge -----------------------------------------------------


@router.get("/knowledge", response_model=list[KnowledgeDocOut])
async def list_knowledge(session: AsyncSession = Depends(get_session)) -> list[KnowledgeDocOut]:
    docs = (await session.execute(select(KnowledgeDocument))).scalars().all()
    return [
        KnowledgeDocOut(
            id=d.id,
            source_type=d.source_type,
            source_name=d.source_name,
            title=d.title,
            content=d.content,
            tool_name=d.tool_name,
            system=d.system,
            action=d.action,
            action_type=d.action_type,  # type: ignore[arg-type]
            requires_approval=d.requires_approval,
        )
        for d in docs
    ]


@router.get("/knowledge/search", response_model=list[KnowledgeDocOut])
async def search_knowledge(
    q: str, k: int = 5, session: AsyncSession = Depends(get_session)
) -> list[KnowledgeDocOut]:
    if not q.strip():
        raise HTTPException(status_code=400, detail="empty query")
    hits = await semantic_search(session, q, k=k)
    return [
        KnowledgeDocOut(
            id=d.id, source_type=d.source_type, source_name=d.source_name, title=d.title,
            content=d.content, tool_name=d.tool_name, system=d.system, action=d.action,
            action_type=d.action_type, requires_approval=d.requires_approval,  # type: ignore[arg-type]
            similarity=sim,
        )
        for d, sim in hits
    ]


@router.get("/knowledge/{doc_id}", response_model=KnowledgeDocOut)
async def get_knowledge(doc_id: str, session: AsyncSession = Depends(get_session)) -> KnowledgeDocOut:
    d = await session.get(KnowledgeDocument, doc_id)
    if d is None:
        raise HTTPException(status_code=404, detail="knowledge document not found")
    return KnowledgeDocOut(
        id=d.id, source_type=d.source_type, source_name=d.source_name, title=d.title,
        content=d.content, tool_name=d.tool_name, system=d.system, action=d.action,
        action_type=d.action_type, requires_approval=d.requires_approval,  # type: ignore[arg-type]
    )


# ---------- planning ------------------------------------------------------


@router.post("/plans", response_model=PlanOut, status_code=201)
async def create_plan(payload: PlanRequest) -> PlanOut:
    async with SessionLocal() as session:
        try:
            steps, retrieved = await generate_plan(session, payload.request, k=8)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))

        wf = Workflow(request=payload.request, state="PLANNED", plan={"steps": steps})
        session.add(wf)
        await session.flush()
        for s in steps:
            session.add(
                WorkflowStep(
                    workflow_id=wf.id,
                    step_number=s["step_number"],
                    system=s["system"],
                    tool_name=s["tool_name"],
                    action=s["action"],
                    action_type=s["action_type"],
                    requires_approval=s["requires_approval"],
                    inputs=s["inputs"],
                    status="PENDING",
                    source_doc_id=s["source_doc_id"],
                    similarity=s["similarity"],
                )
            )
        await log_event(session, wf.id, "request_received", payload={"request": payload.request})
        await log_event(
            session,
            wf.id,
            "retrieval_performed",
            payload={"retrieved": [{"id": d.id, "title": d.title, "similarity": sim} for d, sim in retrieved]},
        )
        await log_event(
            session,
            wf.id,
            "plan_generated",
            payload={"steps": [{"step": s["step_number"], "tool": s["tool_name"]} for s in steps]},
        )
        await session.commit()

    return PlanOut(
        workflow_id=wf.id,
        request=wf.request,
        state="PLANNED",
        steps=[PlanStep(**s) for s in steps],
        retrieved_sources=[
            KnowledgeDocOut(
                id=d.id, source_type=d.source_type, source_name=d.source_name, title=d.title,
                content=d.content, tool_name=d.tool_name, system=d.system, action=d.action,
                action_type=d.action_type, requires_approval=d.requires_approval,  # type: ignore[arg-type]
                similarity=sim,
            )
            for d, sim in retrieved
        ],
    )


# ---------- workflows -----------------------------------------------------


def _workflow_to_out(wf: Workflow, steps: list[WorkflowStep]) -> WorkflowOut:
    return WorkflowOut(
        id=wf.id,
        request=wf.request,
        state=wf.state,  # type: ignore[arg-type]
        validation_status=wf.validation_status,
        result=wf.result or {},
        created_at=wf.created_at,
        updated_at=wf.updated_at,
        steps=[
            StepOut(
                step_number=s.step_number, system=s.system, tool_name=s.tool_name,
                action=s.action, action_type=s.action_type,  # type: ignore[arg-type]
                requires_approval=s.requires_approval, inputs=s.inputs or {},
                output=s.output, status=s.status, source_doc_id=s.source_doc_id,
                similarity=s.similarity, duration_ms=s.duration_ms,
            )
            for s in steps
        ],
    )


async def _load_workflow_full(session: AsyncSession, workflow_id: str) -> tuple[Workflow, list[WorkflowStep]]:
    wf = await session.get(Workflow, workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="workflow not found")
    steps = (
        (
            await session.execute(
                select(WorkflowStep)
                .where(WorkflowStep.workflow_id == workflow_id)
                .order_by(WorkflowStep.step_number)
            )
        )
        .scalars()
        .all()
    )
    return wf, steps


@router.get("/workflows/{workflow_id}", response_model=WorkflowOut)
async def get_workflow(workflow_id: str, session: AsyncSession = Depends(get_session)) -> WorkflowOut:
    wf, steps = await _load_workflow_full(session, workflow_id)
    return _workflow_to_out(wf, steps)


@router.get("/workflows", response_model=list[WorkflowOut])
async def list_workflows(session: AsyncSession = Depends(get_session)) -> list[WorkflowOut]:
    wfs = (await session.execute(select(Workflow).order_by(Workflow.created_at.desc()).limit(20))).scalars().all()
    out: list[WorkflowOut] = []
    for wf in wfs:
        steps = (
            (
                await session.execute(
                    select(WorkflowStep)
                    .where(WorkflowStep.workflow_id == wf.id)
                    .order_by(WorkflowStep.step_number)
                )
            )
            .scalars()
            .all()
        )
        out.append(_workflow_to_out(wf, steps))
    return out


@router.get("/workflows/{workflow_id}/logs", response_model=list[LogOut])
async def get_logs(workflow_id: str, session: AsyncSession = Depends(get_session)) -> list[LogOut]:
    logs = (
        (
            await session.execute(
                select(ExecutionLog)
                .where(ExecutionLog.workflow_id == workflow_id)
                .order_by(ExecutionLog.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        LogOut(
            event_type=l.event_type, step_number=l.step_number, system=l.system,
            tool_name=l.tool_name, status=l.status, payload=l.payload or {},
            created_at=l.created_at,
        )
        for l in logs
    ]


# ---------- execution / approval -----------------------------------------


async def _drive_graph(workflow_id: str, resume: bool = False, approved: bool = False) -> None:
    """Run the LangGraph until it pauses at an interrupt or completes."""
    graph = await get_compiled_graph()
    cfg = {"configurable": {"thread_id": workflow_id}}
    if resume:
        # Read the current cursor from Postgres (our durable source of truth) and
        # start a fresh graph invocation with approved=True so the paused step runs.
        async with SessionLocal() as s:
            all_steps = (
                await s.execute(
                    select(WorkflowStep)
                    .where(WorkflowStep.workflow_id == workflow_id)
                    .order_by(WorkflowStep.step_number)
                )
            ).scalars().all()
        completed = sum(1 for s in all_steps if s.status == "COMPLETED")
        input_state: Any = {
            "workflow_id": workflow_id, "cursor": completed,
            "total_steps": len(all_steps), "approved": approved, "pending_approval": False,
        }
    else:
        async with SessionLocal() as s:
            total = (
                await s.execute(
                    select(WorkflowStep).where(WorkflowStep.workflow_id == workflow_id)
                )
            ).scalars().all()
        input_state = {
            "workflow_id": workflow_id, "cursor": 0, "total_steps": len(total),
            "approved": False, "pending_approval": False,
        }
    async for _ in graph.astream(input_state, cfg):
        pass


@router.post("/workflows/{workflow_id}/start", response_model=WorkflowOut)
async def start_workflow(workflow_id: str) -> WorkflowOut:
    async with SessionLocal() as session:
        wf = await session.get(Workflow, workflow_id)
        if wf is None:
            raise HTTPException(status_code=404, detail="workflow not found")
        if wf.state != "PLANNED":
            raise HTTPException(status_code=409, detail=f"cannot start workflow in state {wf.state}")
        await log_event(session, workflow_id, "workflow_started", status="RUNNING")
        await session.commit()

    await _drive_graph(workflow_id, resume=False)

    async with SessionLocal() as session:
        wf, steps = await _load_workflow_full(session, workflow_id)
        return _workflow_to_out(wf, steps)


@router.post("/workflows/{workflow_id}/approve", response_model=WorkflowOut)
async def approve_workflow(workflow_id: str, decision: ApprovalDecision) -> WorkflowOut:
    async with SessionLocal() as session:
        wf = await session.get(Workflow, workflow_id)
        if wf is None:
            raise HTTPException(status_code=404, detail="workflow not found")
        if wf.state in _TERMINAL_STATES:
            raise HTTPException(status_code=409, detail=f"workflow is {wf.state}; cannot decide")
        if wf.state != "WAITING_FOR_APPROVAL":
            raise HTTPException(status_code=409, detail=f"workflow is {wf.state}, not awaiting approval")

        if decision.decision == "reject":
            wf.state = "REJECTED"
            await log_event(session, workflow_id, "approval_rejected", status="REJECTED", payload={"reason": decision.reason})
            await session.commit()
            _, steps = await _load_workflow_full(session, workflow_id)
            return _workflow_to_out(wf, steps)

        wf.state = "APPROVED"
        await log_event(session, workflow_id, "approval_granted", status="APPROVED", payload={"reason": decision.reason})
        await session.commit()

    # resume graph from checkpoint
    await _drive_graph(workflow_id, resume=True, approved=True)

    async with SessionLocal() as session:
        wf, steps = await _load_workflow_full(session, workflow_id)
        return _workflow_to_out(wf, steps)
