CREATE TABLE IF NOT EXISTS organizations (
 id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS users (
 id BIGSERIAL PRIMARY KEY, organization_id BIGINT NOT NULL REFERENCES organizations(id),
 name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
 role TEXT NOT NULL CHECK (role IN ('admin','manager','engineer','viewer'))
);
ALTER TABLE users ADD COLUMN IF NOT EXISTS approved BOOLEAN NOT NULL DEFAULT TRUE;
CREATE TABLE IF NOT EXISTS portal_settings (
 singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
 organization_id BIGINT NOT NULL REFERENCES organizations(id)
);
CREATE TABLE IF NOT EXISTS sessions (
 token_hash TEXT PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 expires_at TIMESTAMPTZ NOT NULL DEFAULT now() + interval '7 days'
);
CREATE TABLE IF NOT EXISTS services (
 id BIGSERIAL PRIMARY KEY, organization_id BIGINT NOT NULL REFERENCES organizations(id),
 name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', api_key_hash TEXT NOT NULL UNIQUE,
 heartbeat_enabled BOOLEAN NOT NULL DEFAULT false, last_seen TIMESTAMPTZ, heartbeat_seconds INTEGER NOT NULL DEFAULT 120,
 UNIQUE (organization_id,name)
);
CREATE TABLE IF NOT EXISTS alert_rules (
 id BIGSERIAL PRIMARY KEY, organization_id BIGINT NOT NULL REFERENCES organizations(id),
 service_id BIGINT REFERENCES services(id), name TEXT NOT NULL,
 kind TEXT NOT NULL CHECK (kind IN ('errors','latency','heartbeat')),
 threshold INTEGER NOT NULL CHECK (threshold > 0), window_seconds INTEGER NOT NULL CHECK(window_seconds > 0),
 severity TEXT NOT NULL CHECK(severity IN ('critical','high','medium','low')), enabled BOOLEAN NOT NULL DEFAULT true
);
CREATE TABLE IF NOT EXISTS logs (
 id BIGSERIAL PRIMARY KEY, organization_id BIGINT NOT NULL REFERENCES organizations(id),
 service_id BIGINT NOT NULL REFERENCES services(id), level TEXT NOT NULL CHECK(level IN ('INFO','WARN','ERROR')),
 message TEXT NOT NULL, trace_id TEXT, response_time_ms INTEGER, status_code INTEGER,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS logs_org_time ON logs(organization_id, created_at DESC);
CREATE INDEX IF NOT EXISTS logs_service_time ON logs(service_id, created_at DESC);
CREATE INDEX IF NOT EXISTS logs_trace ON logs(organization_id, trace_id);
CREATE TABLE IF NOT EXISTS incidents (
 id BIGSERIAL PRIMARY KEY, organization_id BIGINT NOT NULL REFERENCES organizations(id),
 service_id BIGINT NOT NULL REFERENCES services(id), rule_id BIGINT REFERENCES alert_rules(id),
 title TEXT NOT NULL, severity TEXT NOT NULL CHECK(severity IN ('critical','high','medium','low')),
 status TEXT NOT NULL DEFAULT 'detected' CHECK(status IN ('detected','assigned','investigating','mitigated','resolved','closed')),
 assignee_id BIGINT REFERENCES users(id), revision INTEGER NOT NULL DEFAULT 1,
 first_log_id BIGINT REFERENCES logs(id), cause TEXT NOT NULL DEFAULT '',
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(), acknowledged_at TIMESTAMPTZ, resolved_at TIMESTAMPTZ,
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS incident_open_rule ON incidents(service_id,rule_id) WHERE status NOT IN ('resolved','closed');
CREATE INDEX IF NOT EXISTS incident_org_time ON incidents(organization_id,created_at DESC);
CREATE TABLE IF NOT EXISTS incident_logs (
 incident_id BIGINT NOT NULL REFERENCES incidents(id), log_id BIGINT NOT NULL REFERENCES logs(id),
 PRIMARY KEY(incident_id,log_id)
);
CREATE TABLE IF NOT EXISTS incident_events (
 id BIGSERIAL PRIMARY KEY, incident_id BIGINT NOT NULL REFERENCES incidents(id),
 actor_id BIGINT REFERENCES users(id), kind TEXT NOT NULL, detail TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS documents (
 id BIGSERIAL PRIMARY KEY, organization_id BIGINT NOT NULL REFERENCES organizations(id), title TEXT NOT NULL,
 body TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS docs_fts ON documents USING GIN(to_tsvector('english', title || ' ' || body));
CREATE TABLE IF NOT EXISTS investigations (
 id BIGSERIAL PRIMARY KEY, incident_id BIGINT NOT NULL REFERENCES incidents(id),
 mode TEXT NOT NULL, report JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS postmortems (
 incident_id BIGINT PRIMARY KEY REFERENCES incidents(id), mode TEXT NOT NULL,
 body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','approved')),
 revision INTEGER NOT NULL DEFAULT 1, approved_by BIGINT REFERENCES users(id), approved_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS jobs (
 id BIGSERIAL PRIMARY KEY, incident_id BIGINT NOT NULL REFERENCES incidents(id),
 kind TEXT NOT NULL CHECK(kind IN ('investigate','postmortem')),
 status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','running','done','failed')),
 attempts INTEGER NOT NULL DEFAULT 0, error TEXT, lease_until TIMESTAMPTZ, result_id BIGINT,
 created_at TIMESTAMPTZ DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_job ON jobs(incident_id,kind) WHERE status IN ('queued','running');
CREATE TABLE IF NOT EXISTS changes (
 id BIGSERIAL PRIMARY KEY, organization_id BIGINT NOT NULL REFERENCES organizations(id),
 kind TEXT NOT NULL, created_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS change_org_id ON changes(organization_id,id);

ALTER TABLE users ADD COLUMN IF NOT EXISTS suspended boolean NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified boolean NOT NULL DEFAULT true;
ALTER TABLE users ADD COLUMN IF NOT EXISTS mfa_secret text;
ALTER TABLE users ADD COLUMN IF NOT EXISTS mfa_step bigint;
ALTER TABLE services ADD COLUMN IF NOT EXISTS public_label text;
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS retention_days int;
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS sla_minutes int NOT NULL DEFAULT 60;
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS deadline timestamptz;
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS escalated_at timestamptz;
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS breached_at timestamptz;
UPDATE incidents i SET deadline=i.created_at+make_interval(mins=>o.sla_minutes)
    FROM organizations o WHERE i.organization_id=o.id AND deadline IS NULL AND i.status NOT IN ('resolved','closed');
CREATE TABLE IF NOT EXISTS auth_limits (
 bucket text PRIMARY KEY, starts timestamptz DEFAULT now(), attempts int NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_links (
 token_hash text PRIMARY KEY, user_id bigint REFERENCES users(id) ON DELETE CASCADE,
 purpose text NOT NULL, expires timestamptz NOT NULL, UNIQUE(user_id,purpose)
);
CREATE TABLE IF NOT EXISTS audit_log (
 id bigserial PRIMARY KEY, organization_id bigint REFERENCES organizations(id),
 actor bigint REFERENCES users(id), action text NOT NULL, target text, created_at timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS audit_org ON audit_log(organization_id,id DESC);
CREATE TABLE IF NOT EXISTS shifts (
 id bigserial PRIMARY KEY, organization_id bigint REFERENCES organizations(id),
 user_id bigint REFERENCES users(id), starts timestamptz NOT NULL, ends timestamptz NOT NULL,
 CHECK (starts < ends)
);
CREATE TABLE IF NOT EXISTS dependencies (
 service_id bigint REFERENCES services(id), upstream bigint REFERENCES services(id),
 PRIMARY KEY(service_id,upstream), CHECK(service_id<>upstream)
);
CREATE TABLE IF NOT EXISTS deployments (
 id bigserial PRIMARY KEY, service_id bigint REFERENCES services(id),
 revision text NOT NULL, created_at timestamptz DEFAULT now(), delivery text UNIQUE
);
CREATE TABLE IF NOT EXISTS alerts (
 id bigserial PRIMARY KEY, incident_id bigint REFERENCES incidents(id), kind text NOT NULL,
 channel text NOT NULL, attempts int DEFAULT 0, sent_at timestamptz, next_try timestamptz DEFAULT now(),
 UNIQUE(incident_id,kind,channel)
);
CREATE TABLE IF NOT EXISTS remedies (
 id bigserial PRIMARY KEY, incident_id bigint REFERENCES incidents(id),
 requester bigint REFERENCES users(id), approver bigint REFERENCES users(id),
 status text DEFAULT 'pending', created_at timestamptz DEFAULT now(), reason text NOT NULL,
 CHECK (requester<>approver)
);
CREATE TABLE IF NOT EXISTS anomalies (
 log_id bigint PRIMARY KEY REFERENCES logs(id) ON DELETE CASCADE,
 score double precision NOT NULL, created_at timestamptz DEFAULT now()
);
ALTER TABLE logs ADD COLUMN IF NOT EXISTS cpu_percent real;
ALTER TABLE logs ADD COLUMN IF NOT EXISTS memory_percent real;
ALTER TABLE logs ADD COLUMN IF NOT EXISTS probe_ok boolean;

CREATE TABLE IF NOT EXISTS provider_usage (
 usage_day date PRIMARY KEY, calls integer NOT NULL CHECK(calls>0)
);

ALTER TABLE users ADD COLUMN IF NOT EXISTS handle text;
ALTER TABLE users ADD COLUMN IF NOT EXISTS recovery_hash text;
CREATE UNIQUE INDEX IF NOT EXISTS unique_handles ON users(handle) WHERE handle IS NOT NULL;
CREATE TABLE IF NOT EXISTS workspace_questions (
 user_id bigint REFERENCES users(id) ON DELETE CASCADE, day date, used integer NOT NULL,
 PRIMARY KEY(user_id,day)
);
