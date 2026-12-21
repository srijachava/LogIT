from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient


def test_public_boundaries(application, monkeypatch):
    from app import ai, config, access
    from app.db import database
    client = TestClient(application[0].app,base_url="https://testserver")
    monkeypatch.setattr(config,"COOKIE_SECURE",True)
    assert client.post("/api/auth/demo").status_code==404
    for endpoint in ("runtime","team","operations","incidents","copilot/models"):
        assert client.get("/api/"+endpoint).status_code==401
    account={"email":"admin@test.example","password":"test-password!"}
    cookie=client.post("/api/auth/login",json=account).headers["set-cookie"].lower()
    assert all(s in cookie for s in ("httponly","secure","samesite=lax"))
    sent=[]
    monkeypatch.setattr(access,"send_email",lambda recipient,subject,text:sent.append(text))
    monkeypatch.setattr(access,"origin","https://portal.example")
    signup=dict(account,name="Test viewer",email="public-check@test.example",role="admin")
    assert client.post("/api/auth/register",json=signup).status_code==201
    assert "https://portal.example/#verify=" in sent[-1]
    with database() as conn:
        row=conn.execute("SELECT role,approved,email_verified FROM users WHERE email=%s",(signup["email"],)).fetchone()
        assert row==dict(role="viewer",approved=False,email_verified=False)
        conn.execute("DELETE FROM auth_links WHERE user_id IN (SELECT id FROM users WHERE email=%s)",(signup["email"],))
        conn.execute("UPDATE users SET suspended=true WHERE email=%s",(signup["email"],))
    monkeypatch.setattr(config,"AI_DAILY_CALLS",0)
    assert not ai.provider_enabled()
    def attempt(_):
        try:
            ai.reserve_call()
            return 1
        except ai.DailyLimit:
            return 0
    assert not attempt(0)
    monkeypatch.setattr(config,"AI_DAILY_CALLS",3)
    with ThreadPoolExecutor(max_workers=6) as workers:
        assert sum(workers.map(attempt,range(12)))==3
    with database() as conn:
        conn.execute("DELETE FROM provider_usage")
