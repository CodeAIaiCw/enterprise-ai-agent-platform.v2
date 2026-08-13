# Enterprise AI Agent Platform

Grounded planning · RAG · Human-in-the-loop approval · Durable execution · Audit trail.

Take a natural-language business request → semantic retrieval over an enterprise capability
knowledge base → grounded LLM planner → governance gate → LangGraph orchestration → durable,
audited tool execution → deterministic validation.

**This is not a chatbot.** AI proposes actions. Governance controls execution.

## Demo flow

`Generate → Run → Approval Required → Approve → Resume → Execute → Validate → Completed`

## Stack

| Layer | Tech |
|---|---|
| Frontend | React 19 · TypeScript · Vite · Tailwind · framer-motion · sonner |
| Backend | FastAPI · Pydantic · SQLAlchemy 2 (async) · psycopg |
| Retrieval | FastEmbed (`BAAI/bge-small-en-v1.5`) · pgvector cosine search |
| Planner | GPT-5.4 (via emergentintegrations) — grounded strictly in retrieved capabilities |
| Orchestration | LangGraph + Postgres checkpointer (durable, resumable) |
| Data | PostgreSQL 16 + pgvector |
| Tests | pytest |

## Architecture

```
User request
  → embed (FastEmbed)
  → pgvector cosine search  (top-k enterprise capabilities)
  → grounded planner        (LLM constrained to retrieved tool set)
  → governance policy       (WRITE → approval required)
  → LangGraph execution     (durable checkpoints, pause/resume)
  → tool registry           (explicit allowlist, no arbitrary functions)
  → deterministic validation
  → audit log
```

Key safety property: **the LLM cannot invoke an arbitrary Python function.**
The planner is constrained to the retrieved capability set, and every executable
tool must be present in `backend/tools.py::TOOL_REGISTRY`.

## Local development

```bash
# PostgreSQL 16 + pgvector must be running on localhost:5432
createdb agentdb && psql agentdb -c 'CREATE EXTENSION vector'

cd backend && pip install -r requirements.txt
DATABASE_URL=postgresql+asyncpg://agentuser:agentpass@localhost:5432/agentdb \
DATABASE_URL_SYNC=postgresql://agentuser:agentpass@localhost:5432/agentdb \
EMERGENT_LLM_KEY=sk-emergent-... \
uvicorn server:app --port 8001 --reload

cd ../frontend && yarn install && yarn dev
```

## Docker

```bash
cp .env.example .env  # set EMERGENT_LLM_KEY
docker compose up --build
```

## Tests

```bash
pytest tests -v
```

Covers: health, knowledge retrieval, missing docs, semantic similarity, grounded planning,
source attribution, workflow creation, approval pause, resume, rejection blocks writes,
invalid state transitions, audit-log emission, deterministic validation.

## API

- `GET  /api/health`
- `GET  /api/knowledge` · `GET /api/knowledge/{id}` · `GET /api/knowledge/search?q=`
- `POST /api/plans`                     — generate grounded plan (creates workflow)
- `GET  /api/workflows` · `GET /api/workflows/{id}` · `GET /api/workflows/{id}/logs`
- `POST /api/workflows/{id}/start`      — begin execution (pauses at first WRITE)
- `POST /api/workflows/{id}/approve`    — `{decision: "approve" | "reject"}`

OpenAPI: `/docs`

## Simulated adapters

`salesforce.create_customer`, `salesforce.update_opportunity`, `sap.verify_customer`,
`sap.create_invoice`, `slack.send_notification`, `governance.validate_policy`.
Each has a deterministic contract in `TOOL_REGISTRY.expected_keys` used by validation.
Swap in authenticated integrations by replacing the adapter functions.

## Deployment (Railway)

- Provision Postgres + enable `pgvector`.
- Set `DATABASE_URL`, `DATABASE_URL_SYNC`, `EMERGENT_LLM_KEY`, `CORS_ORIGINS`.
- Frontend: `yarn build`, serve `build/` with any static host; set `REACT_APP_BACKEND_URL`.
- Backend: `uvicorn server:app --host 0.0.0.0 --port $PORT`.

## Directory layout

```
backend/
  server.py         FastAPI entrypoint + lifespan (schema + seed)
  api.py            REST routes
  db.py             SQLAlchemy async engine
  models.py         ORM (KnowledgeDocument w/ Vector, Workflow, WorkflowStep, ExecutionLog)
  schemas.py        Pydantic request/response models
  knowledge.py      Seed capabilities + embeddings
  retrieval.py      FastEmbed + pgvector cosine search
  planner.py        Grounded LLM planner (GPT-5.4)
  governance.py     Approval policy
  tools.py          Enterprise tool registry (explicit allowlist)
  graph.py          LangGraph state machine w/ Postgres checkpointer
  validation.py     Deterministic outcome validation
  audit.py          Structured audit logging
frontend/
  src/App.tsx       Enterprise orchestration console UI
  src/api.ts        Typed API client
  src/types.ts      Domain types
tests/
  test_backend.py   Integration tests
```
