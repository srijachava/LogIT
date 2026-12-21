import pyotp
from fastapi.testclient import TestClient


def test_security_and_response(application,monkeypatch):
    from app import access, ai, maintenance
    from app.db import database
    from cryptography.fernet import Fernet
    monkeypatch.setenv("MFA_KEY",Fernet.generate_key().decode())
    client=TestClient(application[0].app)
    password="test-password!"
    client.post("/api/auth/login",json={"email":"other@test.example","password":password}).json()
    member={"email":"oncall@test.example","password":password,"name":"Responder","role":"engineer"}
    messages=[]
    monkeypatch.setattr(access,"send_email",lambda recipient,subject,text:messages.append(text))
    uid=client.post("/api/team",json=member).json()["id"]
    responder=TestClient(client.app)
    assert responder.post("/api/auth/redeem/verify",json={"token":messages[-1].split("#verify=")[1].strip()}).status_code==200
    assert responder.post("/api/auth/login",json=member).status_code==200
    assert responder.get("/api/audit").status_code==403
    assert client.patch(f"/api/team/{uid}/suspension?suspended=true").status_code==200
    assert responder.get("/api/auth/me").status_code==401
    client.patch(f"/api/team/{uid}/suspension?suspended=false")
    assert responder.post("/api/auth/login",json=member).status_code==200
    messages=[]
    monkeypatch.setattr(access,"send_email",lambda recipient,subject,text:messages.append(text))
    responder.post("/api/auth/request/reset",json=member)
    token=messages[-1].split("#reset=")[1].strip()
    assert responder.post("/api/auth/redeem/reset",json={"token":token,"password":"replacement-pass"}).status_code==200
    assert responder.get("/api/auth/me").status_code==401
    assert responder.post("/api/auth/login",json=member).status_code==401
    member["password"]="replacement-pass"
    assert responder.post("/api/auth/login",json=member).status_code==200
    setup=responder.post("/api/account/enroll").json()
    otp=pyotp.TOTP(setup["secret"])
    assert responder.post("/api/account/mfa",json={**member,"code":otp.now(),"enrollment":setup["enrollment"]}).status_code==200
    assert responder.post("/api/auth/login",json=member).status_code==401
    with database() as conn:
        conn.execute("UPDATE users SET mfa_step=NULL WHERE id=%s",(uid,))
    assert responder.post("/api/auth/login",json={**member,"code":otp.now()}).status_code==200
    assert responder.post("/api/auth/login",json={**member,"code":otp.now()}).status_code==401
    for _ in range(9):
        blocked=responder.post("/api/auth/login",json={"email":"unknown@test.example","password":password})
    assert blocked.status_code==429
    assert "secret123" not in ai.redact("password=secret123")
    assert "foo@" not in ai.redact("foo@example.org")
    before=client.get("/api/services").json()
    for scenario,count in [("failure",6),("latency",4),("recovery",4)]:
        result=client.post("/api/practice?scenario="+scenario).json()
        assert len(result["samples"])==count and bool(result["matches"])==(scenario!="recovery")
    assert client.get("/api/services").json()==before
    service=client.post("/api/services",json={"name":"orders-internal"}).json()
    sid=service["id"]
    sample={"level":"INFO","message":"probe","cpu_percent":25,"memory_percent":68,"probe_ok":True,"status_code":200}
    assert client.post("/api/ingest",headers={"authorization":"Bearer "+service["api_key"]},json=sample).status_code==201
    pulse=client.get(f"/api/pulse?hours=1&service_id={sid}").json()
    assert len(pulse["series"])==48 and pulse["series"][-1]["cpu"]==25 and pulse["series"][-1]["uptime"]==100
    assert client.get("/api/pulse?hours=2").status_code==422
    assert client.get("/api/pulse?service_id=9999999").status_code==404
    assert client.patch("/api/operations/policy",json={"sla_minutes":30,"retention_days":7}).status_code==200
    assert client.patch(f"/api/operations/services/{sid}",json={"revision":"release-1","public_label":"Orders"}).status_code==200
    assert client.get("/api/status").json()==[]
    assert client.post(f"/api/services/{sid}/rotate").status_code==200
    assert client.post("/api/ingest",headers={"authorization":"Bearer "+service["api_key"]},json={"level":"INFO","message":"test"}).status_code==401
    from datetime import datetime,timezone,timedelta
    now=datetime.now(timezone.utc)
    assert client.post("/api/operations/shifts",json={"user_id":uid,"starts":(now-timedelta(hours=1)).isoformat(),"ends":(now+timedelta(hours=2)).isoformat()}).status_code==200
    iid=client.post(f"/api/simulate/{sid}?scenario=failure").json()["incident_id"]
    path=f"/api/incidents/{iid}"
    assert client.get(path+"/context").json()["releases"][0]["revision"]=="release-1"
    assert client.get(path).json()["releases"][0]["revision"]=="release-1"
    assert client.get("/api/pulse").json()["activity"][0]["incident_id"]==iid
    assert client.get(path+"/export").status_code==200
    second=client.post("/api/services",json={"name":"inventory"}).json()["id"]
    assert client.patch(f"/api/operations/services/{second}",json={"upstream":sid}).status_code==200
    second_id=client.post(f"/api/simulate/{second}?scenario=failure").json()["incident_id"]
    assert client.get(path+"/context").json()["related"][0]["id"]==second_id
    with database() as conn:
        conn.execute("UPDATE incidents SET created_at=created_at-interval '5 minutes',status='resolved',cause='Test outage' WHERE id=%s",(second_id,))
        conn.execute("DELETE FROM jobs WHERE incident_id=%s",(second_id,))
    assert client.get(path+"/context").json()["similar"]
    with monkeypatch.context() as chat:
        chat.setattr(ai,"provider_enabled",lambda: True)
        chat.setattr(ai,"retrieve",lambda *args: [])
        sent=[]
        chat.setattr(ai.config,"NAVIGATOR_ENABLED",True)
        chat.setattr(ai,"_expires",0)
        chat.setattr(ai,"_catalog",())
        def catalog(*args,**kwargs):
            return ai.httpx.Response(200,request=ai.httpx.Request("GET","https://example.org/models"),json={"data":[
                {"id":"alternative","mode":"completion"},{"id":"embedding","mode":"embedding"},
                {"id":ai.config.AI_MODEL,"mode":"completion"}]})
        chat.setattr(ai.httpx,"get",catalog)
        choices=client.get("/api/copilot/models").json()
        assert set(choices["models"])=={"alternative",ai.config.AI_MODEL}
        def fake_model(endpoint,payload):
            sent.append(payload["model"])
            import json
            prompt=json.loads(payload["messages"][1]["content"])
            assert "secret123" not in str(prompt)
            assert prompt["context"]["releases"][0]["revision"]=="release-1"
            report={"summary":"Check database availability","hypotheses":[],"steps":[],"missing":"metrics"}
            return {"choices":[{"message":{"content":json.dumps(report)}}]}
        chat.setattr(ai,"provider_post",fake_model)
        assert client.post(path+"/ask",json={"text":"password=secret123 what failed?"}).json()["answer"]=="Check database availability"
        assert client.post(path+"/ask",json={"text":"why?","model":"alternative"}).json()["model"]=="alternative"
        assert client.post(path+"/ask",json={"text":"why?","model":"embedding"}).status_code==422
        assert sent==[ai.config.AI_MODEL,"alternative"]
    assert responder.post(path+"/remedies",json={"text":"Rotate after leak"}).status_code==200
    rid=client.get(path+"/context").json()["actions"][0]["id"]
    assert client.post(path+f"/remedies/{rid}?approve=true").json()["api_key"]
    assert client.post(path+f"/remedies/{rid}?approve=true").status_code==409
    with database() as conn:
        conn.execute("UPDATE incidents SET deadline=now()-interval '1 minute' WHERE id=%s",(iid,))
    monkeypatch.setenv("SMTP_HOST","test.invalid")
    monkeypatch.setenv("SLACK_WEBHOOK_URL","https://test.invalid")
    delivered=[]
    monkeypatch.setattr(maintenance,"send_email",lambda *args:delivered.append("email"))
    import httpx
    def slack(*args,**kwargs):
        delivered.append("slack")
        return httpx.Response(200,request=httpx.Request("POST","https://test.invalid"))
    monkeypatch.setattr(maintenance.httpx,"post",slack)
    maintenance.check_sla()
    maintenance.check_sla()
    for _ in range(7):
        maintenance.deliver()
    assert delivered.count("email")==3 and delivered.count("slack")==3
    assert client.get(path+"/context").json()["breached"]
    assert client.get(path).json()["assignee_id"]==uid
    assert client.get("/api/audit").json()
    assert client.get("/api/operations").status_code==200
    with database() as conn:
        conn.execute("DELETE FROM jobs WHERE incident_id=%s",(iid,))
        conn.execute("UPDATE incidents SET status='closed' WHERE id=%s",(iid,))
    with database() as conn:
        conn.execute("""INSERT INTO logs(organization_id,service_id,level,message,response_time_ms)
            SELECT organization_id,id,'INFO','synthetic',n FROM services CROSS JOIN generate_series(1,110) n WHERE id=%s""",(sid,))
        conn.execute("""INSERT INTO logs(organization_id,service_id,level,message,response_time_ms)
            SELECT organization_id,id,'INFO','synthetic',50000 FROM services WHERE id=%s""",(sid,))
        conn.execute("UPDATE logs SET created_at=now()-interval '10 days' WHERE service_id=%s AND response_time_ms=2",(sid,))
    maintenance.detect_anomalies()
    maintenance.clean()
    assert client.get("/api/operations").json()["anomalies"]
    with database() as conn:
        assert not conn.execute("SELECT 1 FROM logs WHERE service_id=%s AND response_time_ms=2",(sid,)).fetchone()
    responder.close()
    client.close()
