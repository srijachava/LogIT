"""Optional local model evaluation on synthetic failures with known symptoms."""
import os
import time
import pytest

@pytest.mark.skipif(os.getenv("TEST_REAL_AI")!="1",reason="Requires a configured local or hosted model.")
def test_ai_synthetic_cases(application):
    # The integration fixture creates its own temporary organization/database.
    from app.ai import investigate
    from app.db import database
    with database() as conn:
        org=conn.execute("SELECT id FROM organizations WHERE name='AI evaluation'").fetchone()
    cases=[
        ("payment-api", "Database pool exhausted; active connections reached configured limit", ("pool","connection")),
        ("auth-api", "JWT verification failed: token expired at gateway", ("expired","expir")),
        ("order-api", "Upstream inventory hostname could not resolve: DNS lookup failed", ("dns","resol")),
    ]
    matched=0
    for index,(service,message,expected) in enumerate(cases):
        log_id=10000+index
        started=time.perf_counter()
        mode,report=investigate({"organization_id":org["id"],"title":service+" failure"},[
            {"id":log_id,"message":message,"level":"ERROR","service":service}
        ])
        hypotheses=report["hypotheses"]
        text=" ".join(item["claim"] for item in hypotheses).lower()
        match=any(word in text for word in expected)
        matched+=int(match)
        assert mode=="model"
        assert hypotheses and all(item["evidence"]==[log_id] for item in hypotheses)
        print(f"{service}: symptom keyword match={match}; citation valid; {(time.perf_counter()-started):.2f} s")
    print(f"Symptom keyword matches: {matched}/{len(cases)}. This small synthetic set is not a general accuracy estimate.")
