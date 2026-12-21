from .alerts import notify
import secrets
from .db import change, event
from .security import digest

def create_service(conn, org, name, description="", heartbeat_enabled=False):
    key = secrets.token_urlsafe(32)
    row = conn.execute("""INSERT INTO services(organization_id,name,description,api_key_hash,heartbeat_enabled,last_seen)
        VALUES (%s,%s,%s,%s,%s,now()) RETURNING id,name,description,heartbeat_enabled,last_seen""",
        (org,name,description,digest(key),heartbeat_enabled)).fetchone()
    return {**row,"api_key":key}

def default_rules(conn, org):
    for name,kind,threshold,window,severity in [
        ("Repeated application errors","errors",5,60,"high"),
        ("Slow response cluster","latency",3000,60,"medium"),
        ("Missing heartbeat","heartbeat",120,120,"critical")
    ]:
        conn.execute("INSERT INTO alert_rules(organization_id,name,kind,threshold,window_seconds,severity) VALUES (%s,%s,%s,%s,%s,%s)",
                     (org,name,kind,threshold,window,severity))

def enqueue(conn, incident, kind):
    return conn.execute("""INSERT INTO jobs(incident_id,kind) VALUES (%s,%s)
        ON CONFLICT (incident_id,kind) WHERE status IN ('queued','running') DO NOTHING RETURNING id""",
        (incident,kind)).fetchone()

def open_incident(conn, service, rule, related):
    org = service["organization_id"]
    first = related[-1] if related else None
    row=conn.execute("""SELECT id FROM incidents WHERE service_id=%s AND rule_id=%s
        AND status NOT IN ('resolved','closed') FOR UPDATE""",(service["id"],rule["id"])).fetchone()
    if row:
        incident=row["id"]
    else:
        row = conn.execute("""INSERT INTO incidents(organization_id,service_id,rule_id,title,severity,first_log_id,created_at,updated_at)
            VALUES (%s,%s,%s,%s,%s,%s,clock_timestamp(),clock_timestamp()) RETURNING id""",
            (org,service["id"],rule["id"],service["name"]+" · "+rule["name"],rule["severity"],first)).fetchone()
        incident=row["id"]
        conn.execute("UPDATE incidents SET deadline=incidents.created_at+make_interval(mins=>sla_minutes) FROM organizations WHERE incidents.id=%s AND organizations.id=%s",(incident,org))
        notify(conn,incident,"Detected")
        event(conn,incident,None,"detected",rule["name"]+" triggered")
        enqueue(conn,incident,"investigate")
        change(conn,org,"incident")
    if related:
        conn.execute("""INSERT INTO incident_logs(incident_id,log_id)
            SELECT %s,unnest(%s::bigint[]) ON CONFLICT DO NOTHING""",(incident,related))
    return incident

def ingest(conn, service_id, payload, *, allow_detection=True):
    # Serialize detection for a service so concurrent arrivals cannot open competing incidents.
    service = conn.execute("SELECT * FROM services WHERE id=%s FOR UPDATE", (service_id,)).fetchone()
    org = service["organization_id"]
    log = conn.execute("""INSERT INTO logs(organization_id,service_id,level,message,trace_id,response_time_ms,status_code,cpu_percent,memory_percent,probe_ok,created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,clock_timestamp()) RETURNING id,created_at""",
        (org,service_id,payload.level,payload.message,payload.trace_id,payload.response_time_ms,payload.status_code,payload.cpu_percent,payload.memory_percent,payload.probe_ok)).fetchone()
    conn.execute("UPDATE services SET last_seen=clock_timestamp() WHERE id=%s", (service_id,))
    # Existing active incidents receive related errors without opening duplicates.
    if payload.level == "ERROR" or (payload.response_time_ms or 0) >= 3000:
        conn.execute("""INSERT INTO incident_logs(incident_id,log_id)
            SELECT id,%s FROM incidents WHERE service_id=%s AND status NOT IN ('resolved','closed') ON CONFLICT DO NOTHING""",(log["id"],service_id))
    if allow_detection:
        rules = conn.execute("SELECT * FROM alert_rules WHERE organization_id=%s AND enabled AND (service_id IS NULL OR service_id=%s) AND kind<>'heartbeat'",(org,service_id)).fetchall()
        for rule in rules:
            if rule["kind"] == "errors" and payload.level != "ERROR":
                continue
            if rule["kind"] == "latency" and (payload.response_time_ms or 0) < rule["threshold"]:
                continue
            condition = "level='ERROR'" if rule["kind"] == "errors" else "response_time_ms >= %s"
            args = (service_id,rule["window_seconds"]) + (() if rule["kind"] == "errors" else (rule["threshold"],))
            matches = conn.execute("SELECT id FROM logs WHERE service_id=%s AND created_at>=clock_timestamp()-(%s * interval '1 second') AND " + condition + " ORDER BY created_at DESC,id DESC LIMIT 100",args).fetchall()
            minimum = rule["threshold"] if rule["kind"] == "errors" else 3
            if len(matches) >= minimum:
                open_incident(conn, service,rule,[row["id"] for row in matches])
    change(conn,org,"logs")
    return log

def scan_heartbeats(conn):
    services = conn.execute("SELECT * FROM services WHERE heartbeat_enabled FOR UPDATE SKIP LOCKED").fetchall()
    for service in services:
        rules=conn.execute("SELECT * FROM alert_rules WHERE organization_id=%s AND enabled AND kind='heartbeat' AND (service_id IS NULL OR service_id=%s)",
                           (service["organization_id"],service["id"])).fetchall()
        for rule in rules:
            late = conn.execute("SELECT %s::timestamptz < now()-(%s * interval '1 second') AS late",(service["last_seen"],rule["threshold"])).fetchone()["late"]
            if late:
                open_incident(conn,service,rule,[])
