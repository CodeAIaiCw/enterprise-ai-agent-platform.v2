"""Pydantic API schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ActionType = Literal["WRITE", "VALIDATE", "NOTIFY"]
WorkflowState = Literal[
    "PLANNED",
    "RUNNING",
    "WAITING_FOR_APPROVAL",
    "APPROVED",
    "REJECTED",
    "COMPLETED",
    "FAILED",
]


class KnowledgeDocOut(BaseModel):
    id: str
    source_type: str
    source_name: str
    title: str
    content: str
    tool_name: str
    system: str
    action: str
    action_type: ActionType
    requires_approval: bool
    similarity: float | None = None


class PlanRequest(BaseModel):
    request: str = Field(..., min_length=3, max_length=2000)


class PlanStep(BaseModel):
    step_number: int
    system: str
    tool_name: str
    action: str
    action_type: ActionType
    requires_approval: bool
    inputs: dict[str, Any] = Field(default_factory=dict)
    source_doc_id: str
    source_title: str
    similarity: float


class PlanOut(BaseModel):
    workflow_id: str
    request: str
    state: WorkflowState
    steps: list[PlanStep]
    retrieved_sources: list[KnowledgeDocOut]


class StepOut(BaseModel):
    step_number: int
    system: str
    tool_name: str
    action: str
    action_type: ActionType
    requires_approval: bool
    inputs: dict[str, Any]
    output: dict[str, Any] | None
    status: str
    source_doc_id: str | None
    similarity: float | None
    duration_ms: int | None


class LogOut(BaseModel):
    event_type: str
    step_number: int | None
    system: str | None
    tool_name: str | None
    status: str | None
    payload: dict[str, Any]
    created_at: datetime


class WorkflowOut(BaseModel):
    id: str
    request: str
    state: WorkflowState
    validation_status: str | None
    steps: list[StepOut]
    result: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ApprovalDecision(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str | None = None
