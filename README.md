# SentinelAI – Security & Compliance Intelligence Platform

SentinelAI helps analysts turn a scenario and supporting text into a reviewable assessment. Reviewers can inspect exact quotations, source snapshots, missing information, recommendations and the workflow history before recording a decision.

## Acme Financial Services

The active workflow assesses AI-001 through AI-008 on every case. See [Acme assessment rules](docs/ACME.md) for authority, risk thresholds, training examples, review and verification limits.

On this prepared Windows machine the database and offline index have already been seeded. Set MODEL_KEY in .env for your approved model endpoint and run the following command from PowerShell. Leave credentials blank to browse the register and policy library without model calls.

```powershell
.\backend\.venv\Scripts\python.exe scripts\windows_dev.py
```

Sign in using .local/tokens.json. Choose New assessment to edit a supplied scenario or enter a custom one. The reviewer manages policy PDFs and decisions. Use oversight for the second approval on high-risk cases. On Windows, scanned pages require an English Tesseract installation on PATH. The Docker image includes Tesseract.

## Start with Docker Compose

Use Docker Compose with Linux containers. On a fresh checkout run `python scripts/bootstrap.py` once. Skip that command when `.env` and `.local/tokens.json` already exist.

```sh
docker compose up --build -d
```

Open [the workspace](http://127.0.0.1:3000) and sign in with a token from `.local/tokens.json`. The register and health endpoints work independently of provider setup. To enable new assessments, set MODEL_KEY in `.env` for your approved chat provider, review the shared example corpus, then run the following commands. The default local MiniLM embedding model runs on CPU. When EMBED_PROVIDER is openai or azure, configure EMBED_KEY and EMBED_NAME. Remote indexing sends text to that provider and can incur charges.

```sh
docker compose up -d
docker compose run --rm api python -m app.retrieval
```

Use synthetic data for initial testing. The eight Acme requirements are authoritative. Supplemental framework text is paraphrased. Review [implementation status](docs/IMPLEMENTATION_STATUS.md) and [security requirements](docs/SECURITY.md) before connecting real evidence.

## Configuration and verification

Keep AUDIT_KEY stable and secret. For OIDC bearer validation set OIDC_ISSUER, OIDC_AUDIENCE and OIDC_JWKS to the issuer, API audience and HTTPS signing-key URL. This disables local tokens. Require authoritative sub, org, role, iat and exp claims. The UI accepts a bearer token directly. Use analyst or reviewer as role. For Azure set the provider to azure and set AZURE_BASE_URL to the HTTPS resource URL ending /openai/v1/ and MODEL_NAME to the deployment.

Check /health/live and /health/ready through the web port. Run the development guide's tests before deployment. The following cost-incurring command measures RAGAS faithfulness on the three use cases after indexing and credential setup.

```sh
docker compose run --rm worker python -m evaluation.acme_eval
```

Rebuild after corpus changes, reindex, then re-upload tenant PDFs after embedding changes. Preserve the private database, audit key and credentials between restarts. Stop Docker services with `docker compose down`. Do not delete the volumes unless you intend to erase case history.

## Engineering guide

- [Requirements](docs/PROJECT_REQUIREMENTS.md) and [implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [Architecture](docs/ARCHITECTURE.md), [database](docs/DATABASE_DESIGN.md) and [workflow](docs/AGENT_WORKFLOW.md)
- [Development and evaluation](docs/DEVELOPMENT.md), [threat model](docs/THREAT_MODEL.md) and [deployment topology](infrastructure/README.md)

# SentinelAI – Security & Compliance Intelligence Platform

SentinelAI helps analysts turn a scenario and supporting text into a reviewable assessment. Reviewers can inspect exact quotations, source snapshots, missing information, recommendations and the workflow history before recording a decision.

## Demo & Screenshots

| View | Preview |
| --- | --- |
| SentinelAI Overview | ![SentinelAI Overview](demo/sentinel%20ai%20overview.png) |
| Cyber Assessments | ![Cyber Assessments](demo/CyberAssesments.png) |
| Knowledge Base | ![Knowledge Base](demo/knowlwedgebase.png) |
| Audit Logs | ![Audit Logs](demo/Auditlogs.png) |

## Acme Financial Services

The active workflow assesses AI-001 through AI-008 on every case. See [Acme assessment rules](docs/ACME.md) for authority, risk thresholds, training examples, review and verification limits.

On this prepared Windows machine the database and offline index have already been seeded. Set MODEL_KEY in .env for your approved model endpoint and run the following command from PowerShell. Leave credentials blank to browse the register and policy library without model calls.

```powershell
.\backend\.venv\Scripts\python.exe scripts\windows_dev.py
