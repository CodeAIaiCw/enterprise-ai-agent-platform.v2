"""Seed data for the Enterprise Capability Knowledge Base."""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models import KnowledgeDocument
from retrieval import embed_batch

log = logging.getLogger(__name__)


SEED_CAPABILITIES: list[dict] = [
    {
        "source_type": "capability_doc",
        "source_name": "Salesforce Ops Playbook",
        "title": "Create Customer in Salesforce",
        "content": (
            "Creates a new customer account in Salesforce. Use this capability when a business "
            "request requires creating a customer, account, or onboarding record. Typical inputs: "
            "customer_name, email, phone, company, billing_address."
        ),
        "tool_name": "salesforce.create_customer",
        "system": "Salesforce",
        "action": "create_customer",
        "action_type": "WRITE",
        "requires_approval": True,
    },
    {
        "source_type": "capability_doc",
        "source_name": "SAP Integration Guide",
        "title": "Verify Customer in SAP",
        "content": (
            "Verify that a customer exists and is valid in SAP. Use this capability whenever a "
            "downstream system requires SAP-side confirmation of a customer record. Returns SAP "
            "customer id and a verified boolean flag."
        ),
        "tool_name": "sap.verify_customer",
        "system": "SAP",
        "action": "verify_customer",
        "action_type": "VALIDATE",
        "requires_approval": False,
    },
    {
        "source_type": "capability_doc",
        "source_name": "Slack Workspace Playbook",
        "title": "Send Notification to Sales Team in Slack",
        "content": (
            "Send a workflow status notification to a Slack channel. Use this capability to "
            "inform the sales team, alert stakeholders, or announce workflow completion. "
            "Typical inputs: channel, message."
        ),
        "tool_name": "slack.send_notification",
        "system": "Slack",
        "action": "send_notification",
        "action_type": "NOTIFY",
        "requires_approval": False,
    },
    {
        "source_type": "capability_doc",
        "source_name": "Salesforce Ops Playbook",
        "title": "Update Opportunity in Salesforce",
        "content": (
            "Updates an existing opportunity record in Salesforce. Use to change stage, amount, "
            "or close date. Requires opportunity id."
        ),
        "tool_name": "salesforce.update_opportunity",
        "system": "Salesforce",
        "action": "update_opportunity",
        "action_type": "WRITE",
        "requires_approval": True,
    },
    {
        "source_type": "capability_doc",
        "source_name": "SAP Integration Guide",
        "title": "Create Invoice in SAP",
        "content": (
            "Creates a new invoice in SAP for a verified customer. Use only after verifying the "
            "customer. Requires customer id and line items."
        ),
        "tool_name": "sap.create_invoice",
        "system": "SAP",
        "action": "create_invoice",
        "action_type": "WRITE",
        "requires_approval": True,
    },
    {
        "source_type": "capability_doc",
        "source_name": "Compliance Runbook",
        "title": "Validate Data Governance Policy",
        "content": (
            "Validate that a proposed action complies with data governance policy: PII handling, "
            "retention, and regional restrictions."
        ),
        "tool_name": "governance.validate_policy",
        "system": "Governance",
        "action": "validate_policy",
        "action_type": "VALIDATE",
        "requires_approval": False,
    },
]


async def seed_knowledge_base(session: AsyncSession) -> int:
    """Insert seed capabilities with embeddings if the table is empty. Returns number inserted."""
    existing = (await session.execute(select(KnowledgeDocument.id))).first()
    if existing:
        log.info("Knowledge base already seeded, skipping.")
        return 0

    texts = [f"{c['title']}\n{c['content']}" for c in SEED_CAPABILITIES]
    log.info("Computing embeddings for %d seed capabilities...", len(texts))
    vectors = embed_batch(texts)

    for cap, vec in zip(SEED_CAPABILITIES, vectors):
        doc = KnowledgeDocument(
            **cap,
            doc_metadata={},
            embedding=vec,
        )
        session.add(doc)
    await session.commit()
    log.info("Seeded %d capabilities.", len(SEED_CAPABILITIES))
    return len(SEED_CAPABILITIES)
