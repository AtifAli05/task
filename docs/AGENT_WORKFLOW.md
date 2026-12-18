# Assessment workflow

The active Acme workflow in app/acme.py supersedes the original single-pass design described below. See [the Acme rules](ACME.md). Each attempt has PostgreSQL checkpoints, mandatory Acme controls and one optional refinement.

## Original workflow

1. The API authenticates an analyst, validates bounded text and records a queued case plus source hashes. A dispatcher publishes only organization and case identifiers.
2. A Celery worker locks the case, records the attempt, provider, model, prompt version, embedding configuration and reranker revision, then starts LangGraph. The graph uses in-memory typed state. Durable milestones are stored independently. Interrupted attempts restart from planning.
3. The planner returns one to four allowed domains, a query, a policy-search flag and a short selection justification. The application always includes the scenario, provided evidence and framework retrieval. The planner cannot choose executable functions or external addresses.
4. A LangChain tool combines pgvector cosine distance and PostgreSQL text ranking by reciprocal rank fusion. Up to 20 candidates are scored by the pinned [MS MARCO MiniLM cross-encoder](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/tree/233902d25c440f23af6f7d6e94d2946bac0bee0a) using OpenVINO. Up to six references and the submitted sources are snapshotted.
5. The writer uses structured output to produce risks, gaps, supporting reasons, remediation, uncertainty and missing information. Every finding must quote an available control and a scenario or evidence excerpt verbatim. The validator rejects invented quotations and orders findings by severity. A draft without findings must state missing information.
6. Reviewers inspect the snapshots, compare claims to the source and approve or reject with a reason. An approval is a recorded judgment on this draft only. A failed assessment contains a safe failure code and requires a fresh submission after correction.

## Verification boundaries

The included control text consists of local summaries of selected [NIST SP 800-53 Rev. 5 controls](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final). Quotes are verified against those summaries. Illustrative policies are clearly labeled. Neither citation matching nor the model establishes applicability or certification. The audit stores concise rationales and provenance, without private reasoning or raw provider transcripts.
