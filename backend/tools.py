"""Enterprise tool registry with simulated adapters.

The registry is an explicit allowlist. LLM output can never invoke an arbitrary
function; only tools registered here are executable, and only via ``execute_tool``.
"""
from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable


AdapterFn = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    system: str
    action_type: str
    adapter: AdapterFn
    expected_keys: tuple[str, ...]  # deterministic-validation contract


# -------- Simulated enterprise adapters -----------------------------------


async def _simulate(delay_ms: int = 250) -> None:
    await asyncio.sleep(delay_ms / 1000.0)


async def salesforce_create_customer(inputs: dict[str, Any]) -> dict[str, Any]:
    await _simulate(400)
    cid = f"SF-{random.randint(10_000, 99_999)}"
    return {
        "customer_id": cid,
        "system": "Salesforce",
        "name": inputs.get("customer_name") or inputs.get("name") or "Unknown Customer",
        "created_at": int(time.time()),
    }


async def salesforce_update_opportunity(inputs: dict[str, Any]) -> dict[str, Any]:
    await _simulate(350)
    return {
        "opportunity_id": inputs.get("opportunity_id", f"OPP-{random.randint(1000, 9999)}"),
        "stage": inputs.get("stage", "Closed Won"),
        "system": "Salesforce",
    }


async def sap_verify_customer(inputs: dict[str, Any]) -> dict[str, Any]:
    await _simulate(300)
    return {
        "sap_customer_id": f"SAP-{random.randint(9000, 9999)}",
        "verified": True,
        "system": "SAP",
        "source_customer_id": inputs.get("customer_id"),
    }


async def sap_create_invoice(inputs: dict[str, Any]) -> dict[str, Any]:
    await _simulate(400)
    return {
        "invoice_id": f"INV-{random.randint(100000, 999999)}",
        "system": "SAP",
        "customer_id": inputs.get("customer_id"),
        "amount": inputs.get("amount", 0),
    }


async def slack_send_notification(inputs: dict[str, Any]) -> dict[str, Any]:
    await _simulate(200)
    return {
        "delivered": True,
        "system": "Slack",
        "channel": inputs.get("channel", "#sales"),
        "message": inputs.get("message", "Workflow completed"),
    }


async def governance_validate_policy(inputs: dict[str, Any]) -> dict[str, Any]:
    await _simulate(150)
    return {"policy_passed": True, "system": "Governance"}


# -------- Registry --------------------------------------------------------

TOOL_REGISTRY: dict[str, ToolSpec] = {
    "salesforce.create_customer": ToolSpec(
        name="salesforce.create_customer",
        system="Salesforce",
        action_type="WRITE",
        adapter=salesforce_create_customer,
        expected_keys=("customer_id", "system"),
    ),
    "salesforce.update_opportunity": ToolSpec(
        name="salesforce.update_opportunity",
        system="Salesforce",
        action_type="WRITE",
        adapter=salesforce_update_opportunity,
        expected_keys=("opportunity_id", "system"),
    ),
    "sap.verify_customer": ToolSpec(
        name="sap.verify_customer",
        system="SAP",
        action_type="VALIDATE",
        adapter=sap_verify_customer,
        expected_keys=("sap_customer_id", "verified", "system"),
    ),
    "sap.create_invoice": ToolSpec(
        name="sap.create_invoice",
        system="SAP",
        action_type="WRITE",
        adapter=sap_create_invoice,
        expected_keys=("invoice_id", "system"),
    ),
    "slack.send_notification": ToolSpec(
        name="slack.send_notification",
        system="Slack",
        action_type="NOTIFY",
        adapter=slack_send_notification,
        expected_keys=("delivered", "system"),
    ),
    "governance.validate_policy": ToolSpec(
        name="governance.validate_policy",
        system="Governance",
        action_type="VALIDATE",
        adapter=governance_validate_policy,
        expected_keys=("policy_passed", "system"),
    ),
}


class UnknownToolError(Exception):
    """Raised when an LLM-generated plan references a tool that is not registered."""


async def execute_tool(tool_name: str, inputs: dict[str, Any]) -> dict[str, Any]:
    if tool_name not in TOOL_REGISTRY:
        raise UnknownToolError(f"Tool '{tool_name}' is not in the enterprise registry")
    return await TOOL_REGISTRY[tool_name].adapter(inputs)
