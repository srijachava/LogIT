import os
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, AwareDatetime
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .access import audit, limit
from .db import database, change, event
from .security import current_user, require
from . import ai, config

router = APIRouter()


def owned(conn, table, ident, user):
    row = conn.execute(f"SELECT * FROM {table} WHERE id=%s AND organization_id=%s FOR UPDATE",
                       (ident,user["organization_id"])).fetchone()
    if not row:
        raise HTTPException(404,"Record unavailable.")
    return row


class Policy(BaseModel):
    sla_minutes: int = Field(ge=1,le=43200)
    retention_days: int | None = Field(default=None,ge=1,le=3650)


class Shift(BaseModel):
    user_id: int
    starts: AwareDatetime
    ends: AwareDatetime


class ServiceUpdate(BaseModel):
    public_label: str | None = Field(default=None,max_length=80)
    upstream: int | None = None
    revision: str | None = Field(default=None,min_length=1,max_length=100)


@router.get("/api/status")
def status():
    with database() as conn:
        return conn.execute("""SELECT s.public_label AS name,
            CASE WHEN EXISTS(SELECT 1 FROM incidents WHERE service_id=s.id AND status NOT IN ('resolved','closed'))
            THEN 'degraded' WHEN heartbeat_enabled AND last_seen<now()-interval '120 seconds' THEN 'offline'
            WHEN last_seen IS NULL THEN 'unknown' ELSE 'operational' END AS health
            FROM services s JOIN portal_settings p ON p.organization_id=s.organization_id
            WHERE s.public_label IS NOT NULL ORDER BY 1""").fetchall()


@router.get("/api/operations")
def overview(user=Depends(current_user)):
    org=user["organization_id"]
    with database() as conn:
        policy=conn.execute("SELECT retention_days,sla_minutes FROM organizations WHERE id=%s",(org,)).fetchone()
        shifts=conn.execute("""SELECT s.*,u.name FROM shifts s JOIN users u ON u.id=s.user_id
            WHERE s.organization_id=%s AND ends>now() AND NOT suspended ORDER BY starts""",(org,)).fetchall()
        services=conn.execute("""SELECT s.id,s.name,s.public_label,d.upstream,
            (SELECT revision FROM deployments WHERE service_id=s.id ORDER BY created_at DESC LIMIT 1) AS release
            FROM services s LEFT JOIN dependencies d ON d.service_id=s.id WHERE organization_id=%s ORDER BY s.name""",(org,)).fetchall()
        anomalies=conn.execute("""SELECT a.log_id,a.score,s.name,l.response_time_ms,l.created_at FROM anomalies a
            JOIN logs l ON l.id=a.log_id JOIN services s ON s.id=l.service_id
            WHERE l.organization_id=%s ORDER BY l.created_at DESC LIMIT 20""",(org,)).fetchall()
        alerts=conn.execute("""SELECT a.kind,a.channel,a.incident_id,a.attempts,a.sent_at FROM alerts a
            JOIN incidents i ON i.id=a.incident_id WHERE i.organization_id=%s ORDER BY a.id DESC LIMIT 20""",(org,)).fetchall()
        return dict(policy=policy,shifts=shifts,services=services,anomalies=anomalies,alerts=alerts,
                    smtp=bool(os.getenv("SMTP_HOST")),slack=bool(os.getenv("SLACK_WEBHOOK_URL")))


@router.patch("/api/operations/policy")
def policy(data:Policy,user=Depends(current_user)):
    require(user,"admin")
    with database() as conn:
        conn.execute("UPDATE organizations SET sla_minutes=%s,retention_days=%s WHERE id=%s",
                     (data.sla_minutes,data.retention_days,user["organization_id"]))
        audit(conn,user,"Updated SLA and retention",data.model_dump_json())
    return data


@router.post("/api/operations/shifts")
def shift(data:Shift,user=Depends(current_user)):
    require(user,"admin","manager")
    org=user["organization_id"]
    with database() as conn:
        conn.execute("SELECT id FROM organizations WHERE id=%s FOR UPDATE",(org,))
        member=owned(conn,"users",data.user_id,user)
        if member["role"]=="viewer" or member["suspended"] or not member["approved"] or not (member["email_verified"] or member.get("handle")) or data.ends<=data.starts:
            raise HTTPException(422,"Choose an active responder and a valid time range.")
        if conn.execute("""SELECT 1 FROM shifts s JOIN users u ON u.id=s.user_id
                WHERE s.organization_id=%s AND NOT suspended AND u.role<>'viewer' AND starts<%s AND ends>%s""",
                (org,data.ends,data.starts)).fetchone():
            raise HTTPException(409,"An on-call shift overlaps this time.")
        conn.execute("INSERT INTO shifts(organization_id,user_id,starts,ends) VALUES (%s,%s,%s,%s)",
                     (org,data.user_id,data.starts,data.ends))
        audit(conn,user,"Scheduled responder",data.model_dump_json())
    return data


@router.post("/api/operations/shifts/{sid}/cancel")
def cancel_shift(sid:int,user=Depends(current_user)):
    require(user,"admin","manager")
    with database() as conn:
        owned(conn,"shifts",sid,user)
        conn.execute("DELETE FROM shifts WHERE id=%s",(sid,))
        audit(conn,user,"Cancelled shift",sid)
    return {"ok":True}


@router.patch("/api/operations/services/{sid}")
def edit_service(sid:int,data:ServiceUpdate,user=Depends(current_user)):
    require(user,"admin","manager")
    with database() as conn:
        owned(conn,"services",sid,user)
        if "public_label" in data.model_fields_set:
            require(user,"admin")
            conn.execute("UPDATE services SET public_label=%s WHERE id=%s",((data.public_label or "").strip() or None,sid))
        if "upstream" in data.model_fields_set:
            if data.upstream == sid:
                raise HTTPException(422,"Choose another service.")
            conn.execute("DELETE FROM dependencies WHERE service_id=%s",(sid,))
            if data.upstream:
                owned(conn,"services",data.upstream,user)
                conn.execute("INSERT INTO dependencies(service_id,upstream) VALUES (%s,%s)",(sid,data.upstream))
        if data.revision:
            conn.execute("INSERT INTO deployments(service_id,revision) VALUES (%s,%s)",(sid,data.revision))
        audit(conn,user,"Service configuration or deployment",f"{sid} {data.model_dump_json(exclude_unset=True)}")
    return {"ok":True}


@router.get("/api/incidents/{iid}/context")
def context(iid:int,user=Depends(current_user)):
    with database() as conn:
        incident=owned(conn,"incidents",iid,user)
        recent=conn.execute("""SELECT id,title,cause FROM incidents WHERE organization_id=%s AND id<>%s
            AND status IN ('closed','resolved') AND created_at<%s ORDER BY created_at DESC LIMIT 250""",
            (user["organization_id"],iid,incident["created_at"])).fetchall()
        matches=conn.execute("""SELECT DISTINCT i.id,i.title FROM incidents i WHERE i.organization_id=%s
            AND i.service_id<>%s AND abs(extract(epoch FROM i.created_at-%s))<=3600 AND
            (EXISTS(SELECT 1 FROM dependencies d WHERE (d.service_id,d.upstream) IN ((i.service_id,%s),(%s,i.service_id)))
            OR EXISTS(SELECT 1 FROM incident_logs a JOIN logs l ON l.id=a.log_id
                JOIN logs m ON m.trace_id=l.trace_id AND m.trace_id<>'' JOIN incident_logs b ON b.log_id=m.id
                WHERE a.incident_id=%s AND b.incident_id=i.id))""",
            (user["organization_id"],incident["service_id"],incident["created_at"],incident["service_id"],incident["service_id"],iid)).fetchall()
        releases=conn.execute("""SELECT revision,created_at FROM deployments WHERE service_id=%s
            AND created_at BETWEEN %s - interval '2 hours' AND %s ORDER BY created_at DESC""",
            (incident["service_id"],incident["created_at"],incident["created_at"])).fetchall()
        actions=conn.execute("SELECT * FROM remedies WHERE incident_id=%s ORDER BY id DESC",(iid,)).fetchall()
    similar=[]
    if recent:
        matrix=TfidfVectorizer(analyzer="char_wb",ngram_range=(3,5)).fit_transform(
            [r["title"]+" "+r["cause"] for r in [incident,*recent]])
        scores=cosine_similarity(matrix[:1],matrix[1:])[0]
        similar=sorted([dict(row,score=round(float(score),3)) for row,score in zip(recent,scores) if score>0.1],
                       key=lambda item:item["score"],reverse=True)[:5]
    return dict(similar=similar,related=matches,releases=releases,actions=actions,deadline=incident["deadline"],
                breached=incident["breached_at"],escalated=incident["escalated_at"])


class Question(BaseModel):
    text:str=Field(min_length=2,max_length=1200)
    history:list[str]=Field(default_factory=list,max_length=6)


class ChatQuestion(Question):
    model: str | None = Field(default=None, min_length=1, max_length=200)


@router.get("/api/copilot/models")
def model_options(user=Depends(current_user)):
    require(user,"admin","manager","engineer")
    if config.PUBLIC_WORKSPACES:
        return {"models":["Evidence search"],"default":"Evidence search","offline":False,"local":True}
    try:
        models = ai.copilot_models()
    except (ai.httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return {"models":[config.AI_MODEL],"default":config.AI_MODEL,"offline":True}
    return {"models":models,"default":config.AI_MODEL if config.AI_MODEL in models else models[0],"offline":False}


@router.post("/api/incidents/{iid}/ask")
def ask(iid:int,data:ChatQuestion,user=Depends(current_user)):
    require(user,"admin","manager","engineer")
    limit("chat"+str(user["id"]),30)
    with database() as conn:
        incident=owned(conn,"incidents",iid,user)
        logs=conn.execute("""SELECT l.id,l.message,l.level,s.name AS service FROM incident_logs il
            JOIN logs l ON l.id=il.log_id JOIN services s ON s.id=l.service_id
            WHERE il.incident_id=%s ORDER BY l.id DESC LIMIT 12""",(iid,)).fetchall()
    if config.PUBLIC_WORKSPACES:
        from .public_accounts import answer
        return answer(incident,logs,data,context(iid,user),user)
    if not ai.provider_enabled():
        raise HTTPException(503,"Configure an AI provider to ask questions.")
    model = data.model or config.AI_MODEL
    if model != config.AI_MODEL and model not in model_options(user)["models"]:
        raise HTTPException(422,"Model unavailable. Reopen Copilot to refresh the list.")
    evidence=context(iid,user)
    incident["context"]={k:evidence[k][:5] for k in ("related","similar","releases")}
    incident["title"] += "\nAnswer the latest question in the summary. Prior conversation: " + " ".join(
        t[:800] for t in data.history) + "\nQuestion: " + data.text
    try:
        _,report=ai.investigate(incident,logs,model=model)
    except ai.DailyLimit:
        raise HTTPException(429,"Daily AI call limit reached. Resets at midnight UTC.")
    except (ValueError,KeyError,TypeError,ai.httpx.HTTPError):
        raise HTTPException(502,"The model did not return a valid response. Try again.")
    return {"model":model,"answer":report["summary"],"hypotheses":report["hypotheses"]}


@router.get("/api/incidents/{iid}/export")
def export(iid:int,user=Depends(current_user)):
    with database() as conn:
        item=owned(conn,"incidents",iid,user)
        events=conn.execute("SELECT created_at,detail FROM incident_events WHERE incident_id=%s ORDER BY id",(iid,)).fetchall()
        report=conn.execute("SELECT body,status FROM postmortems WHERE incident_id=%s",(iid,)).fetchone()
        audit(conn,user,"Exported incident",iid)
    lines=[f"# INC-{iid} {item['title']}",item["severity"],item["status"],item["cause"],"## Timeline"]
    lines.extend(f"- {e['created_at']} {e['detail']}" for e in events)
    if report:
        lines.extend(["## Postmortem ("+report["status"]+")",report["body"]])
    return Response(ai.redact("\n\n".join(lines)),media_type="text/markdown",
                    headers={"Content-Disposition":f'attachment; filename="incident-{iid}.md"'})


@router.post("/api/incidents/{iid}/remedies")
def propose(iid:int,data:Question,user=Depends(current_user)):
    require(user,"admin","manager","engineer")
    with database() as conn:
        incident=owned(conn,"incidents",iid,user)
        if incident["status"] in ("closed","resolved"):
            raise HTTPException(409,"Incident already resolved.")
        conn.execute("INSERT INTO remedies(incident_id,requester,reason) VALUES (%s,%s,%s)",(iid,user["id"],data.text))
        event(conn,iid,user["id"],"proposal","Proposed credential rotation: "+data.text)
        audit(conn,user,"Proposed ingestion key rotation",iid)
        change(conn,user["organization_id"],"incident")
    return {"ok":True}


@router.post("/api/incidents/{iid}/remedies/{rid}")
def decide(iid:int,rid:int,approve:bool,user=Depends(current_user)):
    require(user,"admin","manager")
    with database() as conn:
        incident=owned(conn,"incidents",iid,user)
        proposal=conn.execute("SELECT * FROM remedies WHERE id=%s AND incident_id=%s FOR UPDATE",(rid,iid)).fetchone()
        if not proposal or proposal["status"]!="pending" or proposal["requester"]==user["id"]:
            raise HTTPException(409,"A different reviewer must decide a pending request.")
        if approve and incident["status"] in ("resolved","closed"):
            raise HTTPException(409,"Incident already resolved.")
        status="executed" if approve else "rejected"
        result={"status":status}
        if approve:
            import secrets
            from .security import digest
            key=secrets.token_urlsafe(32)
            conn.execute("UPDATE services SET api_key_hash=%s WHERE id=%s",(digest(key),incident["service_id"]))
            result["api_key"]=key
        conn.execute("UPDATE remedies SET status=%s,approver=%s WHERE id=%s",(status,user["id"],rid))
        event(conn,iid,user["id"],"remediation","Ingestion key rotation "+status)
        audit(conn,user,"Remediation "+status,rid)
        change(conn,user["organization_id"],"incident")
    return result

@router.get("/api/pulse")
def pulse(hours:int=24, service_id:int|None=None, user=Depends(current_user)):
    if hours not in (1,6,24,168):
        raise HTTPException(422,"Select one hour, six hours, one day or seven days.")
    org=user["organization_id"]
    with database() as conn:
        if service_id is not None:
            owned(conn,"services",service_id,user)
        series=conn.execute("""
            WITH samples AS (
              SELECT floor(extract(epoch FROM now()-created_at)/%s)::int AS bucket, *
              FROM logs WHERE organization_id=%s AND created_at>now()-make_interval(hours=>%s)
              AND service_id=coalesce(%s,service_id)
            )
            SELECT now()-((n+1)*%s)*interval '1 second' AS time,
              count(id) AS logs, avg(cpu_percent) AS cpu, avg(memory_percent) AS memory,
              avg(response_time_ms)::float AS latency, avg(probe_ok::int)::float*100 AS uptime,
              count(status_code)::float/%s AS throughput,
              avg((status_code>=500)::int)::float*100 AS errors
            FROM generate_series(47,0,-1) n LEFT JOIN samples ON bucket=n GROUP BY n ORDER BY n DESC
        """,(75*hours,org,hours,service_id,75*hours,75*hours)).fetchall()
        activity=conn.execute("""SELECT e.id,e.incident_id,e.kind,e.detail,e.created_at,i.title,u.name
            FROM incident_events e JOIN incidents i ON i.id=e.incident_id LEFT JOIN users u ON u.id=e.actor_id
            WHERE i.organization_id=%s ORDER BY e.id DESC LIMIT 40""",(org,)).fetchall()
        pending=conn.execute("""SELECT r.incident_id,r.reason,r.created_at,u.name FROM remedies r
            JOIN incidents i ON i.id=r.incident_id JOIN users u ON u.id=r.requester
            WHERE i.organization_id=%s AND r.status='pending' ORDER BY r.id DESC""",(org,)).fetchall() if user["role"] in ("admin","manager") else []
        releases=conn.execute("""SELECT d.revision,d.created_at,s.name FROM deployments d
            JOIN services s ON s.id=d.service_id WHERE s.organization_id=%s ORDER BY d.created_at DESC LIMIT 50""",(org,)).fetchall()
        sla=conn.execute("""SELECT avg((resolved_at<=deadline)::int)::float*100 AS rate FROM incidents
            WHERE organization_id=%s AND resolved_at IS NOT NULL AND deadline IS NOT NULL""",(org,)).fetchone()
        insight=conn.execute("""SELECT v.incident_id,v.report->>'summary' AS summary,v.mode FROM investigations v
            JOIN incidents i ON i.id=v.incident_id WHERE i.organization_id=%s ORDER BY v.id DESC LIMIT 1""",(org,)).fetchone()
        return dict(series=series,activity=activity,pending=pending,releases=releases,sla=sla["rate"],insight=insight)
