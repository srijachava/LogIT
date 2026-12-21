from fastapi.testclient import TestClient


def test_public_accounts(application,monkeypatch):
    from app import config
    from app.db import database
    origin="https://testserver"
    for k,v in dict(PUBLIC_WORKSPACES=True,SESSION_COOKIE="__Host-logit",COOKIE_SECURE=True,FRONTEND_ORIGINS=[origin]).items():
        monkeypatch.setattr(config,k,v)
    clients=[]
    for name in ("testone","testtwo"):
        c=TestClient(application[0].app,base_url=origin,headers={"origin":origin})
        data=dict(name=name,email=name,password="eight123")
        response=c.post("/api/auth/register",json=data)
        assert response.status_code==201,response.text
        recovery=response.json()["recovery"]
        assert c.post("/api/auth/login",json=data).is_success
        clients.append(c)
    a,b=clients
    path="/api/incidents/"+str(a.get("/api/incidents").json()[0]["id"])
    assert b.get(path).status_code==404
    question={"text":"why is checkout failing?"}
    assert b.post(path+"/ask",json=question).status_code==404
    assert a.post(path+"/ask",json=question).json()["hypotheses"]
    assert a.get("/api/audit").status_code==404
    reset=dict(username=name,recovery=recovery,password="newpass8")
    assert b.post("/api/auth/recover",json=reset).is_success
    assert b.get("/api/auth/me").status_code==401
    assert b.post("/api/auth/recover",json=reset).status_code==400
    with database() as conn:
        conn.execute("DELETE FROM jobs WHERE incident_id IN (SELECT id FROM incidents WHERE organization_id IN (SELECT organization_id FROM users WHERE handle IS NOT NULL))")

        conn.execute("UPDATE incidents SET status='resolved' WHERE organization_id IN (SELECT organization_id FROM users WHERE handle IS NOT NULL)")

    # Only an administrator in the server-configured portal can sign in publicly.
    with database() as conn:
        conn.execute("UPDATE users SET handle='testowner' WHERE email='admin@test.example'")
        conn.execute("UPDATE users SET handle='otheradmin' WHERE email='other@test.example'")
    owner=TestClient(application[0].app,base_url=origin,headers={"origin":origin})
    try:
        assert owner.post("/api/auth/login",json={"email":"otheradmin","password":"test-password!"}).status_code==401
        assert owner.post("/api/auth/login",json={"email":"testowner","password":"test-password!"}).json()["role"]=="admin"
        assert owner.get("/api/auth/me").json()["role"]=="admin"
        assert owner.get("/api/runtime").is_success
        assert owner.get("/api/audit").is_success
        assert owner.get(path).status_code==404
        assert a.get("/api/runtime").status_code==404
        credentials={"username":"newowner","password":"test-password!","new_password":"owner123"}
        assert a.post("/api/account/owner-credentials",json=credentials).status_code==403
        assert owner.post("/api/account/owner-credentials",json={**credentials,"password":"wrong-password"}).status_code==403
        assert owner.post("/api/account/owner-credentials",json=credentials).is_success
        assert owner.get("/api/auth/me").status_code==401
        assert owner.post("/api/auth/login",json={"email":"newowner","password":"owner123"}).json()["role"]=="admin"
    finally:
        with database() as conn:
            conn.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE handle IN ('testowner','otheradmin','newowner'))")
            from app.security import password_hash
            conn.execute("UPDATE users SET email='admin@test.example',password_hash=%s WHERE handle='newowner'",(password_hash("test-password!"),))
            conn.execute("UPDATE users SET handle=NULL WHERE handle IN ('testowner','otheradmin','newowner')")
