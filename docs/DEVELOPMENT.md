# Development and evaluation

## This Windows workspace

The current machine has project-local Node 22, Python 3.12, PostgreSQL with pgvector, Redis, uv, a built Next app and the pinned cross-encoder. These development tools are ignored by version control. Use synthetic cases only. Open PowerShell in the repository root and run the following command.

```powershell
.\backend\.venv\Scripts\python.exe scripts\windows_dev.py
```

Open http://127.0.0.1:3000 and use the appropriate token from .local/tokens.json. Press Ctrl+C in the launching terminal to stop. The local launcher stores its PostgreSQL cluster and application logs in .local/development. It uses a Windows solo worker for local development. Keep all of .local private. Use the --check option for a temporary readiness, sign-in and list check without starting the worker or dispatcher.

To enable real assessments, stop the app, configure MODEL_KEY in .env, approve the knowledge base and run the following command. Indexing replaces the shared corpus. Local MiniLM is the default. External embedding providers incur usage.

```powershell
.\backend\.venv\Scripts\python.exe scripts\windows_dev.py --index
```

Use --index only for initial ingestion or changes to source content or embedding configuration. The Windows launcher depends on the prepared .tools directory. Use Compose on a fresh checkout.

## Docker Compose

Install Docker with Linux containers and Compose, plus Python for the local bootstrap script. The root README contains startup commands. The first image build fetches the locked libraries and the pinned ONNX model. The worker needs outbound HTTPS for provider calls. The API and Redis are private to the Compose network. Use `docker compose ps` and `docker compose logs api worker dispatcher` to diagnose startup and queue issues. Stop with `docker compose down` to preserve data volumes. Never regenerate database credentials without coordinating the database role change.

The bootstrap script refuses to overwrite existing local credentials. Keep .env and .local/tokens.json out of Git. For manual setup use .env.example, high-entropy random secrets and a JSON object keyed by the SHA-256 hex digest of each bearer. Each value must contain org, actor and role. Use distinct identities.

## AI configuration

| Setting | Purpose |
| --- | --- |
| MODEL_PROVIDER, EMBED_PROVIDER | Choose openai or azure for chat. For embeddings choose local, openai or azure |
| MODEL_KEY, EMBED_KEY | Supply MODEL_KEY and, for remote embeddings, EMBED_KEY |
| MODEL_NAME | A deployment supporting [structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs) |
| EMBED_NAME | A deployment accepting dimensions=1536 |
| AZURE_BASE_URL | HTTPS resource URL ending /openai/v1/ for the [Azure v1 integration](https://docs.langchain.com/oss/python/integrations/chat/azure_chat_openai). Use deployment names in the model settings |
| LANGSMITH_KEY | Optional duration tracing. Leave blank by default |
| OTEL_ENDPOINT | Optional OTLP HTTP traces endpoint including /v1/traces |
| WEB_PORT | Local browser port, default 3000 |

A configured status indicates a model secret, configured embedding backend and an indexed Acme control for the selected embedding configuration. It does not validate provider access, model availability or worker capacity. The system never substitutes generated sample findings for an unavailable model.

## HTTP contracts

The PDF extraction and reviewer knowledge upload endpoints accept up to 4,100,000 bytes of JSON. See ACME.md for the current API extensions.

Health probes are public. Under /api send an Authorization bearer header. POST requests require JSON and Content-Length up to 100,000 bytes. The frontend accepts PDF via /api/extract or reads one UTF-8 .txt or .md file, checks the size and sends its text and filename. The backend accepts up to 16,000 evidence characters and 6,000 scenario characters. The evidence hash covers the normalized text after whitespace trimming.

| Route | Behavior |
| --- | --- |
| GET /health/live | Process liveness |
| GET /health/ready | Verify access to all three tables and Redis within three seconds |
| GET /api/me | Organization, actor, role and configuration state |
| POST /api/assessments | Analysts send title, scenario and optionally evidence_name and evidence. Returns 202 plus case ID |
| GET /api/assessments | Most recent 100 cases in the caller's organization |
| GET /api/assessments/{id} | Submitted text, draft, references, audit history and review |
| GET /api/assessments/{id}/events?after=0 | SSE replay after a case sequence number. Reconnect with the last sequence. Poll the detail endpoint for subsequent review decisions |
| POST /api/assessments/{id}/review | Independent reviewer sends decision approved or rejected and a reason of 10–1,000 characters |

## Tests and checks

For a fresh development machine with uv and Node on PATH, run these commands from the root. The project-local Windows executables live in .tools and .tools/node.

```sh
cd backend
uv sync --locked
uv run ruff check app migrations ../tests ../scripts ../evaluation
uv run ruff format --check app migrations ../tests ../scripts ../evaluation
uv run pytest ../tests -q
cd ../frontend
npm ci
npm test
npm run typecheck
npm run build
```

The default test run skips external-service checks. For a disposable database, Redis, migrations and ONNX inference on this prepared machine run the following.

```powershell
$env:PG_BIN="$PWD/.tools/pg/pgserver/pginstall/bin"
$env:REDIS_BIN="$PWD/.tools/Redis-7.4.11-Windows-x64-msys2/redis-server.exe"
$env:ENCODER_DIR="$PWD/.tools/models"
.\backend\.venv\Scripts\python.exe scripts\verify_local.py
```

In CI, infrastructure/ci.yaml exposes loopback ports for the test runner. Never set INTEGRATION=1 against a shared or production database. The tests create and remove test records. The worker delivery test uses a private queue and disables provider access.

## Live evaluation and acceptance

After indexing an approved corpus, run `docker compose run --rm worker python -m evaluation.acme_eval`. This sends three synthetic scenarios to real providers and evaluates faithfulness of justifications against retrieved sources. Failures exit nonzero. It is a regression check, and a reviewer still needs to judge severity calibration, support for claims and remediation usefulness. Update expectations when replacing the supplied corpus.

For manual acceptance submit an authorized synthetic case with a text attachment. Follow events to a draft, inspect every quote against its snapshot, sign out, then sign in as an independent reviewer and record a reason. Verify that a second decision is rejected, a different organization sees no case and the audit history preserves the original inputs and decision. Record model versions and outcomes before promoting any change.
