# Security

## Trust and identity

OIDC mode verifies RS256 bearer signatures, issuer, audience and required claims. Local bootstrap creates separate random bearer tokens and stores SHA-256 digests in configuration. Each digest maps to one organization, actor and role. Keep the plaintext token file private. Use a stable actor ID across roles so self-review checks remain meaningful. Remove compromised digests and restart API instances. Rotation does not terminate a stream already opened, which can last up to two minutes.

The web client holds the bearer in memory. Next forwards requests to fixed routes, with no browser-visible provider credentials. API queries scope assessment access by organization and reviewer decisions use a row lock. Anyone in the same organization with a valid token can inspect full evidence. The baseline index is shared. Reviewer-uploaded PDF chunks are scoped by organization and active version. Never put confidential tenant policies in that shared index.

## Data handling

- Only submit authorized, sanitized information. Both planning and generation transmit case text to the model endpoint. Embedding requests include corpus text and generated queries. The cross-encoder and default MiniLM embeddings run locally. PDF parsing runs in the API process. Isolate document extraction and enforce CPU and memory limits before production.
- UTF-8 text is decoded in the browser and submitted as JSON. Intake limits and pattern checks reject selected secrets, control characters and unsafe instructions. These checks miss obfuscated inputs and may reject legitimate evidence.
- Source quotes are checked against retained text. A reviewer must independently assess interpretation, relevance and applicability. Review has no external execution privileges.
- App logs use allowlisted metadata. Automatic LangChain tracing is disabled. Optional LangSmith export sends successful assessment duration with empty inputs and outputs. OpenTelemetry spans omit exception content. Verify third-party logs and collectors before enabling exports. See [LangSmith privacy controls](https://docs.langchain.com/langsmith/mask-inputs-outputs).
- PostgreSQL contains readable evidence, recommendations, review reasons and snapshots. Compose uses local volumes with no application encryption or expiration jobs. Never distribute .env, .local, private database backups or provider logs.

## Deployment gates

1. Introduce organizational SSO with MFA, short-lived authorization, revocation, independently administered reviewer assignments, row-level policies and tenant-specific policy storage where required.
2. Provision TLS for ingress, database and broker, private endpoints, outbound allowlists, isolated runtime credentials, encrypted storage, secret rotation and separate migration privileges. Replace the Compose bootstrap administrator and avoid sharing the full environment across roles.
3. Enforce ingress rate, size and concurrency limits, provider budgets, corporate DLP and malware controls for any future binary parsers. Harden CSP with nonces and review third-party dependencies, images, model licenses and artifact provenance.
4. Set approved retention and deletion schedules, backup and restore objectives, provider processing agreements and regional constraints. Export audit records to immutable storage and add access auditing for reads and authentication denials.
5. Verify adversarial, tenant-isolation, load, recovery and incident-response scenarios. Establish alerting on failure rates, queue age, unusual access and provider errors. Have a qualified control owner approve the corpus and reviewer procedures.

For a suspected leak, suspend submissions, revoke affected credentials, isolate the deployment, preserve authorized audit evidence and follow the organization's incident process. Do not include raw evidence or credentials in bug reports.
