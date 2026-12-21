from celery import Celery
from celery.signals import worker_init
from psycopg.types.json import Jsonb
from .config import REDIS_URL
from .db import initialize,database,event,change
from .detection import scan_heartbeats
from .ai import investigate,postmortem,DailyLimit

celery = Celery("incidentiq",broker=REDIS_URL)
celery.conf.update(task_ignore_result=True, task_acks_late=True, broker_connection_retry_on_startup=True,
    beat_schedule={"drain-postgres-jobs":{"task":"app.worker.drain","schedule":2.0},"heartbeat-check":{"task":"app.worker.heartbeats","schedule":15.0}})

@worker_init.connect
def init_worker(**kwargs):
    initialize()

def claim():
    with database() as conn:
        return conn.execute("""WITH next AS (
            SELECT id FROM jobs WHERE (status='queued' OR (status='running' AND lease_until<now())) AND attempts<3
            ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED
        ) UPDATE jobs SET status='running',attempts=attempts+1,lease_until=now()+interval '5 minutes'
        FROM next WHERE jobs.id=next.id RETURNING jobs.*""").fetchone()

@celery.task(name="app.worker.drain")
def drain():
    with database() as conn:
        conn.execute("UPDATE jobs SET status='failed',error='Worker lease expired after three attempts' WHERE status='running' AND lease_until<now() AND attempts>=3")
    job=claim()
    if not job:
        return
    try:
        with database() as conn:
            incident=conn.execute("SELECT * FROM incidents WHERE id=%s",(job["incident_id"],)).fetchone()
            events=conn.execute("SELECT * FROM incident_events WHERE incident_id=%s ORDER BY id",(incident["id"],)).fetchall()
            logs=conn.execute("""SELECT DISTINCT l.id,l.message,l.level,l.trace_id,l.created_at,s.name AS service
                FROM logs l JOIN services s ON s.id=l.service_id
                WHERE l.organization_id=%s AND (l.id IN (SELECT log_id FROM incident_logs WHERE incident_id=%s)
                OR l.trace_id IN (SELECT t.trace_id FROM incident_logs il JOIN logs t ON t.id=il.log_id WHERE il.incident_id=%s AND t.trace_id IS NOT NULL))
                ORDER BY l.created_at DESC,l.id DESC LIMIT 30""",(incident["organization_id"],incident["id"],incident["id"])).fetchall()
        mode,result=investigate(incident,logs) if job["kind"]=="investigate" else postmortem(incident,events)
        with database() as conn:
            locked=conn.execute("SELECT * FROM jobs WHERE id=%s FOR UPDATE",(job["id"],)).fetchone()
            if locked["status"]!="running" or locked["attempts"]!=job["attempts"]:
                return
            if job["kind"]=="investigate":
                item=conn.execute("INSERT INTO investigations(incident_id,mode,report) VALUES (%s,%s,%s) RETURNING id",
                                  (incident["id"],mode,Jsonb(result))).fetchone()
                result_id=item["id"]
            else:
                conn.execute("""INSERT INTO postmortems(incident_id,mode,body) VALUES (%s,%s,%s)
                    ON CONFLICT(incident_id) DO NOTHING""",(incident["id"],mode,result))
                result_id=incident["id"]
            conn.execute("UPDATE jobs SET status='done',result_id=%s,lease_until=NULL,error=NULL WHERE id=%s",(result_id,job["id"]))
            event(conn,incident["id"],None,job["kind"]+"-ready","Investigation report ready" if job["kind"]=="investigate" else "Postmortem draft ready")
            change(conn,incident["organization_id"],"incident")
    except Exception as error:
        with database() as conn:
            conn.execute("UPDATE jobs SET status=%s,error=%s,lease_until=NULL WHERE id=%s AND attempts=%s",
                         ("failed" if isinstance(error,DailyLimit) or job["attempts"]>=3 else "queued",type(error).__name__,job["id"],job["attempts"]))
            owned=conn.execute("SELECT organization_id FROM incidents WHERE id=%s",(job["incident_id"],)).fetchone()
            change(conn,owned["organization_id"],"incident")

@celery.task(name="app.worker.heartbeats")
def heartbeats():
    with database() as conn:
        scan_heartbeats(conn)

from . import maintenance

celery.conf.beat_schedule.update({
    "sla": {"task":"app.worker.sla","schedule":15.0},
    "alerts": {"task":"app.worker.alerts","schedule":5.0},
    "retention": {"task":"app.worker.retention","schedule":3600.0},
    "anomalies": {"task":"app.worker.anomalies","schedule":60.0},
})

@celery.task
def sla():
    maintenance.check_sla()

@celery.task
def alerts():
    maintenance.deliver()

@celery.task
def retention():
    maintenance.clean()

@celery.task
def anomalies():
    maintenance.detect_anomalies()

import os
if os.getenv("BACKUPS_ENABLED")=="true":
    celery.conf.beat_schedule["daily-recovery-test"]={"task":"app.worker.daily_backup","schedule":86400.0}

@celery.task
def daily_backup():
    from .backup import backup
    backup()
