# LogIT

### AI-Powered Observability and Incident Response Platform

[![Live application](https://img.shields.io/badge/Live%20application-LogIT-8257e6)](https://logit.c17aebc4.nip.io/)
[![Interactive demo](https://img.shields.io/badge/Interactive%20demo-Try%20it-8257e6)](https://logit.c17aebc4.nip.io/demo/)
![Next.js](https://img.shields.io/badge/Next.js-16-black?logo=nextdotjs)
![FastAPI](https://img.shields.io/badge/FastAPI-Python-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-Celery-DC382D?logo=redis&logoColor=white)

LogIT is a full-stack observability and incident response application that helps engineering teams detect software failures, investigate their potential causes, coordinate responders and document recovery. It brings service health, application logs, incident workflows, AI-assisted analysis and operational reporting into one responsive workspace.

The project demonstrates backend system design, concurrency-safe data processing, real-time communication, role-based authorization, machine learning and cloud deployment.

## Try LogIT

| Resource | Link |
| --- | --- |
| Live application | [Open LogIT](https://logit.c17aebc4.nip.io/) |
| Interactive incident drill | [Try the live demo](https://logit.c17aebc4.nip.io/demo/) |
| Service status | [View service status](https://logit.c17aebc4.nip.io/status/) |

**Suggested walkthrough**

1. Create an account with a username and password. Save the recovery code and sign in.
2. Open the automatically generated checkout API incident and inspect the supporting logs.
3. Ask AI Copilot, “Why is the checkout service failing?”
4. Explore service monitoring, the incident timeline, dependency mapping and analytics.
5. Simulate another failure, assign ownership, investigate, resolve and review the resulting postmortem.

Each public account starts in an independent workspace with synthetic sample data. The hosted demo uses evidence search and optional on-device language generation in supported browsers. A self-hosted installation can additionally integrate configured OpenAI-compatible model providers for generative investigations and postmortems.

## Features

| Area | Capabilities |
| --- | --- |
| **Observability** | Service registration, authenticated log ingestion, health checks, latency and error-rate monitoring, log filters, live metrics and public service status |
| **Incident detection** | Configurable error, latency and heartbeat rules, automatic incident creation, duplicate suppression, severity classification and incident simulation |
| **AI investigation** | Conversational Copilot, evidence citations, model selection, runbook retrieval, investigation hypotheses, postmortem drafts and evidence-only fallback |
| **Machine learning** | Isolation Forest latency anomaly detection, historical incident similarity and semantic retrieval through pgvector when embeddings are configured |
| **Incident response** | Ownership, assignment, severity and status updates, notes, event timelines, on-call schedules, SLA tracking, automatic escalation and breach alerts |
| **Service context** | Dependency mapping, shared-trace and cross-service incident correlation, deployment history and change correlation |
| **Remediation** | Human-approved ingestion key rotation, approval tracking and an auditable remediation history |
| **Reporting** | Incident history, resolution analytics, postmortem editing and approval, knowledge base and Markdown report exports |
| **Collaboration** | Organization-scoped WebSocket updates and separate administrator, manager, engineer and viewer dashboards |
| **Security** | Hashed passwords, secure session cookies, TOTP MFA, login rate limiting, access suspension, session revocation, key rotation, audit logs and log redaction |
| **Deployment** | Responsive animated interface, Docker Compose, HTTPS reverse proxy, configurable log retention, scheduled backups and restore verification tooling |

Email verification, email password recovery and SMTP/Slack notifications are available when configured in a self-hosted deployment. The public demo uses username-based registration and one-time recovery codes. Human-approved remediation currently supports service ingestion key rotation.

## Technology stack

| Layer | Technologies |
| --- | --- |
| Frontend | Next.js 16, React 19, TypeScript, CSS, Lucide icons |
| Backend | Python 3.14, FastAPI, Uvicorn, Pydantic, Psycopg |
| Database | PostgreSQL 17, pgvector |
| Background processing | Redis, Celery workers and Celery Beat |
| Machine learning | scikit-learn Isolation Forest, TF-IDF evidence ranking |
| AI integration | OpenAI-compatible APIs, optional NaviGator Toolkit or local Ollama, browser on-device language model where available |
| Real-time communication | WebSockets |
| Security | Scrypt password hashing, SHA-256 token hashes, Fernet encryption, TOTP, role-based authorization |
| Infrastructure | Docker, Docker Compose, Caddy, Ubuntu Linux, Oracle Cloud |
| Testing | pytest, FastAPI TestClient, automated API integration tests |

## System architecture

```mermaid
flowchart LR
    U["Users / responders"] -->|HTTPS| C["Caddy reverse proxy"]
    S["Monitored services"] -->|Authenticated JSON logs| C
    C --> W["Next.js / React interface"]
    C -->|REST and WebSocket| A["FastAPI"]
    W -->|REST and WebSocket via proxy| C
    A -->|SQL transactions| P[("PostgreSQL + pgvector")]
    P -->|Durable jobs| J["Celery worker"]
    B["Celery Beat"] --> R[("Redis broker")]
    R --> J
    J -->|Results and change events| P
    J --> M["Detection, anomaly analysis and retrieval"]
    J -.->|Optional redacted evidence| L["Configured LLM provider"]
    J -.-> N["Optional SMTP / Slack"]
    P -->|Durable change events| A
    A -->|Workspace updates| C
```

The API handles incoming telemetry and authenticated workspace operations. PostgreSQL is the source of truth for services, logs, incidents, audit events, and investigation jobs. Celery processes durable jobs asynchronously, with Redis acting as its message broker. The frontend receives organization-scoped WebSocket invalidations and reloads affected data.

### Incident lifecycle

```mermaid
flowchart LR
    A["Ingest log or heartbeat"] --> B["Evaluate detection rules"]
    B --> C["Create or update incident"]
    C --> D["Investigate and assign responder"]
    D --> E["Mitigate and resolve"]
    E --> F["Draft postmortem"]
    F --> G["Human review and approval"]
    G --> H["Searchable knowledge base"]
```

### Architectural decisions

- **Concurrency control** — Per-service serialization and a unique active-incident index suppress duplicate incidents when concurrent logs match the same rule.
- **Atomic writes** — Incident state, event history and queued investigation jobs commit within PostgreSQL transactions.
- **Optimistic locking** — Incident and postmortem revision numbers detect conflicting updates and protect against stale writes.
- **Recoverable background work** — PostgreSQL job leases and `FOR UPDATE SKIP LOCKED` coordinate workers. Failed work can be retried within bounded attempts.
- **Tenant isolation** — Authenticated queries scope workspace data by organization. Session checks and service-specific ingestion keys enforce authorization.
- **Real-time synchronization** — WebSocket updates are driven by durable change events, with the database remaining authoritative after reconnection.
- **Evidence-grounded AI** — Retrieved logs and runbook excerpts support hypotheses. The backend validates generated report structures and cited log IDs. Responders record the confirmed cause.

## Roles and permissions

| Role | Primary responsibilities |
| --- | --- |
| Administrator | Workspace configuration, members, roles, audit history, infrastructure monitoring and security |
| Manager | Prioritize incidents, register services, assign responders, manage schedules and approve postmortems |
| Engineer | Investigate assigned incidents, inspect evidence, update status and report findings |
| Viewer | View service status, incident history and analytics |

Public signups provision separate manager-owned workspaces. In the owner-managed installation, registration, email verification and administrator approval support controlled team membership.

## Getting started locally

### Requirements

- Docker Engine and Docker Compose for containerized development
- Node.js 20.9+ and Python 3.14 for native development
- PostgreSQL 17 with pgvector and Redis for native services
- Optional OpenAI-compatible model provider

### Run with Docker

Clone the repository, configure the example environment file, and start the development stack.

```bash
git clone https://github.com/srijachava/LogIT.git
cd LogIT
cp .env.example .env
```

Set a unique URL-safe `POSTGRES_PASSWORD` in `.env`. Generate a persistent Fernet key for `MFA_KEY` if enabling authenticator-based MFA. For provider-free testing, leave model credentials empty and use the default OpenAI-compatible base URL. Set `DEMO_MODE=true` if you want the local sample workspace.

```bash
docker compose up --build
```

For an owner-managed workspace, keep `DEMO_MODE=false` and provision an administrator through the trusted terminal prompt once the database starts.

```bash
docker compose exec api python -m app.provision_owner
```

Open [the local application](http://localhost:3001/) or [interactive FastAPI documentation](http://localhost:8000/docs).

### Native development

Configure `.env` with connection strings for your own PostgreSQL and Redis services. Then install dependencies.

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.lock
cd frontend
npm ci
npm run build
```

Start the API and Celery worker in separate terminals from the repository root.

```bash
cd backend
../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
cd backend
../.venv/bin/python -m celery -A app.worker:celery worker --pool=solo --beat --loglevel=INFO
```

Start the frontend from the repository root.

```bash
cd frontend
npm start -- --hostname 127.0.0.1 --port 3001
```

For a fresh native database, use the same owner provisioning module from the backend directory.

```bash
../.venv/bin/python -m app.provision_owner
```

### Connect a monitored service

Register a service in the dashboard and securely copy its one-time ingestion key. Supply that key to the sample ingestion client through its `INCIDENTIQ_SERVICE_KEY` environment variable.

```bash
.venv/bin/python scripts/simulate.py --service payment --scenario failure
```

Use a different registered key for each monitored service. You can also generate synthetic events directly with the dashboard's **Simulate incident** control.

### Configure AI providers

Use `.env.example` to configure the provider URL, model names, optional API key and usage limits. Options include an OpenAI-compatible endpoint, a properly authorized NaviGator Toolkit key, or local Ollama.

For local Ollama, the sample configuration uses the `qwen2.5:3b` chat model and `nomic-embed-text` embedding model. With external providers, keep credentials on the backend and use appropriate data handling and usage limits. The evidence-only fallback remains available when generation is disabled.

## API overview

| Method and route | Purpose |
| --- | --- |
| `POST /api/auth/register` | Register an account |
| `POST /api/auth/login` | Authenticate and establish a session |
| `POST /api/services` | Register a monitored service |
| `POST /api/ingest` | Ingest authenticated service telemetry |
| `GET /api/incidents` | Retrieve workspace incidents |
| `PATCH /api/incidents/{id}` | Update incident status and ownership |
| `POST /api/incidents/{id}/investigate` | Queue an investigation |
| `POST /api/incidents/{id}/ask` | Ask Copilot a question |
| `GET /api/incidents/{id}/export` | Export an incident report |
| `GET /api/analytics` | Retrieve workspace analytics |
| `GET /api/status` | Retrieve published service status |
| `WS /ws` | Receive real-time workspace updates |

## Testing and reliability

The integration suite covers tenant isolation, role enforcement, credential changes, recovery, ingestion, deduplication, concurrent client requests, WebSocket updates, optimistic locking, incident resolution and postmortem publication.

The concurrent-ingestion scenario sends 200 requests using 30 client workers against a temporary PostgreSQL database. Tests exercise the evidence-only mode for repeatable results and include an optional configured-model test with `TEST_REAL_AI=1`.

Run against a configured development PostgreSQL instance with permission to create temporary test databases.

```bash
cd backend
../.venv/bin/python -m pytest -q
```

The public frontend build is validated with TypeScript and Next.js production compilation. Responsive layouts have been checked in Chrome across mobile and desktop widths.

## Deployment and security

LogIT is hosted on Oracle Cloud with Caddy-managed HTTPS. The public deployment uses a static Next.js export, a private FastAPI service, PostgreSQL, Redis and a Celery worker. The repository includes Docker Compose configurations and documented packaging scripts.

- Authentication uses hashed passwords and session tokens, secure HTTP-only cookies, rate limiting and optional authenticator MFA.
- Administrator provisioning is restricted to a trusted server terminal. Public registration creates isolated workspaces.
- Service keys are hashed, individually scoped and rotatable.
- Logs and model evidence undergo pattern-based sensitive data redaction. Apply additional redaction at the source for real workloads.
- An organization-level retention setting removes expired logs that are not linked to incidents.
- Backup tooling supports PostgreSQL archives and isolated restore checks. Protect and retain the MFA encryption key separately.
- Keep API keys, passwords, SSH keys, environment files, database dumps and backups outside version control.

The local project folder is named `LogIT`. Existing installations retain their original Compose project and database identifiers for data compatibility.

See [Oracle deployment notes](deploy/oracle/README.md) for the public hosting configuration and [environment settings](.env.example) for available configuration options.

## Repository structure

```text
LogIT/
├── frontend/          # Next.js UI, dashboards, Copilot and demo
├── backend/
│   ├── app/           # FastAPI, auth, detection, AI, workers and database
│   └── tests/         # Integration and regression tests
├── deploy/oracle/     # Public deployment configuration
├── scripts/           # Setup, simulation, packaging, monitoring and backup
├── compose.yaml      # Local containerized development
├── compose.production.yaml
├── .env.example       # Configuration template
└── README.md
```

**Live application** — [logit.c17aebc4.nip.io](https://logit.c17aebc4.nip.io/)
