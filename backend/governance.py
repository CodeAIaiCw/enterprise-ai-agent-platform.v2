"""Policy layer. AI proposes, governance decides what runs automatically."""
from __future__ import annotations

# Default policy: WRITE requires human approval; VALIDATE / NOTIFY are automatic.
# Extend by adding rules keyed by action_type (or tool_name for tool-specific overrides).
POLICY_APPROVAL_REQUIRED: dict[str, bool] = {
    "WRITE": True,
    "VALIDATE": False,
    "NOTIFY": False,
}


def requires_approval(action_type: str, tool_name: str | None = None) -> bool:
    """Return True if the given action_type / tool requires human approval before execution."""
    return POLICY_APPROVAL_REQUIRED.get(action_type, True)
