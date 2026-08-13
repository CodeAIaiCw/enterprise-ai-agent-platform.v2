"""Deterministic workflow validation (not LLM-driven)."""
from __future__ import annotations

from models import WorkflowStep
from tools import TOOL_REGISTRY


def validate_step(step: WorkflowStep) -> tuple[bool, str]:
    """Return (passed, reason) for a single completed step."""
    if step.status != "COMPLETED":
        return False, f"step {step.step_number} status={step.status}"
    spec = TOOL_REGISTRY.get(step.tool_name)
    if spec is None:
        return False, f"unknown tool {step.tool_name}"
    if not isinstance(step.output, dict):
        return False, f"step {step.step_number} has no output"
    missing = [k for k in spec.expected_keys if k not in step.output]
    if missing:
        return False, f"step {step.step_number} missing keys {missing}"
    # VALIDATE steps must not report verified=False
    if step.action_type == "VALIDATE" and step.output.get("verified") is False:
        return False, f"step {step.step_number} verification failed"
    return True, "ok"


def validate_workflow(steps: list[WorkflowStep]) -> tuple[bool, list[str]]:
    if not steps:
        return False, ["no steps"]
    reasons: list[str] = []
    all_ok = True
    for s in steps:
        ok, r = validate_step(s)
        if not ok:
            all_ok = False
            reasons.append(r)
    return all_ok, reasons
