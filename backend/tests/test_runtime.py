from fastapi.testclient import TestClient


def test_live_metrics(application):
    client = TestClient(application[0].app)
    assert client.get("/api/runtime").status_code == 401
    for email, expected in [("other@test.example",403),("admin@test.example",200)]:
        assert client.post("/api/auth/login",json={"email":email,"password":"test-password!"}).status_code==200
        assert client.get("/api/runtime").status_code==expected
    before = client.get("/api/runtime").json()
    assert client.get("/api/incidents/99999999?secret=private").status_code==404
    assert client.get("/api/health").is_success
    data = client.get("/api/runtime").json()
    assert data["total"]==before["total"]+2==sum(data["buckets"])
    assert data["client_errors"]==before["client_errors"]+1
    assert data["queries"]>before["queries"] and data["sql_p95"] is not None
    assert data["database"]["connections"]>0 and data["database"]["bytes"]>0
    assert "private" not in str(data) and "99999999" not in str(data)
    assert data["recent"][1]["route"]=="/api/incidents/{incident_id}"
