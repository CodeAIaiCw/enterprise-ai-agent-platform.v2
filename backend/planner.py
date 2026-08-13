"""Grounded planner. Uses retrieved capabilities as the only executable universe."""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from emergentintegrations.llm.chat import LlmChat, UserMessage
from sqlalchemy.ext.asyncio import AsyncSession

from governance import requires_approval
from models import KnowledgeDocument
from retrieval import semantic_search
from tools import TOOL_REGISTRY

log = logging.getLogger(__name__)

_LLM_KEY = os.environ["EMERGENT_LLM_KEY"]
_LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-5.4")
_LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "openai")


PLANNER_SYSTEM = """You are the Enterprise Grounded Planner.

You are given a BUSINESS REQUEST and a set of RETRIEVED CAPABILITIES (enterprise tools).
Your job is to produce an ordered execution plan that fulfils the request USING ONLY tools
from the retrieved capabilities set. Do NOT invent tools.

You MUST produce every step that is required to fulfil the request, including:
- WRITE steps (e.g. creating records) when the user asks to create/update something,
- VALIDATE steps when downstream systems need to verify data,
- NOTIFY steps when the user asks to inform/alert/notify a team.

Include ALL steps that materially contribute to satisfying the request. Do not omit
WRITE steps just because they require human approval — the platform handles approval;
your job is to plan.

Return STRICT JSON only (no markdown fencing, no prose) matching:
{
  "steps": [
    { "step_number": 1, "tool_name": "<exact tool_name from retrieved capabilities>",
      "inputs": { ... plausible fields inferred from the request ... },
      "rationale": "<one sentence>" }
  ]
}

Ordering rules:
- Order so preconditions are satisfied (e.g. verify BEFORE creating dependent records).
- If the request mentions a system by name (Salesforce, SAP, Slack) and a matching tool
  exists in the retrieved capabilities, you MUST include that tool.
"""


async def generate_plan(
    session: AsyncSession, request: str, k: int = 8
) -> tuple[list[dict[str, Any]], list[tuple[KnowledgeDocument, float]]]:
    """Return (steps, retrieved_docs). Steps are enriched with governance metadata."""
    retrieved = await semantic_search(session, request, k=k)
    if not retrieved:
        raise ValueError("Knowledge base is empty - no capabilities available")

    catalog = [
        {
            "tool_name": d.tool_name,
            "system": d.system,
            "action_type": d.action_type,
            "title": d.title,
            "description": d.content,
            "requires_approval": d.requires_approval,
        }
        for d, _ in retrieved
    ]

    user_prompt = (
        f"BUSINESS REQUEST:\n{request}\n\n"
        f"RETRIEVED CAPABILITIES (the ONLY tools you may use):\n"
        f"{json.dumps(catalog, indent=2)}\n\n"
        "Produce the execution plan JSON now."
    )

    chat = LlmChat(
        api_key=_LLM_KEY,
        session_id=f"planner-{os.urandom(4).hex()}",
        system_message=PLANNER_SYSTEM,
    ).with_model(_LLM_PROVIDER, _LLM_MODEL)

    raw = await chat.send_message(UserMessage(text=user_prompt))
    raw_text = raw if isinstance(raw, str) else getattr(raw, "content", str(raw))
    parsed = _extract_json(raw_text)

    tool_to_doc = {d.tool_name: (d, s) for d, s in retrieved}
    steps: list[dict[str, Any]] = []
    for idx, s in enumerate(parsed.get("steps", []), start=1):
        tool_name = s.get("tool_name")
        # HARD GROUNDING: reject anything not in the retrieved set AND not in the registry.
        if tool_name not in tool_to_doc or tool_name not in TOOL_REGISTRY:
            log.warning("Planner emitted ungrounded tool %s - skipping", tool_name)
            continue
        doc, sim = tool_to_doc[tool_name]
        steps.append(
            {
                "step_number": idx,
                "system": doc.system,
                "tool_name": tool_name,
                "action": doc.action,
                "action_type": doc.action_type,
                "requires_approval": requires_approval(doc.action_type, tool_name),
                "inputs": s.get("inputs", {}) or {},
                "source_doc_id": doc.id,
                "source_title": doc.title,
                "similarity": float(sim),
            }
        )
    if not steps:
        raise ValueError("Planner produced no grounded steps")
    return steps, retrieved


def _extract_json(text: str) -> dict[str, Any]:
    """Best-effort JSON extraction from an LLM response."""
    text = text.strip()
    # strip markdown fences if present
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # try to grab the first {...} block
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise
