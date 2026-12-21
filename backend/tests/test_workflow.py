"""Integration test using an isolated PostgreSQL database."""
import os
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from fastapi.testclient import TestClient
import pytest

def test_incident_lifecycle(application,monkeypatch):
    from app import access
    messages=[]
    monkeypatch.setattr(access,"send_email",lambda recipient,subject,body: messages.append(body))
    client,drain=application
    assert client.get("/api/incidents").status_code==401
    response=client.post("/api/auth/login",json={"email":"admin@test.example","password":"test-password!"})
    assert response.status_code==200
    owner=response.json()
    applicant=TestClient(client.app)
    registration={"name":"Pending applicant","email":"applicant@test.example","password":"test-password!","role":"admin"}
    assert applicant.post("/api/auth/register",json=registration).json()["status"]=="pending"
    assert applicant.get("/api/auth/me").status_code==401
    credentials={"email":registration["email"],"password":registration["password"]}
    assert applicant.post("/api/auth/login",json=credentials).status_code==403
    pending=next(member for member in client.get("/api/team").json() if member["email"]==registration["email"])
    assert pending["role"]=="viewer" and not pending["approved"]
    assert client.patch(f"/api/team/{pending['id']}",json={"role":"admin"}).status_code==422
    assert client.patch(f"/api/team/{pending['id']}",json={"role":"engineer"}).json()["approved"]
    assert applicant.post("/api/auth/login",json=credentials).status_code==403
    token=messages[-1].split("#verify=")[1].strip()
    assert applicant.post("/api/auth/redeem/verify",json={"token":token}).status_code==200
    assert applicant.post("/api/auth/redeem/verify",json={"token":token}).status_code==400
    assert applicant.post("/api/auth/login",json=credentials).json()["role"]=="engineer"
    applicant.close()
    service=client.post("/api/services",json={"name":"payment-api","description":"Test service"}).json()
    key=service["api_key"]
    document=client.post("/api/documents",json={"title":"Connection runbook","body":"Database connection timeout: inspect connection pool capacity."})
    assert document.status_code==201
    payload={"level":"ERROR","message":"Database connection timeout","response_time_ms":500,"status_code":503}
    assert client.post("/api/ingest",json=payload).status_code==401
    with client.websocket_connect("/ws",headers={"origin":"http://localhost:3001"}) as socket:
        assert socket.receive_json()["type"]=="ready"
        count=200 if os.getenv("TEST_REAL_AI")!="1" else 20
        def send_event(_):
            started=time.perf_counter()
            response=client.post("/api/ingest",headers={"authorization":"Bearer "+key},json=payload)
            return response.status_code,(time.perf_counter()-started)*1000
        started=time.perf_counter()
        with ThreadPoolExecutor(max_workers=30) as executor:
            results=list(executor.map(send_event,range(count)))
        elapsed=time.perf_counter()-started
        assert all(code==201 for code,_ in results)
        latencies=sorted(latency for _,latency in results)
        print(f"{count} requests, 30 client workers: {count/elapsed:.1f} req/s, p95 {latencies[int(count*.95)-1]:.1f} ms")

        assert socket.receive_json()["type"]=="refresh"
    incidents=client.get("/api/incidents").json()
    assert len(incidents)==1
    incident=incidents[0]
    path=f"/api/incidents/{incident['id']}"
    assert incident["log_count"]==count
    drain()
    detail=client.get(path).json()
    assert detail["analysis"]["mode"]==("model" if os.getenv("TEST_REAL_AI")=="1" else "evidence-only")
    assert detail["analysis"]["report"]["hypotheses"][0]["evidence"]
    assert detail["analysis"]["report"]["documents"][0]["title"]=="Connection runbook"
    member=client.post("/api/team",json={"name":"Test viewer","email":"viewer@test.example","password":"test-password!","role":"viewer"}).json()
    viewer=TestClient(client.app)
    assert viewer.post("/api/auth/redeem/verify",json={"token":messages[-1].split("#verify=")[1].strip()}).status_code==200
    assert viewer.post("/api/auth/login",json={"email":member["email"],"password":"test-password!"}).status_code==200
    assert viewer.get(path).status_code==200
    assert viewer.patch(path,json={"revision":1,"status":"assigned"}).status_code==403
    outsider=TestClient(client.app)
    assert outsider.post("/api/auth/login",json={"email":"other@test.example","password":"test-password!"}).status_code==200
    assert outsider.get(path).status_code==404
    assert all(item["id"]!=incident["id"] for item in outsider.get("/api/incidents").json())
    assert owner["role"]=="admin"
    member_path=f"/api/team/{member['id']}"
    assert viewer.patch(member_path,json={"role":"manager"}).status_code==403
    assert outsider.patch(member_path,json={"role":"manager"}).status_code==404
    assert client.post("/api/team",json={"name":"Blocked admin","email":"blocked-admin@test.example","password":"test-password!","role":"admin"}).status_code==422
    assert client.patch(f"/api/team/{owner['id']}",json={"role":"viewer"}).status_code==409
    assert client.patch(member_path,json={"role":"manager"}).status_code==200
    assert viewer.get("/api/auth/me").json()["role"]=="manager"
    assert viewer.post("/api/team",json={"name":"Blocked member","email":"blocked@test.example","password":"test-password!","role":"viewer"}).status_code==403
    assert client.patch(member_path,json={"role":"viewer"}).status_code==200
    assert viewer.get("/api/auth/me").json()["role"]=="viewer"
    assert viewer.patch(path,json={"revision":1,"status":"assigned"}).status_code==403
    assigned=client.patch(path,json={"revision":1,"assignee_id":owner["id"]})
    assert assigned.status_code==200 and assigned.json()["status"]=="assigned"
    assert client.patch(path,json={"revision":1,"status":"investigating"}).status_code==409
    assert client.patch(path,json={"revision":2,"status":"investigating"}).status_code==200
    assert client.post(path+"/notes",json={"detail":"Observed pool saturation in the test."}).status_code==201
    assert client.patch(path,json={"revision":3,"status":"resolved"}).status_code==422
    assert client.patch(path,json={"revision":3,"status":"resolved","cause":"Simulated connection pool exhaustion"}).status_code==200
    drain()
    draft=client.get(path).json()["postmortem"]
    assert draft["status"]=="draft"
    assert draft["mode"]==("model" if os.getenv("TEST_REAL_AI")=="1" else "evidence-only")
    assert client.patch(path+"/postmortem",json={"revision":draft["revision"],"body":draft["body"],"approved":True}).status_code==200
    assert client.get("/api/documents").json()[0]["title"].startswith("Postmortem:")
    assert client.patch(path+"/postmortem",json={"revision":draft["revision"],"body":draft["body"],"approved":True}).status_code==409
    assert client.get("/api/analytics").json()["resolved"]==1
    viewer.close()
    outsider.close()
