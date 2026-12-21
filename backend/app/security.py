import hashlib
import hmac
import secrets
from fastapi import HTTPException, Request
from .db import database
from . import config

def digest(value: str):
    return hashlib.sha256(value.encode()).hexdigest()

def password_hash(password: str):
    salt = secrets.token_hex(16)
    return salt + ":" + hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()

def check_password(password, stored):
    if not stored or len(password) > 128:
        return False
    salt, expected = stored.split(":")
    hashed = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return hmac.compare_digest(hashed, expected)

def lookup_session(token):
    if not token:
        return None
    with database() as conn:
        return conn.execute("""SELECT u.id,u.organization_id,u.name,u.email,u.role,(u.mfa_secret IS NOT NULL) AS mfa_enabled,o.name AS organization
            FROM sessions s JOIN users u ON s.user_id=u.id JOIN organizations o ON o.id=u.organization_id
            WHERE s.token_hash=%s AND s.expires_at>now() AND u.approved AND NOT u.suspended
            AND ((%s AND u.handle IS NOT NULL AND (u.role='manager' OR
                (u.role='admin' AND EXISTS(SELECT 1 FROM portal_settings p WHERE p.organization_id=u.organization_id)))) OR (NOT %s AND u.handle IS NULL AND u.email_verified))
            AND (%s OR NOT EXISTS(SELECT 1 FROM users demo WHERE demo.organization_id=u.organization_id AND demo.email='demo@incidentiq.test'))""", (digest(token),config.PUBLIC_WORKSPACES,config.PUBLIC_WORKSPACES,config.DEMO_MODE)).fetchone()

def current_user(request: Request):
    user = lookup_session(request.cookies.get(config.SESSION_COOKIE))
    if not user:
        raise HTTPException(401, "Sign in to continue.")
    return user

def require(user, *roles):
    if user["role"] not in roles:
        raise HTTPException(403, "Your role does not allow this action.")
