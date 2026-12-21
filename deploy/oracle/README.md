# LogIT public workspaces

The primary URL is https://logit.c17aebc4.nip.io/. INCIDENTIQ_DOMAIN is the previous hostname for redirects. Update ingestion clients to use the primary URL directly.

The Oracle VM serves the Next.js export over HTTPS through Caddy. Only Caddy publishes ports. Keep FastAPI private because it trusts the proxy for client addresses. PostgreSQL and Redis run on the private Compose network.

Each username has an independent manager workspace and a one-time recovery code. No public administrator signup or email delivery is configured. Copilot ranks workspace evidence on the server and supports optional on-device generation on compatible browsers. No paid model key is required. Keep personal credentials, monitoring feeds and development databases off the VM.

Run `.venv/bin/python scripts/build-public.py` from the repository root. Transfer only the checked public-site.tgz and cloud-update.tgz archives from .local using pinned SSH. Extract the frontend under ~/incidentiq/site and the server bundle under ~/incidentiq. Keep the server-only .env private with INCIDENTIQ_DOMAIN, POSTGRES_PASSWORD and MFA_KEY (Fernet). Preserve the MFA key securely for restores. Build the API, start PostgreSQL and Redis, then the API, worker and edge. Validate Caddy before reloading. Test two isolated accounts after changes.

The LaunchAgent pulls a daily cloud dump over SSH to ~/Library/Application Support/IncidentIQ/Backup/archives using a separate export-only key. It checks hourly at minute 17. The initial manual copy is in .local/oracle-backups. SSH requires the approved source address and a matching server key. The daily archive check uses pg_restore --list. It does not perform a full restore. Check the LaunchAgent error log ~/Library/Application Support/IncidentIQ/Backup/backup.err after network changes. Keep the Mac logged in and reachable. Protect the disk and review local archive retention regularly.

The nip.io hostname follows the VM address. Stop sharing it if Oracle releases the address. Use a unique password and synthetic data. Keep the subscription on Free Tier and monitor storage and usage.
