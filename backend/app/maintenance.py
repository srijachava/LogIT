from .alerts import notify
import os
import httpx
from sklearn.ensemble import IsolationForest
from .access import send_email, origin
from .db import database, event, change


def check_sla():
    with database() as conn:
        rows=conn.execute("""SELECT i.*,now()>=deadline AS late, now()>=(created_at+(deadline-created_at)/2) AS halfway
            FROM incidents i WHERE status NOT IN ('resolved','closed') AND deadline IS NOT NULL
            AND breached_at IS NULL FOR UPDATE SKIP LOCKED""").fetchall()
        for item in rows:
            iid=item["id"]
            org=item["organization_id"]
            notify(conn,iid,"Detected")
            if item["halfway"] and not item["escalated_at"]:
                responder=conn.execute("""SELECT u.id,u.name FROM users u WHERE u.organization_id=%s AND u.approved
                    AND (u.email_verified OR u.handle IS NOT NULL) AND NOT u.suspended AND u.role<>'viewer'
                    AND (u.role IN ('manager','admin') OR EXISTS(SELECT 1 FROM shifts WHERE user_id=u.id AND now() BETWEEN starts AND ends))
                    ORDER BY EXISTS(SELECT 1 FROM shifts WHERE user_id=u.id AND now() BETWEEN starts AND ends) DESC,
                    (role='manager') DESC,u.id LIMIT 1""",(org,)).fetchone()
                if responder:
                    conn.execute("""UPDATE incidents SET escalated_at=now(),assignee_id=%s,revision=revision+1,
                        status=CASE WHEN status='detected' THEN 'assigned' ELSE status END,
                        acknowledged_at=coalesce(acknowledged_at,now()),updated_at=now() WHERE id=%s""",(responder["id"],iid))
                    event(conn,iid,None,"escalation","Escalated to "+responder["name"])
                    notify(conn,iid,"Escalated")
                    change(conn,org,"incident")
            if item["late"]:
                conn.execute("UPDATE incidents SET breached_at=now() WHERE id=%s",(iid,))
                event(conn,iid,None,"breach","Resolution SLA breached")
                notify(conn,iid,"SLA breached")
                change(conn,org,"incident")


def deliver():
    with database() as conn:
        alert=conn.execute("""SELECT a.*,i.organization_id,i.assignee_id FROM alerts a JOIN incidents i ON i.id=a.incident_id
            WHERE a.sent_at IS NULL AND a.attempts<5 AND next_try<=now() ORDER BY a.id LIMIT 1 FOR UPDATE OF a SKIP LOCKED""").fetchone()
        if not alert:
            return
        message=f"LogIT INC-{alert['incident_id']} · {alert['kind']} · {origin}/"
        try:
            if alert["channel"]=="slack":
                httpx.post(os.environ["SLACK_WEBHOOK_URL"],json={"text":message},timeout=8).raise_for_status()
            else:
                recipient=conn.execute("""SELECT email FROM users WHERE organization_id=%s AND approved
                    AND email_verified AND NOT suspended AND (id=%s OR role IN ('admin','manager'))
                    ORDER BY (id=%s) DESC NULLS LAST,id LIMIT 1""",
                    (alert["organization_id"],alert["assignee_id"],alert["assignee_id"])).fetchone()
                send_email(recipient["email"],"LogIT "+alert["kind"],message)
        except Exception:
            conn.execute("UPDATE alerts SET attempts=attempts+1,next_try=now()+interval '1 minute' WHERE id=%s",(alert["id"],))
        else:
            conn.execute("UPDATE alerts SET sent_at=now(),attempts=attempts+1 WHERE id=%s",(alert["id"],))


def clean():
    with database() as conn:
        conn.execute("DELETE FROM auth_limits WHERE starts<now()-interval '1 day'")
        conn.execute("DELETE FROM auth_links WHERE expires<now()")
        conn.execute("DELETE FROM sessions WHERE expires_at<now()")
        conn.execute("DELETE FROM changes WHERE created_at<now()-interval '7 days'")
        conn.execute("""DELETE FROM logs l USING organizations o WHERE l.organization_id=o.id
            AND o.retention_days IS NOT NULL AND l.created_at<now()-make_interval(days=>o.retention_days)
            AND NOT EXISTS(SELECT 1 FROM incident_logs WHERE log_id=l.id)
            AND NOT EXISTS(SELECT 1 FROM incidents WHERE first_log_id=l.id)""")


def detect_anomalies():
    with database() as conn:
        ids=conn.execute("SELECT id FROM services WHERE last_seen>now()-interval '10 minutes'").fetchall()
    for service in ids:
        with database() as conn:
            rows=conn.execute("""SELECT id,response_time_ms FROM logs WHERE service_id=%s AND response_time_ms IS NOT NULL
                ORDER BY id DESC LIMIT 520""",(service["id"],)).fetchall()
        if len(rows)<60:
            continue
        samples=[[r["response_time_ms"]] for r in rows]
        model=IsolationForest(n_estimators=64,random_state=42,contamination=0.03).fit(samples[20:])
        baseline=sorted(x[0] for x in samples[20:])
        with database() as conn:
            for row,score in zip(rows[:20],model.decision_function(samples[:20])):
                # Isolation trees saturate outside their training range. Preserve extreme tail events.
                p95=baseline[int(len(baseline)*0.95)]
                latency=row["response_time_ms"]
                excess=(latency-3*p95)/max(1,latency)
                if latency>p95 and (score<0 or excess>0):
                    conn.execute("INSERT INTO anomalies(log_id,score) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                                 (row["id"],max(-float(score),excess)))
