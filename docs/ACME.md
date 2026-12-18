# Acme AI assessment rules

Acme Financial Services uses AI-001 through AI-008 as the mandatory baseline. Alembic revision 0002 seeds the authoritative register. Each assessment reads all eight requirements from PostgreSQL. The index command embeds the same records, together with the supplemental library. The eight baseline records are included directly so retrieval rank cannot omit a required control. The supplemental search excludes these duplicates.

| ID | Requirement |
| --- | --- |
| AI-001 | Identify an accountable business owner. |
| AI-002 | Apply appropriate controls to sensitive and confidential data. |
| AI-003 | Require human oversight for AI-assisted business decisions. |
| AI-004 | Implement appropriate logging and monitoring. |
| AI-005 | Define access controls for users and services. |
| AI-006 | Assess third-party AI security before use. |
| AI-007 | Document intended use and limitations. |
| AI-008 | Require additional pre-deployment review for high-risk AI applications, including consequential employment decisions. |

The library includes local summaries of [NIST CSF 2.0](https://www.nist.gov/cyberframework), [NIST SP 800-53](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final) and [OWASP sensitive information disclosure guidance](https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/). Verify quotations against the displayed snapshots and confirm applicability with a control owner. The example EX policies in the legacy corpus are excluded at indexing.

## Execution

The analyst can edit Customer Support Assistant, Internal Security Assistant or Automated Employee Decisions, or enter a custom use case. The planner classifies intent, extracts entities and selects domains and supplemental policy search. The worker can read the control register and search authorized documents. It cannot act on business systems. Submitted and retrieved text is screened as untrusted data. The graph records tool selection, model latency, reported token counts, source versions and hashes. A second model pass checks support for claims. It can request one new query. Repeated queries, unsupported claims after refinement, invalid quotes and invalid scores fail closed.

Each attempt has a separate PostgreSQL checkpoint thread. Interruptions restart from planning on a new attempt. Review is a durable application transaction outside the graph. Checkpoints can contain sensitive content and require the same controls as evidence. Provision LangGraph tables before restricting worker DDL. The graph has a 480-second wall-time limit, a recursion limit of 10 and a cumulative reported-token cutoff of 85,000 checked after calls. Provider retries are bounded. Costs for transport retries may exceed recorded usage.

## Decisions

Scores require a supported gap, exact case evidence and a reason for both factors. The model selects likelihood and impact from 1 to 5. Python validates and multiplies them. Low spans 1–4, medium 5–11, high 12–19 and critical 20–25. Remediation is ranked by descending score with unscored actions last. Unknowns carry clarification questions and no risk score. Missing evidence alone never establishes a failure.

A critical gap leads to Reject. High-risk uses, unmet controls and unresolved evidence lead to Additional Review Required. Partial satisfaction otherwise leads to Approve with Conditions. Otherwise the recommendation is Approve. These thresholds and ordering are proposed organizational defaults pending Acme sign-off.

Consequential employment uses, including recommendations used as primary input to promotions, must follow AI-008. A conservative keyword screen complements model classification and can flag ambiguous cases. High-risk approval requires two separate reviewers, neither of whom submitted the case. One rejection is final. Approval records judgment on a report and does not deploy the system.

## Data and reports

- POST /api/extract accepts analyst PDF evidence. POST /api/knowledge accepts reviewer policy PDFs. Both take name, domain and base64 content. PDF limits are 3 MB and 16 pages. Pages with fewer than 20 text characters use Tesseract. Only normalized text, hashes and metadata are retained. Case evidence is capped at 16,000 characters.
- GET /api/knowledge returns the control register and organization-scoped document metadata. Re-uploading the same filename archives prior chunks. Search is restricted to active entries within selected domains and the current embedding configuration. Local MiniLM vectors are zero-padded from 384 to 1,536 dimensions to share the existing cosine index.
- GET /api/assessments/{id} returns JSON. Append /pdf to download the assessment. The UI links quotes to snapshots. HMAC chaining covers event sequence, actor, stage and metadata, with report and source digests. This cannot prevent rollback of the entire database. Preserve an independent audit archive. Legacy unsigned history has weaker assurance.
- The optional [RAGAS faithfulness evaluation](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/) uses actual provider calls. Evaluate recommendations and calibration separately with Acme reviewers.

## Deployment limits

Use synthetic data until security approval. Pattern masking covers common email addresses, digit sequences and selected labeled fields. It is incomplete for names and other personal data. Prompt-injection filters and model verification are fallible. Isolate PDF parsing, add workload quotas, enforce database-level tenant boundaries, review provider terms, use an independent secret manager for AUDIT_KEY and establish retention and recovery procedures. Verify OIDC integration with trusted claims and the target identity provider. See SECURITY.md for the release gates.
