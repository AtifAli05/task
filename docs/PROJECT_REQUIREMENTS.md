# SentinelAI – Security & Compliance Intelligence Platform

An analyst submits a scenario and optional text evidence. The service records the input, plans a defensive assessment, selects applicable controls and policies, ranks sources and generates a structured draft. An independent reviewer can approve or reject it with a reason.

## Acceptance criteria

- Each authenticated principal can access only their organization. Review requires a distinct reviewer identity.
- Submissions survive worker downtime. Progress can be replayed from durable ordered events.
- Every finding includes severity, a risk, a gap, a concise justification, prioritized remediation and verifiable source excerpts. Missing information and uncertain conclusions are explicit.
- The service rejects unsupported evidence, disallowed requests and ungrounded output. Dependency failures never produce artificial findings.
- Operators can check liveness and readiness independently, correlate events without recording prompts in logs, and inspect the model and source versions for each draft.
- Tests exercise permission boundaries, input and output controls, retrieval and transitions. A separate live evaluation covers provider behavior.

## Scope

The platform provides decision support. Approval records a review of a specific assessment. It grants no authority to change systems or certify an organization. The initial evidence format is UTF-8 plain text or Markdown. Deployment requires an approved corpus, model endpoint and storage boundary.
