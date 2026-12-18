# Implementation status

## Acme release · 19 December 2026

The development database was migrated and seeded with AI-001 through AI-008 and the supplemental corpus using local MiniLM embeddings. See [Acme rules and limits](ACME.md).

- 26 backend tests passed on disposable PostgreSQL with pgvector and Redis. Tests include real local indexing, hybrid retrieval and reranking, tenant isolation, policy version replacement, PDF text extraction, PDF generation, PostgreSQL graph checkpoints, audit mutation detection and two-person approval. All three scenario tests substitute model responses to verify workflow contracts. They do not measure model quality.
- Two frontend tests, TypeScript checks, the Next production build, Python lint, dependency lock, Alembic upgrade, drift and downgrade checks passed. The standalone HTTP check verified readiness, three local identities, the case register and eight controls. Compose configuration validated. RAGAS imports succeeded.
- Live OpenAI and Azure responses, paid RAGAS scoring, actual OIDC issuer, scanned-page OCR, external telemetry, full browser interactions, Docker builds and hosted CI remain unverified. No production deployment was performed. The local Windows development servers were stopped after verification.

## Historical foundation record

**19 December 2026 · Local foundation verified. Live model evaluation and deployment acceptance remain open.**

## Implemented

- Python 3.12 FastAPI modular monolith, Pydantic v2 contracts, async SQLAlchemy repositories, Alembic schema, PostgreSQL with pgvector, Redis, Celery worker and durable dispatcher.
- Separate liveness and dependency readiness probes, local bearer identities, organization filtering, submission throttling, case audit events, text evidence, independent review, retry leases and stale-worker protection.
- LangGraph planning and assessment graph with typed LangChain tool calls, configurable OpenAI and Azure v1 adapters, embedding ingestion, lexical and cosine retrieval, reciprocal rank fusion and CPU cross-encoder reranking.
- Exact source-quote checks, severity ordering, uncertainty and evidence gaps. Example policies and selected NIST control summaries are identified as such. Reviewers can inspect the retained sources.
- Next.js App Router, TypeScript, Tailwind, a shadcn-style Button component, TanStack Query, Recharts, Lucide and authenticated SSE over fetch with polling recovery.
- JSON application logs, optional OpenTelemetry spans, optional LangSmith timing traces, live evaluation cases, environment template, bootstrap and verification scripts, Dockerfiles, Compose, CI workflow, runbook and architecture/security documents.

## Local verification

| Check | Outcome |
| --- | --- |
| Toolchain and locks | Python 3.12.16 and Node 22.24.0 installed locally. uv.lock check passed. npm generated package-lock.json |
| Backend tests | 19 passed with no skips against a disposable PostgreSQL 16.2 cluster with pgvector, community Windows Redis 7.4.11, and the downloaded cross-encoder. Includes SQLite unit tests, HTTP authorization, SSE replay, rejection, workflow recovery, graph and citation checks |
| PostgreSQL and broker | Alembic upgrade, drift check and downgrade passed. Readiness passed. A real Celery worker consumed a private Redis task and persisted a missing-credentials failure without generating a report |
| Retrieval | SQL hybrid search executed on pgvector using controlled test vectors and a test scorer. Real OpenVINO inference separately ranked the relevant document above an unrelated document |
| Python quality | Ruff lint and format checks passed across 28 Python files |
| Frontend | Both Node tests passed. TypeScript and the Next.js 16.5.3 production build passed. npm production dependency audit reported zero known vulnerabilities at check time |
| HTTP smoke tests | Started the standalone Next server and Uvicorn locally. Sign-in HTML, liveness, unauthorized request handling, proxy allowlist, readiness, both generated identities and organization case listing passed. Test servers stopped |
| Infrastructure | Docker Compose 5.8.1 validated the base file and CI override. No Docker engine was available. Container builds, Compose runtime and hosted GitHub Actions remain unverified |

## Decisions and open items

- Development access uses generated analyst and reviewer tokens. The prepared Windows setup includes local-only binaries in .tools and a private development cluster under .local. OpenVINO replaced ONNX Runtime after a Windows native import failure. The local API uses a selector event loop for psycopg.
- No provider credentials were supplied. New assessments remain disabled until both keys and an indexed corpus are present. Adapters were instantiated without network calls. The graph test uses test doubles for provider and retrieval boundaries. No live prompt, embedding, model response, end-to-end provider-backed approval or paid evaluation was run.
- Run the live evaluation and manual review procedure in DEVELOPMENT.md. Verify successful and failed provider calls, actual citation relevance, production-like concurrency, browser accessibility and stream recovery. No full browser automation or load test was performed.
- Validate Linux containers with PostgreSQL 17, worker supervision, provider availability, telemetry export and backup restoration in staging. The Windows helper uses local development tools only. No remote deployment or repository push was performed.
- The evidence format is one UTF-8 text or Markdown file per submission. The corpus is deployment-wide. Quotes verify against stored text, including summaries. Application events are mutable by privileged database operators. Complete the controls in SECURITY.md, including managed identity, isolated storage, key management, retention, immutable audit export and independent security review, before handling sensitive production data.
