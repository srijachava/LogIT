# LogIT — AI-Powered Observability and Incident Response Platform

A full-stack incident management platform. Next.js and TypeScript provide the command center, FastAPI manages authenticated APIs, PostgreSQL stores durable incident state, pgvector supports semantic runbook retrieval, and Redis/Celery process investigations asynchronously. An OpenAI-compatible language model generates cited hypotheses and postmortem drafts.

## Local walkthrough

Open http://localhost:3001/ and sign in with your existing administrator email and password. Public signups submit an access request to the configured owner workspace. Select **Settings → Organization members → Approve access** to assign a viewer, engineer, or manager role. Only approved users can sign in. Sample workspace access is disabled by default.

1. Register a monitored service, then use **Simulate incident** to create a synthetic incident. Open the incident and select Investigate to enqueue a fresh AI report.
2. Assign an engineer, update to Investigating, record an investigation note, and simulate recovery from the header button.
3. Enter the confirmed investigation outcome and resolve. The background worker drafts a postmortem.
4. Review and approve the draft as an administrator or manager. The approved report becomes searchable in the knowledge base.
5. Inspect log explorer, service health, analytics, and Settings.

## Local development

For the already configured Mac, run `bash scripts/start-local.sh` to restart the local stack after shutdown.

Requirements: Node.js 20.9+, Python 3.14 (tested), PostgreSQL 17 with pgvector, Redis, and optionally an OpenAI-compatible model.

The local environment is already configured in the ignored `.env` file and uses project-owned PostgreSQL and Redis data under `.local/`. No credentials are tracked. The native database listens on port 55432, Redis on 56379, Ollama on 11435, FastAPI on 8000, and Next.js on 3001.

Install application dependencies:

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.lock
cd frontend
npm ci
npm run build
```

Start the API from the repository root:

```bash
cd backend
../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a separate terminal, start the worker from the repository root:

```bash
cd backend
../.venv/bin/python -m celery -A app.worker:celery worker --pool=solo --beat --schedule=../.local/celerybeat-schedule --loglevel=INFO
```

Start the web application in another terminal:

```bash
cd frontend
npm start -- --hostname 127.0.0.1 --port 3001
```

FastAPI serves interactive API docs at http://localhost:8000/docs.

### Owner provisioning

The existing local UF workspace is configured for user registration. For a fresh database, run the following from the backend directory in a trusted terminal. The command prompts for the owner's credentials and works once per database. Public registration can only create a pending user account.

```bash
../.venv/bin/python -m app.provision_owner
```

For a fresh Docker installation, run `docker compose exec api python -m app.provision_owner` after the database starts.

### Local AI

The configured Mac uses `AI_PROVIDER=navigator` with a private `NAVIGATOR_API_KEY`. The backend sends incident evidence and runbook excerpts to UF for investigations, document text and queries for embeddings, and incident details and timelines for postmortems. The key budget is enforced by UF. Use the three NAVIGATOR model settings in .env.example to select compatible chat and embedding models. Clear AI_PROVIDER and restart the API and worker to return to the original provider configuration.

The local configuration supports Ollama running the `qwen2.5:3b` language model and `nomic-embed-text` embeddings. Set `OPENAI_BASE_URL=http://127.0.0.1:11435/v1`, `AI_MODEL=qwen2.5:3b` and `EMBEDDING_MODEL=nomic-embed-text` in the ignored `.env`. For OpenAI or another compatible endpoint, provide the appropriate model, URL, and API key through that file. The AI worker validates the report's structure and log citation IDs before saving it. If a provider is unset, the evidence-only mode generates deterministic reports from logs and textual retrieval. The UI labels the mode.

### Ingest independent services

Register a service in the dashboard and copy its one-time ingestion key. In a terminal set `INCIDENTIQ_SERVICE_KEY` to that key, then run the provided simulated-service client:

```bash
.venv/bin/python scripts/simulate.py --service payment --scenario failure
```

Repeat with independent registered keys for `order` and `auth`. The dashboard also includes a built-in event simulator.

## Architecture and consistency

- Roles: admin, manager, engineer, viewer. Organization-scoped queries apply to every authenticated operation. Service-specific bearer keys authorize log ingestion.
- The detector serializes per-service arrivals and uses a unique active-incident index to suppress duplicates. The incident and pending job are committed in the same PostgreSQL transaction.
- PostgreSQL jobs retain attempts and leases. Celery periodically claims jobs with `FOR UPDATE SKIP LOCKED`. If a worker stops, expired jobs can be retried.
- Incident and postmortem mutations check revision numbers and use transactions to preserve audit events.
- WebSockets deliver organization-scoped invalidations by checking the durable changes table each second. Reloading the dashboard recovers current state.
- Retrieval combines PostgreSQL text search with pgvector cosine similarity when embeddings are configured. Model outputs are hypotheses, and the incident's confirmed outcome is supplied by an authorized engineer.
- Detection rules support repeated errors, high latency, and missing heartbeats. Simulation traffic is synthetic.

## Integration tests

Run `cd backend && ../.venv/bin/python -m pytest -q` with PostgreSQL available. The test creates a fresh temporary database, exercises 200 ingestion requests using 30 client workers, verifies deduplication, WebSocket notifications, organization isolation, role enforcement, assignment, stale writes, resolution, draft generation, and publication. The temporary database is removed afterward. The automated test uses evidence-only mode for deterministic results. Set `TEST_REAL_AI=1` to run the smaller 20-event workflow with the configured model. Both paths were verified locally. The 200-request TestClient run achieved 656.3 requests/s and 74.2 ms p95 request latency on this computer; it excludes model execution and public-network latency.

## Docker deployment

The provided Compose stack includes PostgreSQL/pgvector, Redis, API, worker, and web containers. Set a unique URL-safe `POSTGRES_PASSWORD` and AI connection settings in `.env`. With a cloud AI provider, set the provider URL and API key. A model running on another machine or container needs a reachable endpoint from the worker. For provider-free testing, leave the key empty and set the standard OpenAI endpoint. Run:

```bash
docker compose up --build
```

The Compose profile exposes the app and API on host loopback only. For a hosted deployment, use HTTPS and an authenticated reverse proxy, set `COOKIE_SECURE=true`, configure the exact frontend origin, and build the frontend with a reachable WebSocket endpoint. Use managed PostgreSQL/Redis or private-network data services. The Docker Compose files are prepared for a Linux deployment. No remote AWS resources have been provisioned.

## Local configuration

- Public paths: web `/`, API health `/api/health`, API docs `/docs`.
- Database schema: `backend/app/schema.sql`. Bootstrap is idempotent. The project uses parameterized SQL with Psycopg instead of an ORM.
- No actual customer infrastructure is accessed by the sample services.

## Security and response operations

Open http://localhost:3001 and use Account security to enroll an authenticator. Preserve MFA_KEY separately from database archives. Losing it prevents decryption of enrolled secrets. New users need both email verification and approval. Existing accounts are grandfathered. For development only, LOCAL_MAIL=true with an insecure localhost origin and no SMTP host writes verification and reset messages to .local/mail. Treat these as credentials. The first FRONTEND_ORIGINS entry determines the link destination.

In Settings, use Response operations to schedule shifts, set the resolution target and retention window, enter deployments, and choose one upstream dependency per service. Only services with public aliases appear at /status. Retention removes old logs without incident links. It does not prune incident history, audit records or archives. The worker escalates halfway through the resolution window to an active responder with manager/admin fallback. Configure SMTP_HOST, SMTP_PORT, MAIL_FROM and optional SMTP_USER and SMTP_PASSWORD for STARTTLS delivery. Set SLACK_WEBHOOK_URL for alerts. The webhook is deployment-wide, so use a dedicated deployment per audience.

Incident details include related releases and incidents, historical text similarity, investigation chat and Markdown export. Redaction uses patterns and can miss novel secrets. Filter sensitive data at ingestion too. Latency analysis requires 60 samples and checks the newest 20 each minute. Remediation currently rotates the service ingestion key after separate approval. Update the sending service immediately using the newly revealed key.

## Deployment and recovery

For HTTPS set INCIDENTIQ_DOMAIN to a DNS name pointing at the host, allow ports 80 and 443, configure SMTP, and set a persistent Fernet MFA_KEY. Run `docker compose -f compose.yaml -f compose.production.yaml up -d --build`. Keep the loopback application ports private and expose only Caddy.

On a native host with PostgreSQL client tools set PG_BIN to their directory and BACKUP_DIR to protected storage. With BACKUPS_ENABLED=true and Celery Beat running, the native worker backs up daily. For a manual check run `cd backend && ../.venv/bin/python -m app.backup`. This requires database creation privileges and verifies a restore in an isolated temporary database. The default archive directory is .local/backups. For Docker, schedule the command on a separate backup host with database access and matching PostgreSQL tools. The app image lacks those binaries. Encrypt and copy archives off-host and define a rotation policy before production.
