import os
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from pathlib import Path

import pyotp
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from psycopg.errors import UniqueViolation

from . import config
from .db import database, change
from .security import current_user, password_hash, digest, require, check_password

router = APIRouter()
origin = config.FRONTEND_ORIGINS[0].rstrip("/")


def audit(conn, user, action, target=""):
    conn.execute("INSERT INTO audit_log(organization_id,actor,action,target) VALUES (%s,%s,%s,%s)",
                 (user["organization_id"], user["id"], action, str(target)))


def limit(bucket, maximum=6):
    with database() as conn:
        row = conn.execute("""INSERT INTO auth_limits(bucket,attempts) VALUES (%s,1)
            ON CONFLICT(bucket) DO UPDATE SET
            attempts=CASE WHEN auth_limits.starts < now()-interval '10 minutes' THEN 1 ELSE auth_limits.attempts+1 END,
            starts=CASE WHEN auth_limits.starts < now()-interval '10 minutes' THEN now() ELSE auth_limits.starts END
            RETURNING attempts""", (digest(bucket),)).fetchone()
    if row["attempts"] > maximum:
        raise HTTPException(429, "Too many attempts. Try again in ten minutes.")


def send_email(recipient, subject, text):
    message = EmailMessage()
    message["From"] = os.getenv("MAIL_FROM") or "logit@localhost"
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(text)
    host = os.getenv("SMTP_HOST")
    if host:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT") or "587"), timeout=10) as client:
            client.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                client.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
            client.send_message(message)
    elif os.getenv("LOCAL_MAIL") == "true" and not config.COOKIE_SECURE and origin.startswith("http://localhost:"):
        directory = Path(__file__).resolve().parents[2] / ".local/mail"
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = directory / (secrets.token_hex(12) + ".eml")
        with path.open("xb") as output:
            output.write(message.as_bytes())
    else:
        raise HTTPException(503, "Email delivery is not configured.")


def issue_link(conn, account, purpose):
    token = secrets.token_urlsafe(32)
    conn.execute("""INSERT INTO auth_links(token_hash,user_id,purpose,expires)
        VALUES (%s,%s,%s,now()+interval '30 minutes')
        ON CONFLICT(user_id,purpose) DO UPDATE SET token_hash=excluded.token_hash,expires=excluded.expires""",
        (digest(token), account["id"], purpose))
    subject = "Verify your email" if purpose == "verify" else "Reset your password"
    send_email(account["email"], "LogIT – " + subject,
               f"{subject} within 30 minutes.\n{origin}/#{purpose}={token}\n")


class LinkRequest(BaseModel):
    email: str = Field(max_length=254)


class Redeem(BaseModel):
    token: str = Field(min_length=32, max_length=100)
    password: str | None = Field(default=None, min_length=8, max_length=128)


@router.post("/api/auth/request/{purpose}")
def request_link(purpose: str, data: LinkRequest):
    if purpose not in ("verify", "reset"):
        raise HTTPException(404)
    address = data.email.strip().lower()
    limit(purpose + address, 3)
    with database() as conn:
        account = conn.execute("SELECT * FROM users WHERE email=%s AND NOT suspended FOR UPDATE", (address,)).fetchone()
        if account and (purpose == "reset" or not account["email_verified"]):
            issue_link(conn, account, purpose)
            audit(conn, account, purpose + " requested")
    return {"ok": True}


@router.post("/api/auth/redeem/{purpose}")
def redeem(purpose: str, data: Redeem):
    with database() as conn:
        link = conn.execute("""DELETE FROM auth_links WHERE token_hash=%s AND purpose=%s
            AND expires>now() RETURNING user_id""", (digest(data.token), purpose)).fetchone()
        if not link:
            raise HTTPException(400, "This link is invalid or expired.")
        uid = link["user_id"]
        if purpose == "reset":
            if not data.password:
                raise HTTPException(422, "Enter a new password.")
            conn.execute("UPDATE users SET password_hash=%s WHERE id=%s", (password_hash(data.password),uid))
            conn.execute("DELETE FROM sessions WHERE user_id=%s", (uid,))
        elif purpose == "verify":
            conn.execute("UPDATE users SET email_verified=true WHERE id=%s", (uid,))
        else:
            raise HTTPException(404)
        user = conn.execute("SELECT id,organization_id FROM users WHERE id=%s", (uid,)).fetchone()
        audit(conn,user,purpose + " completed")
        change(conn,user["organization_id"],"team")
    return {"ok":True}


def cipher():
    if not os.getenv("MFA_KEY"):
        raise HTTPException(503,"Configure MFA_KEY on the server first.")
    return Fernet(os.environ["MFA_KEY"])


def check_factor(conn, account, code):
    if not account["mfa_secret"]:
        return
    secret = cipher().decrypt(account["mfa_secret"].encode()).decode()
    step = int(time.time()) // 30
    if not code or not pyotp.TOTP(secret).verify(code, for_time=step*30) or (account["mfa_step"] or 0) >= step:
        raise HTTPException(401,"Enter a fresh six-digit authenticator code.")
    conn.execute("UPDATE users SET mfa_step=%s WHERE id=%s",(step,account["id"]))


class Factor(BaseModel):
    password: str = Field(max_length=128)
    code: str = Field(pattern=r"^[0-9]{6}$")
    enrollment: str | None = Field(default=None,max_length=512)


@router.post("/api/account/enroll")
def enroll(user=Depends(current_user)):
    secret = pyotp.random_base32()
    token = cipher().encrypt(f"{user['id']}:{secret}".encode()).decode()
    return {"secret":secret,"enrollment":token}


@router.post("/api/account/mfa")
def factor(data: Factor, user=Depends(current_user)):
    from cryptography.fernet import InvalidToken
    limit("factor"+str(user["id"]))
    with database() as conn:
        account = conn.execute("SELECT * FROM users WHERE id=%s FOR UPDATE",(user["id"],)).fetchone()
        if not check_password(data.password,account["password_hash"]):
            raise HTTPException(403,"Check your password.")
        encrypted = None
        if data.enrollment:
            if account["mfa_secret"]:
                raise HTTPException(409,"Disable existing MFA before changing devices.")
            try:
                owner,secret = cipher().decrypt(data.enrollment.encode(),ttl=600).decode().split(":")
            except (ValueError,InvalidToken):
                raise HTTPException(400,"Restart enrollment.")
            if owner != str(user["id"]) or not pyotp.TOTP(secret).verify(data.code):
                raise HTTPException(400,"Check your code or restart enrollment.")
            encrypted = cipher().encrypt(secret.encode()).decode()
        else:
            check_factor(conn,account,data.code)
        conn.execute("UPDATE users SET mfa_secret=%s,mfa_step=%s WHERE id=%s",
                     (encrypted,int(time.time())//30 if encrypted else None,user["id"]))
        conn.execute("DELETE FROM sessions WHERE user_id=%s",(user["id"],))
        audit(conn,user,"MFA enabled" if encrypted else "MFA disabled")
    return {"ok":True}


class OwnerCredentials(BaseModel):
    username: str = Field(min_length=4,max_length=32)
    password: str = Field(min_length=8,max_length=128)
    new_password: str = Field(min_length=8,max_length=128)
    code: str | None = Field(default=None,max_length=6)


@router.post("/api/account/owner-credentials")
def update_owner_credentials(data: OwnerCredentials, user=Depends(current_user)):
    from .public_accounts import handle

    if not config.PUBLIC_WORKSPACES:
        raise HTTPException(404)
    require(user,"admin")
    username = handle(data.username)
    limit("owner-credentials"+str(user["id"]))
    try:
        with database() as conn:
            account = conn.execute("""SELECT u.* FROM users u JOIN portal_settings p
                ON p.organization_id=u.organization_id WHERE u.id=%s AND u.role='admin'
                AND u.approved AND NOT u.suspended FOR UPDATE OF u""",(user["id"],)).fetchone()
            if not account or not check_password(data.password,account["password_hash"]):
                raise HTTPException(403,"Check your current password.")
            check_factor(conn,account,data.code)
            conn.execute("UPDATE users SET handle=%s,email=%s,password_hash=%s WHERE id=%s",
                         (username,username,password_hash(data.new_password),user["id"]))
            conn.execute("DELETE FROM sessions WHERE user_id=%s",(user["id"],))
            audit(conn,user,"Administrator credentials changed")
            change(conn,user["organization_id"],"team")
    except UniqueViolation:
        raise HTTPException(409,"Choose another username.")
    return {"ok":True}


@router.patch("/api/team/{uid}/suspension")
def suspend(uid:int, suspended:bool, user=Depends(current_user)):
    require(user,"admin")
    with database() as conn:
        target = conn.execute("""UPDATE users SET suspended=%s WHERE id=%s AND organization_id=%s
            AND role<>'admin' RETURNING id""",(suspended,uid,user["organization_id"])).fetchone()
        if not target:
            raise HTTPException(404,"Member unavailable.")
        if suspended:
            conn.execute("DELETE FROM sessions WHERE user_id=%s",(uid,))
            conn.execute("DELETE FROM auth_links WHERE user_id=%s",(uid,))
        audit(conn,user,"Suspended" if suspended else "Restored",uid)
        change(conn,user["organization_id"],"team")
    return {"ok":True}


@router.post("/api/services/{sid}/rotate")
def rotate(sid:int,user=Depends(current_user)):
    require(user,"admin","manager")
    key = secrets.token_urlsafe(32)
    with database() as conn:
        if not conn.execute("UPDATE services SET api_key_hash=%s WHERE id=%s AND organization_id=%s RETURNING id",
                            (digest(key),sid,user["organization_id"])).fetchone():
            raise HTTPException(404)
        audit(conn,user,"Rotated ingestion key",sid)
    return {"api_key":key}


@router.get("/api/audit")
def history(user=Depends(current_user)):
    require(user,"admin")
    with database() as conn:
        return conn.execute("""SELECT a.*,u.name FROM audit_log a LEFT JOIN users u ON a.actor=u.id
            WHERE a.organization_id=%s ORDER BY a.id DESC LIMIT 200""",(user["organization_id"],)).fetchall()
