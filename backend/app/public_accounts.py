"""Standalone username workspaces. No public user can join the owner portal."""
import re
import secrets
from fastapi import HTTPException
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field
from . import access, config
from .db import database
from .detection import create_service, default_rules, ingest
from .models import LogInput
from .security import digest, password_hash


def handle(value):
    name = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{3,31}", name):
        raise HTTPException(422,"Use a 4–32 character username with letters, numbers, hyphens or underscores.")
    return name


def signup(data, source):
    access.limit("signup-source:"+source, 5)
    name = handle(data.email)
    if len(data.password)<8:
        raise HTTPException(422,"Choose a unique password of at least 8 characters.")
    recovery = secrets.token_urlsafe(32)
    try:
        with database() as conn:
            org=conn.execute("INSERT INTO organizations(name,retention_days) VALUES (%s,7) RETURNING id",(name+" workspace",)).fetchone()["id"]
            user=conn.execute("""INSERT INTO users(organization_id,name,email,handle,password_hash,role,approved,email_verified,recovery_hash)
                VALUES (%s,%s,%s,%s,%s,'manager',TRUE,FALSE,%s) RETURNING id,organization_id""",
                (org,name,name,name,password_hash(data.password),digest(recovery))).fetchone()
            default_rules(conn,org)
            service=create_service(conn,org,"Checkout · Sample","Synthetic training signals. Register a separate service for your own data.")
            for i in range(5):
                ingest(conn,service["id"],LogInput(level="ERROR",status_code=503,response_time_ms=2000,
                    message=f"[Sample] Database connection timeout. Pool 20/20 busy, {i+1} waiting."))
            access.audit(conn,user,"Created independent workspace")
            return {"recovery":recovery}
    except UniqueViolation:
        raise HTTPException(409,"Choose another username.")


class Reset(BaseModel):
    username: str = Field(max_length=32)
    recovery: str = Field(min_length=32,max_length=128)
    password: str = Field(min_length=8,max_length=128)


def reset(data,source):
    if not config.PUBLIC_WORKSPACES:
        raise HTTPException(404)
    access.limit("reset-source:"+source,5)
    replacement=secrets.token_urlsafe(32)
    with database() as conn:
        user=conn.execute("""SELECT id,organization_id FROM users WHERE handle=%s AND recovery_hash=%s
            AND NOT suspended AND role='manager' FOR UPDATE""",(handle(data.username),digest(data.recovery))).fetchone()
        if not user:
            raise HTTPException(400,"Invalid username or recovery code.")
        conn.execute("UPDATE users SET password_hash=%s,recovery_hash=%s WHERE id=%s",
                     (password_hash(data.password),digest(replacement),user["id"]))
        conn.execute("DELETE FROM sessions WHERE user_id=%s",(user["id"],))
        access.audit(conn,user,"Password reset using recovery code")
    return {"recovery":replacement}


def answer(incident,logs,question,context,user):
    from .ai import redact
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    with database() as conn:
        row=conn.execute("""INSERT INTO workspace_questions(user_id,day,used)
            VALUES (%s,(now() AT TIME ZONE 'UTC')::date,1)
            ON CONFLICT(user_id,day) DO UPDATE SET used=workspace_questions.used+1
            WHERE workspace_questions.used<50 RETURNING used""",(user["id"],)).fetchone()
        if not row:
            raise HTTPException(429,"Daily limit of 50 questions reached. Resets at midnight UTC.")
        docs=conn.execute("SELECT title,left(body,500) AS body FROM documents WHERE organization_id=%s ORDER BY id DESC LIMIT 30",(user["organization_id"],)).fetchall()
    q=question.text.lower()
    logs=redact(logs)
    changes=", ".join(str(r["revision"]) for r in context["releases"][:4])
    similar=", ".join(r["title"] for r in context["similar"][:3])
    related=", ".join(r["title"] for r in context["related"][:3])
    candidates=[f'{r["level"]} · {r["message"][:320]}' for r in logs]+[f'{r["title"]} · {r["body"]}' for r in docs]
    ranked=[]
    if candidates:
        matrix=TfidfVectorizer(analyzer="char_wb",ngram_range=(3,5)).fit_transform([q,*candidates])
        scores=cosine_similarity(matrix[:1],matrix[1:])[0]
        ranked=sorted(range(len(scores)),key=lambda i:-scores[i])
    symptoms=" ".join(candidates[:len(logs)]).lower()
    if "pool" in symptoms and ("busy" in symptoms or "exhaust" in symptoms):
        finding="Connection pool saturation is plausible. Check long-running queries and leaked connections before increasing the pool limit."
    elif "timeout" in symptoms or "latency" in symptoms:
        finding="Check downstream timings and compare slow traces with healthy requests. The logs alone cannot establish the cause."
    else:
        finding="Compare failing traces with healthy ones and check dependency health. There is no confirmed cause in the supplied evidence."
    if incident["cause"]:
        finding="Recorded cause: "+incident["cause"]
    if re.search(r"deploy|release|chang",q):
        finding="Preceding deployments: "+(changes or "none recorded in the prior two hours.")+" "+finding
    elif re.search(r"similar|histor|before|previous",q):
        finding="Similar resolved incidents: "+(similar or "none found.")+" "+finding
    elif re.search(r"service|affect|impact|related",q):
        finding="Correlated incidents: "+(related or "none found.")+" "+finding
    if ranked and ranked[0]>=len(logs) and scores[ranked[0]]>.08:
        finding+=" Runbook: "+candidates[ranked[0]]
    ids=[i for i in ranked if i<len(logs)][:3]
    return redact({"model":"Evidence search","answer":incident["title"]+" · "+incident["status"]+". "+finding,
                   "hypotheses":[{"claim":candidates[i],"evidence":[logs[i]["id"]]} for i in ids]})

