import os
import secrets
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from fastapi.testclient import TestClient
import pytest

@pytest.fixture(scope="session")
def application():
    from dotenv import load_dotenv
    from pathlib import Path
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    source=os.environ["DATABASE_URL"]
    name="incidentiq_test_"+secrets.token_hex(5)
    admin=make_conninfo(source,dbname="postgres")
    with psycopg.connect(admin,autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    os.environ["DATABASE_URL"]=make_conninfo(source,dbname=name)
    os.environ["DEMO_MODE"]="false"
    try:
        from app import config
        from app.main import app
        from app.worker import drain
        if os.getenv("TEST_REAL_AI") != "1":
            config.OPENAI_API_KEY=""
            config.OPENAI_BASE_URL="https://api.openai.com/v1"
        with TestClient(app) as client:
            from app.db import database
            from app.security import password_hash
            from app.detection import default_rules
            with database() as conn:
                for org_name,account_name,email in (("AI evaluation","AI evaluator","ai-eval@test.example"),("Test org","Test Admin","admin@test.example"),("Other org","Other user","other@test.example")):
                    org=conn.execute("INSERT INTO organizations(name) VALUES (%s) RETURNING id",(org_name,)).fetchone()["id"]
                    conn.execute("INSERT INTO users(organization_id,name,email,password_hash,role) VALUES (%s,%s,%s,%s,'admin')",(org,account_name,email,password_hash("test-password!")))
                    default_rules(conn,org)
                    if org_name=="Test org":
                        conn.execute("INSERT INTO portal_settings(organization_id) VALUES (%s)",(org,))
            yield client,drain
    finally:
        with psycopg.connect(admin,autocommit=True) as connection:
            connection.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))

