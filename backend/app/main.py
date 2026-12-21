import asyncio
import secrets
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from psycopg.errors import UniqueViolation
from . import config
from .db import database, initialize, pool, change, event
from .security import current_user, digest, password_hash, check_password, require, lookup_session
from .models import Credentials, Register, Invite, MemberRole, ServiceInput, LogInput, RuleInput, IncidentUpdate, Note, Document, PostmortemUpdate
from .detection import create_service, default_rules, enqueue, ingest
from .demo import seed_demo
from .ai import provider_enabled
from . import access, operations, telemetry, public_accounts

@asynccontextmanager
async def lifespan(app):
    initialize()
    if config.DEMO_MODE:
        with database() as conn:
            seed_demo(conn)
    yield
    pool.close()

app=FastAPI(title="LogIT API",version="1.0",lifespan=lifespan)
app.include_router(access.router)
app.include_router(operations.router)
app.add_middleware(CORSMiddleware,allow_origins=config.FRONTEND_ORIGINS,allow_credentials=True,allow_methods=["GET","POST","PATCH"],allow_headers=["Content-Type","Authorization"])

@app.middleware("http")
async def guard(request: Request, call_next):
    origin=request.headers.get("origin")
    if config.PUBLIC_WORKSPACES:
        if request.method not in ("GET","HEAD") and request.url.path!="/api/ingest" and origin not in config.FRONTEND_ORIGINS:
            return Response(status_code=403)
        if request.url.path.startswith(("/api/auth/request/","/api/auth/redeem/","/api/auth/demo")):
            return Response(status_code=404)
        if request.url.path.rstrip("/") in ("/api/runtime","/api/audit"):
            actor = await asyncio.to_thread(lookup_session,request.cookies.get(config.SESSION_COOKIE))
            if not actor or actor["role"] != "admin":
                return Response(status_code=404)
    if request.method in ("POST","PATCH","DELETE","PUT") and origin and origin not in config.FRONTEND_ORIGINS:
        return Response(status_code=403)
    response=await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"]="no-store"
    return response

app.middleware("http")(telemetry.measure)

if config.PUBLIC_WORKSPACES:
    from fastapi.exceptions import RequestValidationError
    from fastapi.responses import JSONResponse
    from redis.asyncio import Redis
    limiter=Redis.from_url(config.REDIS_URL,socket_timeout=2)
    @app.exception_handler(RequestValidationError)
    async def invalid_form(request,exc):
        return JSONResponse({"detail":"Check the form fields and try again."},422)

    @app.middleware("http")
    async def throttle(request,call_next):
        # Only Caddy can reach this listener. Never use caller-supplied forwarding headers.
        source=digest(request.client.host)
        write=request.method not in ("GET","HEAD")
        bucket="auth" if request.url.path.startswith("/api/auth/") and write else "write" if write else "read"
        key="rate:"+bucket+":"+source
        count=await limiter.eval("local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return n",1,key)
        if count>{"auth":15,"write":90,"read":600}[bucket]:
            return JSONResponse({"detail":"Rate limit reached. Retry in a minute."},429)
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        return response


@app.get("/api/runtime")
def runtime_metrics(user=Depends(current_user)):
    require(user,"admin")
    with database() as conn:
        if not conn.execute("SELECT 1 FROM portal_settings WHERE organization_id=%s",
                            (user["organization_id"],)).fetchone():
            raise HTTPException(403,"Portal administrator required.")
        return telemetry.snapshot(conn)


def fail(status,message):
    raise HTTPException(status,message)

def email(value):
    value=value.strip().lower()
    if not "@" in value or value.count("@")!=1 or "." not in value.split("@")[1] or any(c.isspace() for c in value):
        fail(422,"Enter a valid email address.")
    return value

def session(conn,response,user_id):
    token=secrets.token_urlsafe(32)
    conn.execute("INSERT INTO sessions(token_hash,user_id) VALUES (%s,%s)",(digest(token),user_id))
    response.set_cookie(config.SESSION_COOKIE,token,httponly=True,samesite="lax",secure=config.COOKIE_SECURE,max_age=604800)
    return conn.execute("SELECT u.id,u.name,u.email,u.role,u.organization_id,o.name AS organization FROM users u JOIN organizations o ON o.id=u.organization_id WHERE u.id=%s",(user_id,)).fetchone()

@app.get("/api/health")
def health():
    with database() as conn:
        vector=conn.execute("SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname='vector') AS enabled").fetchone()["enabled"]
    return {"public_workspaces":config.PUBLIC_WORKSPACES,"status":"ok","database":"postgresql","vector":vector,"ai_configured":provider_enabled(),"demo_mode":config.DEMO_MODE}

@app.post("/api/auth/register",status_code=201)
def register(data:Register,response:Response,request:Request):
    if config.PUBLIC_WORKSPACES:
        return public_accounts.signup(data,request.client.host)
    access.limit("register"+email(data.email),3)
    try:
        with database() as conn:
            portal=conn.execute("SELECT organization_id FROM portal_settings WHERE singleton").fetchone()
            if not portal:
                fail(503,"Registration is not available until the workspace administrator completes setup.")
            org=portal["organization_id"]
            conn.execute("INSERT INTO users(organization_id,name,email,password_hash,role,approved,email_verified) VALUES (%s,%s,%s,%s,'viewer',FALSE,FALSE)",
                         (org,data.name.strip(),email(data.email),password_hash(data.password)))
            account=conn.execute("SELECT id,email,organization_id FROM users WHERE email=%s",(email(data.email),)).fetchone()
            access.issue_link(conn,account,"verify")
            access.audit(conn,account,"Registration requested")
            change(conn,org,"team")
            return {"status":"pending","message":"Verify your email and wait for administrator approval."}
    except UniqueViolation:
        fail(409,"An account already exists for this email.")

@app.post("/api/auth/recover")
def recover(data:public_accounts.Reset,request:Request):
    return public_accounts.reset(data,request.client.host)


@app.post("/api/auth/login")
def login(data:Credentials,response:Response,request:Request):
    identifier=public_accounts.handle(data.email) if config.PUBLIC_WORKSPACES else email(data.email)
    access.limit("login"+identifier,8)
    access.limit("source"+request.client.host,80)
    with database() as conn:
        user=conn.execute("SELECT * FROM users WHERE handle=%s AND (role='manager' OR (role='admin' AND EXISTS(SELECT 1 FROM portal_settings p WHERE p.organization_id=users.organization_id))) FOR UPDATE" if config.PUBLIC_WORKSPACES else "SELECT * FROM users WHERE email=%s AND handle IS NULL FOR UPDATE",(identifier,)).fetchone()
        if not user or not check_password(data.password,user["password_hash"]):
            fail(401,"Account or password is incorrect.")
        if not config.DEMO_MODE and conn.execute("SELECT 1 FROM users WHERE organization_id=%s AND email='demo@incidentiq.test'",(user["organization_id"],)).fetchone():
            fail(401,"Account or password is incorrect.")
        if user["suspended"]:
            fail(403,"Account suspended. Contact your administrator.")
        if not user["email_verified"] and not config.PUBLIC_WORKSPACES:
            fail(403,"Verify your email before signing in.")
        if not user["approved"]:
            fail(403,"Your account is awaiting administrator approval.")
        access.check_factor(conn,user,data.code)
        conn.execute("DELETE FROM auth_limits WHERE bucket=%s",(digest("login"+user["email"]),))
        access.audit(conn,user,"Signed in")
        return session(conn,response,user["id"])

@app.post("/api/auth/demo")
def demo(response:Response):
    if not config.DEMO_MODE:
        fail(404,"Demo is disabled.")
    with database() as conn:
        user=conn.execute("SELECT id FROM users WHERE email='demo@incidentiq.test'").fetchone()
        return session(conn,response,user["id"])

@app.get("/api/auth/me")
def me(user=Depends(current_user)):
    return user

@app.post("/api/auth/logout")
def logout(request:Request,response:Response):
    token=request.cookies.get(config.SESSION_COOKIE)
    if token:
        with database() as conn:
            actor=conn.execute("SELECT u.id,u.organization_id FROM users u JOIN sessions s ON u.id=s.user_id WHERE token_hash=%s",(digest(token),)).fetchone()
            if actor:
                access.audit(conn,actor,"Signed out")
            conn.execute("DELETE FROM sessions WHERE token_hash=%s",(digest(token),))
    response.delete_cookie(config.SESSION_COOKIE,secure=config.COOKIE_SECURE,httponly=True,samesite="lax")
    return {"ok":True}

@app.get("/api/team")
def team(user=Depends(current_user)):
    with database() as conn:
        return conn.execute("SELECT id,name,email,role,approved,suspended,email_verified FROM users WHERE organization_id=%s AND ((approved AND NOT suspended AND (email_verified OR handle IS NOT NULL)) OR %s) ORDER BY approved,name",(user["organization_id"],user["role"]=="admin")).fetchall()

@app.post("/api/team",status_code=201)
def add_member(data:Invite,user=Depends(current_user)):
    require(user,"admin")
    try:
        with database() as conn:
            row=conn.execute("INSERT INTO users(organization_id,name,email,password_hash,role,email_verified) VALUES (%s,%s,%s,%s,%s,false) RETURNING id,name,email,role,approved,organization_id,email_verified",
                (user["organization_id"],data.name.strip(),email(data.email),password_hash(data.password),data.role)).fetchone()
            access.issue_link(conn,row,"verify")
            access.audit(conn,user,"Member created as "+data.role,row["id"])
            change(conn,user["organization_id"],"team")
            return row
    except UniqueViolation:
        fail(409,"This email is already registered.")

@app.patch("/api/team/{member_id}")
def update_member_role(member_id:int,data:MemberRole,user=Depends(current_user)):
    require(user,"admin")
    with database() as conn:
        conn.execute("SELECT id FROM organizations WHERE id=%s FOR UPDATE",(user["organization_id"],))
        actor=conn.execute("SELECT role FROM users WHERE id=%s",(user["id"],)).fetchone()
        require(actor,"admin")
        if member_id==user["id"]:
            fail(409,"You cannot change your own administrator role.")
        member=conn.execute("UPDATE users SET role=%s,approved=TRUE WHERE id=%s AND organization_id=%s AND role<>'admin' RETURNING id,name,email,role,approved",
                            (data.role,member_id,user["organization_id"])).fetchone()
        if not member:
            fail(404,"Member not found.")
        change(conn,user["organization_id"],"team")
        access.audit(conn,user,"Access granted as "+data.role,member_id)
        return member

@app.get("/api/services")
def services(user=Depends(current_user)):
    with database() as conn:
        return conn.execute("""SELECT s.id,s.name,s.description,s.last_seen,s.heartbeat_enabled,
            CASE WHEN EXISTS(SELECT 1 FROM incidents i WHERE i.service_id=s.id AND i.status NOT IN ('resolved','closed')) THEN 'degraded'
            WHEN s.heartbeat_enabled AND (s.last_seen IS NULL OR s.last_seen<now()-interval '120 seconds') THEN 'offline'
            WHEN s.last_seen IS NOT NULL THEN 'operational' ELSE 'unknown' END AS health,
            (SELECT count(*) FROM logs l WHERE l.service_id=s.id AND l.created_at>now()-interval '24 hours') AS logs,
            (SELECT count(*) FROM incidents i WHERE i.service_id=s.id AND i.status NOT IN ('resolved','closed')) AS open_incidents
            FROM services s WHERE organization_id=%s ORDER BY s.id""",(user["organization_id"],)).fetchall()

@app.post("/api/services",status_code=201)
def add_service(data:ServiceInput,user=Depends(current_user)):
    require(user,"admin","manager")
    try:
        with database() as conn:
            row=create_service(conn,user["organization_id"],data.name.strip(),data.description,data.heartbeat_enabled)
            access.audit(conn,user,"Registered service",row["id"])
            change(conn,user["organization_id"],"service")
            return row
    except UniqueViolation:
        fail(409,"A service with that name already exists.")

@app.post("/api/ingest",status_code=201)
def ingest_log(data:LogInput,request:Request):
    key=request.headers.get("authorization","")
    if not key.startswith("Bearer "):
        fail(401,"Provide the service ingestion key.")
    with database() as conn:
        service=conn.execute("SELECT id FROM services WHERE api_key_hash=%s FOR UPDATE",(digest(key[7:]),)).fetchone()
        if not service:
            fail(401,"Invalid service ingestion key.")
        return ingest(conn,service["id"],data)

def generate_samples(conn,service_id,scenario,service_name):
    trace=secrets.token_hex(5)
    for index in range(6 if scenario=="failure" else 4):
        if scenario=="failure":
            message="Database connection timeout" if "payment" in service_name.lower() else "Upstream dependency unavailable"
            log=LogInput(level="ERROR",message=message,status_code=503,response_time_ms=1100,trace_id=f"{trace}-{index}")
        elif scenario=="latency":
            log=LogInput(level="WARN",message="Request exceeded latency budget",status_code=200,response_time_ms=4400,trace_id=f"{trace}-{index}")
        else:
            log=LogInput(level="INFO",message="Health check passed after simulated recovery",status_code=200,response_time_ms=90,trace_id=f"{trace}-{index}")
        ingest(conn,service_id,log)


@app.post("/api/practice")
def practice(scenario:str="failure",user=Depends(current_user)):
    require(user,"admin","manager","engineer")
    if scenario not in ("failure","latency","recovery"):
        fail(422,"Unknown scenario.")
    access.limit("practice"+str(user["id"]),30)
    # No changes, alerts or investigation jobs become visible outside this transaction.
    with database() as conn, conn.transaction(force_rollback=True):
        sid=create_service(conn,user["organization_id"],"practice-"+secrets.token_hex(5))["id"]
        generate_samples(conn,sid,scenario,"practice")
        samples=conn.execute("SELECT level,message,response_time_ms,status_code FROM logs WHERE service_id=%s ORDER BY id",(sid,)).fetchall()
        matches=conn.execute("""SELECT r.name,i.severity,i.status FROM incidents i
            JOIN alert_rules r ON r.id=i.rule_id WHERE i.service_id=%s""",(sid,)).fetchall()
        return {"samples":samples,"matches":matches}


@app.post("/api/simulate/{service_id}")
def simulate(service_id:int,scenario:str="failure",user=Depends(current_user)):
    require(user,"admin","manager","engineer")
    with database() as conn:
        service=conn.execute("SELECT * FROM services WHERE id=%s AND organization_id=%s FOR UPDATE",(service_id,user["organization_id"])).fetchone()
        if not service:
            fail(404,"Service not found.")
        if scenario not in ("failure","recovery","latency"):
            fail(422,"Unknown scenario.")
        generate_samples(conn,service_id,scenario,service["name"])
        active=conn.execute("SELECT id FROM incidents WHERE service_id=%s AND status NOT IN ('resolved','closed') ORDER BY id DESC LIMIT 1",(service_id,)).fetchone()
        if scenario=="recovery" and active:
            event(conn,active["id"],user["id"],"recovery","Simulated health checks passed.")
        return {"incident_id":active["id"] if active else None,"scenario":scenario}

@app.get("/api/logs")
def logs(service_id:int|None=None,level:str|None=None,q:str="",before:int|None=None,hours:int|None=None,user=Depends(current_user)):
    conditions=["l.organization_id=%s"]
    params=[user["organization_id"]]
    for value,column in [(service_id,"l.service_id"),(level,"l.level"),(before,"l.id")]:
        if value is not None:
            conditions.append(column+(" < %s" if column=="l.id" else " = %s"))
            params.append(value)
    if hours is not None:
        if not 1<=hours<=168:
            fail(422,"Choose a time range up to 168 hours.")
        conditions.append("l.created_at>=now()-(%s * interval '1 hour')")
        params.append(hours)
    if q:
        conditions.append("(l.message ILIKE %s OR l.trace_id ILIKE %s)")
        params.extend(["%"+q[:200]+"%"]*2)
    with database() as conn:
        return conn.execute("SELECT l.*,s.name AS service FROM logs l JOIN services s ON s.id=l.service_id WHERE "+" AND ".join(conditions)+" ORDER BY l.id DESC LIMIT 150",params).fetchall()

@app.get("/api/rules")
def rules(user=Depends(current_user)):
    with database() as conn:
        return conn.execute("SELECT * FROM alert_rules WHERE organization_id=%s ORDER BY id",(user["organization_id"],)).fetchall()

@app.post("/api/rules",status_code=201)
def add_rule(data:RuleInput,user=Depends(current_user)):
    require(user,"admin","manager")
    if data.kind=="errors" and data.threshold>100:
        fail(422,"Error threshold must be at most 100.")
    with database() as conn:
        if data.service_id and not conn.execute("SELECT 1 FROM services WHERE id=%s AND organization_id=%s",(data.service_id,user["organization_id"])).fetchone():
            fail(404,"Service not found.")
        row=conn.execute("INSERT INTO alert_rules(organization_id,service_id,name,kind,threshold,window_seconds,severity,enabled) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
            (user["organization_id"],data.service_id,data.name,data.kind,data.threshold,data.window_seconds,data.severity,data.enabled)).fetchone()
        access.audit(conn,user,"Alert rule changed",row["id"])
        change(conn,user["organization_id"],"rule")
        return row

@app.patch("/api/rules/{rule_id}")
def toggle_rule(rule_id:int,enabled:bool,user=Depends(current_user)):
    require(user,"admin","manager")
    with database() as conn:
        row=conn.execute("UPDATE alert_rules SET enabled=%s WHERE id=%s AND organization_id=%s RETURNING *",(enabled,rule_id,user["organization_id"])).fetchone()
        if not row:
            fail(404,"Rule not found.")
        access.audit(conn,user,"Alert rule changed",row["id"])
        change(conn,user["organization_id"],"rule")
        return row

def incident_record(conn,incident_id,user,lock=False):
    row=conn.execute("SELECT i.*,s.name AS service,u.name AS assignee FROM incidents i JOIN services s ON s.id=i.service_id LEFT JOIN users u ON u.id=i.assignee_id WHERE i.id=%s AND i.organization_id=%s"+(" FOR UPDATE OF i" if lock else ""),
        (incident_id,user["organization_id"])).fetchone()
    if not row:
        fail(404,"Incident not found.")
    return row

@app.get("/api/incidents")
def incidents(user=Depends(current_user)):
    with database() as conn:
        return conn.execute("""SELECT i.*,s.name AS service,u.name AS assignee,
            (SELECT COUNT(*) FROM incident_logs WHERE incident_id=i.id) AS log_count
            FROM incidents i JOIN services s ON i.service_id=s.id LEFT JOIN users u ON u.id=i.assignee_id
            WHERE i.organization_id=%s ORDER BY i.created_at DESC LIMIT 200""",(user["organization_id"],)).fetchall()

@app.get("/api/incidents/{incident_id}")
def incident_detail(incident_id:int,user=Depends(current_user)):
    with database() as conn:
        row=incident_record(conn,incident_id,user)
        return {**row,
            "releases":conn.execute("SELECT revision,created_at FROM deployments WHERE service_id=%s AND created_at BETWEEN %s - interval '2 hours' AND coalesce(%s,now()) ORDER BY created_at",(row["service_id"],row["created_at"],row["resolved_at"])).fetchall(),
            "events":conn.execute("SELECT e.*,u.name AS actor FROM incident_events e LEFT JOIN users u ON u.id=e.actor_id WHERE incident_id=%s ORDER BY e.id DESC",(incident_id,)).fetchall(),
            "logs":conn.execute("SELECT l.*,s.name AS service FROM incident_logs il JOIN logs l ON l.id=il.log_id JOIN services s ON s.id=l.service_id WHERE il.incident_id=%s ORDER BY l.id DESC LIMIT 100",(incident_id,)).fetchall(),
            "analysis":conn.execute("SELECT * FROM investigations WHERE incident_id=%s ORDER BY id DESC LIMIT 1",(incident_id,)).fetchone(),
            "postmortem":conn.execute("SELECT * FROM postmortems WHERE incident_id=%s",(incident_id,)).fetchone(),
            "jobs":conn.execute("SELECT id,kind,status,attempts,error FROM jobs WHERE incident_id=%s ORDER BY id DESC LIMIT 10",(incident_id,)).fetchall()}

TRANSITIONS={"detected":["assigned"],"assigned":["investigating"],"investigating":["mitigated","resolved"],"mitigated":["investigating","resolved"],"resolved":["closed"],"closed":[]}

@app.patch("/api/incidents/{incident_id}")
def update_incident(incident_id:int,data:IncidentUpdate,user=Depends(current_user)):
    require(user,"admin","manager","engineer")
    with database() as conn:
        row=incident_record(conn,incident_id,user,True)
        if user["role"]=="engineer" and row["assignee_id"]!=user["id"]:
            fail(403,"Only the assigned engineer or an incident manager can change this incident.")
        if row["revision"]!=data.revision:
            fail(409,"This incident changed in another session. Refresh before saving.")
        if row["status"]=="closed":
            fail(409,"This incident is closed.")
        values={}
        if "assignee_id" in data.model_fields_set:
            require(user,"admin","manager")
            if data.assignee_id is not None and not conn.execute("SELECT 1 FROM users WHERE id=%s AND organization_id=%s AND approved AND (email_verified OR handle IS NOT NULL) AND NOT suspended AND role IN ('admin','manager','engineer')",(data.assignee_id,user["organization_id"])).fetchone():
                fail(400,"Choose an engineer in your organization.")
            values["assignee_id"]=data.assignee_id
        if data.severity is not None:
            require(user,"admin","manager")
            values["severity"]=data.severity
        if data.cause is not None:
            values["cause"]=data.cause.strip()
        if data.status and data.status!=row["status"]:
            if data.status not in TRANSITIONS[row["status"]]:
                fail(409,"That status transition is unavailable.")
            values["status"]=data.status
        if row["status"]=="detected" and values.get("assignee_id"):
            values["status"]="assigned"
        if values.get("status")=="assigned" and not values.get("assignee_id",row["assignee_id"]):
            fail(422,"Assign an engineer first.")
        if values.get("status")=="resolved" and not values.get("cause",row["cause"]):
            fail(422,"Record the confirmed cause or investigation outcome before resolution.")
        if not values:
            return row
        assignments=[f"{key}=%s" for key in values]
        if values.get("status")=="assigned":
            assignments.append("acknowledged_at=COALESCE(acknowledged_at,now())")
        if values.get("status")=="resolved":
            assignments.append("resolved_at=now()")
        conn.execute("UPDATE incidents SET "+",".join(assignments)+",revision=revision+1,updated_at=now() WHERE id=%s",(*values.values(),incident_id))
        access.audit(conn,user,"Incident updated",incident_id)
        if values.get("status")=="resolved" and row["deadline"]:
            from .alerts import notify
            late = conn.execute("UPDATE incidents SET breached_at=deadline WHERE id=%s AND resolved_at>deadline AND breached_at IS NULL RETURNING id",(incident_id,)).fetchone()
            if late:
                event(conn,incident_id,None,"breach","Resolution SLA breached")
                notify(conn,incident_id,"SLA breached")
            notify(conn,incident_id,"Resolved")
        event(conn,incident_id,user["id"],"update"," · ".join(f"{key.replace('_',' ')}: {value}" for key,value in values.items()))
        if values.get("status")=="resolved":
            enqueue(conn,incident_id,"postmortem")
        change(conn,user["organization_id"],"incident")
        return incident_record(conn,incident_id,user)

@app.post("/api/incidents/{incident_id}/notes",status_code=201)
def note(incident_id:int,data:Note,user=Depends(current_user)):
    require(user,"admin","manager","engineer")
    with database() as conn:
        incident_record(conn,incident_id,user,True)
        event(conn,incident_id,user["id"],"note",data.detail.strip())
        change(conn,user["organization_id"],"incident")
        return {"ok":True}

@app.post("/api/incidents/{incident_id}/investigate")
def request_analysis(incident_id:int,user=Depends(current_user)):
    require(user,"admin","manager","engineer")
    with database() as conn:
        incident_record(conn,incident_id,user,True)
        enqueue(conn,incident_id,"investigate")
        change(conn,user["organization_id"],"incident")
        return {"ok":True}

@app.post("/api/incidents/{incident_id}/postmortem")
def request_postmortem(incident_id:int,user=Depends(current_user)):
    require(user,"admin","manager","engineer")
    with database() as conn:
        item=incident_record(conn,incident_id,user,True)
        if item["status"] not in ("resolved","closed"):
            fail(409,"Resolve the incident first.")
        if conn.execute("SELECT 1 FROM postmortems WHERE incident_id=%s",(incident_id,)).fetchone():
            fail(409,"A postmortem already exists.")
        enqueue(conn,incident_id,"postmortem")
        change(conn,user["organization_id"],"incident")
        return {"ok":True}

@app.patch("/api/incidents/{incident_id}/postmortem")
def save_postmortem(incident_id:int,data:PostmortemUpdate,user=Depends(current_user)):
    require(user,"admin","manager","engineer")
    if data.approved:
        require(user,"admin","manager")
    with database() as conn:
        incident=incident_record(conn,incident_id,user,True)
        row=conn.execute("""UPDATE postmortems SET body=%s,revision=revision+1,status=%s,
            approved_by=%s,approved_at=CASE WHEN %s THEN now() ELSE NULL END WHERE incident_id=%s AND revision=%s AND status='draft' RETURNING *""",
            (data.body,"approved" if data.approved else "draft",user["id"] if data.approved else None,data.approved,incident_id,data.revision)).fetchone()
        if not row:
            fail(409,"Postmortem changed or is already approved.")
        if data.approved:
            conn.execute("INSERT INTO documents(organization_id,title,body) VALUES (%s,%s,%s)",(user["organization_id"],"Postmortem: "+incident["title"],data.body))
        access.audit(conn,user,"Report approved" if data.approved else "Report edited",incident_id)
        event(conn,incident_id,user["id"],"postmortem","Postmortem approved" if data.approved else "Postmortem draft edited")
        change(conn,user["organization_id"],"incident")
        return row

@app.get("/api/postmortems")
def postmortems(user=Depends(current_user)):
    with database() as conn:
        return conn.execute("SELECT p.*,i.title FROM postmortems p JOIN incidents i ON i.id=p.incident_id WHERE i.organization_id=%s ORDER BY i.id DESC",(user["organization_id"],)).fetchall()

@app.get("/api/documents")
def documents(user=Depends(current_user)):
    with database() as conn:
        return conn.execute("SELECT id,title,body,created_at FROM documents WHERE organization_id=%s ORDER BY id DESC",(user["organization_id"],)).fetchall()

@app.post("/api/documents",status_code=201)
def add_document(data:Document,user=Depends(current_user)):
    require(user,"admin","manager","engineer")
    with database() as conn:
        row=conn.execute("INSERT INTO documents(organization_id,title,body) VALUES (%s,%s,%s) RETURNING id,title,body,created_at",(user["organization_id"],data.title,data.body)).fetchone()
        access.audit(conn,user,"Added knowledge document",row["id"])
        change(conn,user["organization_id"],"document")
        return row

@app.get("/api/analytics")
def analytics(user=Depends(current_user)):
    org=user["organization_id"]
    with database() as conn:
        totals=conn.execute("""SELECT count(*) FILTER (WHERE i.status NOT IN ('resolved','closed')) AS active,
            count(*) FILTER (WHERE i.severity='critical' AND i.status NOT IN ('resolved','closed')) AS critical,
            count(*) FILTER (WHERE i.status IN ('resolved','closed')) AS resolved,
            avg(extract(epoch FROM (i.acknowledged_at-i.created_at))) FILTER (WHERE i.acknowledged_at IS NOT NULL) AS mtta,
            avg(extract(epoch FROM (i.resolved_at-i.created_at))) FILTER (WHERE i.resolved_at IS NOT NULL) AS mttr,
            avg(extract(epoch FROM (i.created_at-l.created_at))) FILTER (WHERE l.id IS NOT NULL) AS mttd
            FROM incidents i LEFT JOIN logs l ON l.id=i.first_log_id WHERE i.organization_id=%s""",(org,)).fetchone()
        counts=conn.execute("SELECT count(*) AS total,count(*) FILTER (WHERE level='ERROR') AS errors FROM logs WHERE organization_id=%s AND created_at>=now()-interval '24 hours'",(org,)).fetchone()
        trend=conn.execute("""SELECT date_trunc('hour',created_at) AS time,count(*) AS total,count(*) FILTER (WHERE level='ERROR') AS errors
            FROM logs WHERE organization_id=%s AND created_at>=now()-interval '24 hours' GROUP BY 1 ORDER BY 1""",(org,)).fetchall()
        by_service=conn.execute("SELECT s.name AS service,count(i.id) AS count FROM services s LEFT JOIN incidents i ON i.service_id=s.id WHERE s.organization_id=%s GROUP BY s.id,s.name ORDER BY count DESC",(org,)).fetchall()
        by_severity=conn.execute("SELECT severity,count(*) AS count FROM incidents WHERE organization_id=%s GROUP BY severity ORDER BY count DESC",(org,)).fetchall()
        incident_trend=conn.execute("SELECT date_trunc('day',created_at) AS time,count(*) AS count FROM incidents WHERE organization_id=%s AND created_at>=now()-interval '30 days' GROUP BY 1 ORDER BY 1",(org,)).fetchall()
        return {**totals,**counts,"trend":trend,"by_service":by_service,"by_severity":by_severity,"incident_trend":incident_trend}

@app.websocket("/ws")
async def websocket(ws:WebSocket):
    if ws.headers.get("origin") not in config.FRONTEND_ORIGINS:
        await ws.close(code=1008)
        return
    token=ws.cookies.get(config.SESSION_COOKIE)
    user=await asyncio.to_thread(lookup_session,token)
    if not user:
        await ws.close(code=1008)
        return
    await ws.accept()
    def last():
        with database() as conn:
            return conn.execute("SELECT COALESCE(max(id),0) AS id FROM changes WHERE organization_id=%s",(user["organization_id"],)).fetchone()["id"]
    cursor=await asyncio.to_thread(last)
    await ws.send_json({"type":"ready","cursor":cursor})
    try:
        while True:
            await asyncio.sleep(1)
            if not await asyncio.to_thread(lookup_session,token):
                await ws.close(code=1008)
                return
            next_cursor=await asyncio.to_thread(last)
            if next_cursor!=cursor:
                cursor=next_cursor
                await ws.send_json({"type":"refresh","cursor":cursor})
    except (WebSocketDisconnect,RuntimeError):
        return
