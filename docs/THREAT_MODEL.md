# Threat model

Protected assets include evidence, policy content, provider credentials, assessment integrity and reviewer identity. Trust boundaries separate browser, same-origin gateway, API, PostgreSQL, Redis, worker, model endpoints and optional telemetry collectors. Administrators and corpus maintainers are trusted operators.

| Threat | Implemented defense | Residual risk and required review |
| --- | --- | --- |
| Stolen bearer or forged role | Random development tokens, digest lookup and server-side role checks | Long-lived token replay requires managed identity and revocation |
| Access to another organization's case | Organization predicates on reads, events and writes | Shared administrator role and shared corpus require stronger deployment isolation |
| Malicious instructions in evidence | Bounded text, pattern screening, untrusted-data prompts, fixed retrieval tool, no action tools | Adaptive attacks can still mislead the model. Test indirect injection and require human validation |
| Fabricated source or misleading recommendation | Source IDs and exact substrings checked, source text retained | Exact text can be irrelevant. Review the original publication and operational context |
| Replayed worker task or competing decisions | Locked claims, attempt numbers, state checks and ordered audit writes | A crashed attempt may incur additional provider charges |
| Evidence leakage | No raw application payload logging, opt-in telemetry, React text rendering | Database, upstream providers and infrastructure logs need independent controls |
| Loss or modification of audit history | Event sequence uniqueness, input and report digests, transactional state changes | Privileged database writers can alter history. Add immutable external archiving |
| Resource exhaustion | Body limits, per-analyst submission limit, bounded graph and worker timeout | Apply global and per-tenant quotas, stream limits and operational monitoring |

Use the [OWASP prompt injection guidance](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html) when expanding adversarial evaluations. Review the threat model whenever a tool gains new data access or write authority.
