from .security import password_hash
from .detection import create_service, default_rules, ingest
from .models import LogInput

def seed_history(conn, org):
    if conn.execute("SELECT 1 FROM logs WHERE organization_id=%s AND trace_id='demo-history-01'",(org,)).fetchone():
        return
    services=conn.execute("SELECT id FROM services WHERE organization_id=%s ORDER BY id LIMIT 3",(org,)).fetchall()
    if not services:
        return
    for hour in range(1,13):
        count=[9,14,22,17,32,12,24,28,16,21,13,19][hour-1]
        for index in range(count):
            error=hour in (3,6,9) and index<2
            conn.execute("""INSERT INTO logs(organization_id,service_id,level,message,trace_id,response_time_ms,status_code,created_at)
                VALUES(%s,%s,%s,%s,%s,%s,%s,date_trunc('hour',now())-(%s * interval '1 hour')+(%s * interval '1 minute'))""",
                (org,services[index%len(services)]["id"],"ERROR" if error else "INFO",
                 "Historical sample: transient upstream error" if error else "Historical sample: request completed",
                 "demo-history-01",1300 if error else 70+index*8,502 if error else 200,hour,index))

def seed_demo(conn):
    existing=conn.execute("SELECT organization_id FROM users WHERE email='demo@incidentiq.test'").fetchone()
    if existing:
        seed_history(conn,existing["organization_id"])
        return
    org=conn.execute("INSERT INTO organizations(name) VALUES ('Northstar Labs') RETURNING id").fetchone()["id"]
    for name,email,role in [
        ("Alex Morgan","demo@incidentiq.test","admin"),("Maya Rivera","maya@incidentiq.test","manager"),
        ("Jordan Lee","jordan@incidentiq.test","engineer"),("Sam Patel","sam@incidentiq.test","viewer")
    ]:
        conn.execute("INSERT INTO users(organization_id,name,email,password_hash,role) VALUES (%s,%s,%s,%s,%s)",
                     (org,name,email,password_hash("IncidentDemo2026!"),role))
    services=[create_service(conn,org,name,description) for name,description in [
        ("payment-api","Checkout and payment processing"),("order-api","Order creation and fulfillment"),("auth-api","Identity and authentication")
    ]]
    default_rules(conn,org)
    for title,body in [
        ("Payment database connection runbook","For database connection timeout or pool exhaustion, inspect active connection count, pool saturation and connection latency. Correlate trace IDs with checkout failures. Do not restart before confirming capacity and active transactions."),
        ("Authentication error triage","For token validation errors, confirm issuer, key rotation and clock skew. Inspect the identity provider status and recent deployment history."),
        ("Incident response checklist","Acknowledge, assign an engineer, collect evidence, document mitigation and verify service recovery before resolving.")
    ]:
        conn.execute("INSERT INTO documents(organization_id,title,body) VALUES (%s,%s,%s)",(org,title,body))
    for service in services:
        for index in range(8):
            ingest(conn,service["id"],LogInput(level="INFO",message="Request completed",trace_id=f"seed-{service['id']}-{index}",status_code=200,response_time_ms=80+index*9))
    for index in range(5):
        ingest(conn,services[0]["id"],LogInput(level="ERROR",message="Database connection timeout while acquiring payment connection",trace_id=f"checkout-{index}",status_code=503,response_time_ms=1200))

    seed_history(conn,org)
