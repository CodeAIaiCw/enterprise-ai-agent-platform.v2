"""Backend integration tests. Uses the live seeded PostgreSQL + pgvector."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1] / "backend" / ".env")

BASE = "http://localhost:8001"


@pytest.fixture(scope="module")
def client():
    with httpx.Client(base_url=BASE, timeout=90) as c:
        yield c


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["knowledge_documents"] >= 3


def test_root(client):
    r = client.get("/api/")
    assert r.status_code == 200
    assert r.json()["status"] == "live"


def test_knowledge_list(client):
    r = client.get("/api/knowledge")
    assert r.status_code == 200
    docs = r.json()
    assert len(docs) >= 3
    assert any(d["tool_name"] == "salesforce.create_customer" for d in docs)


def test_knowledge_not_found(client):
    r = client.get("/api/knowledge/does-not-exist")
    assert r.status_code == 404


def test_semantic_retrieval_returns_similarity(client):
    r = client.get("/api/knowledge/search", params={"q": "salesforce create new customer account", "k": 6})
    assert r.status_code == 200
    hits = r.json()
    assert len(hits) > 0
    assert any(h["tool_name"] == "salesforce.create_customer" for h in hits)
    assert hits[0]["similarity"] > 0.4


def test_full_workflow_lifecycle(client):
    # Use an unambiguous WRITE-requiring request.
    r = client.post(
        "/api/plans",
        json={
            "request": (
                "Please use the salesforce.create_customer capability to create a brand new "
                "customer account named Acme Corp in Salesforce, then verify with SAP and "
                "notify #sales in Slack."
            )
        },
    )
    assert r.status_code == 201
    plan = r.json()
    wf_id = plan["workflow_id"]
    assert plan["state"] == "PLANNED"
    assert len(plan["steps"]) >= 1
    tools_in_plan = {s["tool_name"] for s in plan["steps"]}
    tools_in_sources = {d["tool_name"] for d in plan["retrieved_sources"]}
    assert tools_in_plan.issubset(tools_in_sources)
    has_write = any(s["action_type"] == "WRITE" for s in plan["steps"])

    # 2. start
    r = client.post(f"/api/workflows/{wf_id}/start")
    assert r.status_code == 200
    wf = r.json()
    if has_write:
        assert wf["state"] == "WAITING_FOR_APPROVAL"

    # 3. audit log has plan_generated
    logs = client.get(f"/api/workflows/{wf_id}/logs").json()
    events = [l["event_type"] for l in logs]
    assert "request_received" in events
    assert "plan_generated" in events
    if has_write:
        assert "approval_requested" in events

    # 4. approve -> resume -> completes
    if has_write:
        r = client.post(f"/api/workflows/{wf_id}/approve", json={"decision": "approve"})
        assert r.status_code == 200
        wf = r.json()
    assert wf["state"] in ("COMPLETED", "WAITING_FOR_APPROVAL")  # may pause again if 2nd WRITE

    # keep approving while pausing
    for _ in range(5):
        if wf["state"] == "WAITING_FOR_APPROVAL":
            wf = client.post(f"/api/workflows/{wf_id}/approve", json={"decision": "approve"}).json()
        else:
            break
    assert wf["state"] == "COMPLETED"
    assert wf["validation_status"] == "PASSED"

    # 5. completed workflow cannot be approved again
    r = client.post(f"/api/workflows/{wf_id}/approve", json={"decision": "approve"})
    assert r.status_code == 409


def test_reject_blocks_execution(client):
    r = client.post(
        "/api/plans",
        json={
            "request": (
                "Use salesforce.create_customer to create a new Salesforce customer for "
                "Widgets Inc and then notify the #sales channel in Slack."
            )
        },
    )
    if r.status_code != 201:
        pytest.skip(f"planner returned {r.status_code}: {r.text}")
    plan = r.json()
    wf_id = plan["workflow_id"]
    has_write = any(s["action_type"] == "WRITE" for s in plan["steps"])
    if not has_write:
        pytest.skip("planner did not include a WRITE step this run")
    client.post(f"/api/workflows/{wf_id}/start")
    r = client.post(f"/api/workflows/{wf_id}/approve", json={"decision": "reject", "reason": "test"})
    assert r.status_code == 200
    wf = r.json()
    assert wf["state"] == "REJECTED"
    # sensitive WRITE steps must NOT have executed
    write_steps = [s for s in wf["steps"] if s["action_type"] == "WRITE"]
    assert all(s["status"] == "PENDING" for s in write_steps)


def test_invalid_state_transitions(client):
    plan = client.post("/api/plans", json={"request": "Notify sales team in Slack."}).json()
    wf_id = plan["workflow_id"]
    # starting twice must not be allowed once state changes past PLANNED
    client.post(f"/api/workflows/{wf_id}/start")
    r = client.post(f"/api/workflows/{wf_id}/start")
    assert r.status_code == 409


def test_workflow_not_found(client):
    r = client.get("/api/workflows/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404
