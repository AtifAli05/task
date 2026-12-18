# Architecture

SentinelAI is a modular monolith. The HTTP server and Celery worker run the same Python package and use the same PostgreSQL schema. Next.js presents the workspace and forwards same-origin API requests. Only the web entry point needs to be exposed to the browser.

```mermaid
flowchart LR
  Browser --> Next
  Next --> FastAPI
  FastAPI --> PostgreSQL
  FastAPI --> Redis
  Dispatcher --> PostgreSQL
  Dispatcher --> Redis
  Redis --> Worker
  Worker --> PostgreSQL
  Worker --> LangGraph
  LangGraph --> Retrieval
  Retrieval --> PostgreSQL
  Retrieval --> Encoder
  LangGraph --> Provider
```

The API handles transport and identity. Application services own transactions and state transitions. Domain contracts define allowed inputs and outputs. Repositories scope queries. Infrastructure owns persistence, configuration, broker and model adapters. The graph consumes typed interfaces and has no arbitrary network or shell tool. Guardrails apply at intake and before release. Evaluation runs separately from request processing.

PostgreSQL holds the durable work queue, assessments, evidence, source snapshots and audit events. Redis delivers task identifiers. A dispatcher recovers unsent work and abandoned claims. Replayed events power progress without holding database connections during idle waits. A worker failure must leave either a retriable claim or a visible failure.

See AGENT_WORKFLOW.md and DATABASE_DESIGN.md for the transaction and grounding contracts.
