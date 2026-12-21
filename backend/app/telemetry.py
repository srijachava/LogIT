"""Bounded, process-local measurements. Never store SQL, parameters or raw URLs."""
from collections import deque
from contextvars import ContextVar
from math import ceil
from threading import Lock
from time import monotonic

from psycopg import Cursor

recording = ContextVar("recording", default=False)
lock = Lock()
requests = deque(maxlen=20000)
queries = deque(maxlen=50000)
started = monotonic()


class TimedCursor(Cursor):
    def execute(self, *args, **kwargs):
        if not recording.get():
            return super().execute(*args, **kwargs)
        begin = monotonic()
        ok = False
        try:
            result = super().execute(*args, **kwargs)
            ok = True
            return result
        finally:
            end = monotonic()
            with lock:
                queries.append((end, (end-begin)*1000, ok))


async def measure(request, call_next):
    path = request.url.path
    if not path.startswith("/api/") or path.rstrip("/") == "/api/runtime":
        return await call_next(request)
    token = recording.set(True)
    begin = monotonic()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        recording.reset(token)
        route = getattr(request.scope.get("route"), "path", "unmatched")
        end = monotonic()
        with lock:
            requests.append((end, (end-begin)*1000, status, request.method, route))


def percentile(samples):
    return round(sorted(samples)[ceil(.95*len(samples))-1], 2) if samples else None


def snapshot(conn):
    db = conn.execute("""
        SELECT numbackends AS connections, xact_commit AS commits, xact_rollback AS rollbacks,
          deadlocks, pg_database_size(datname) AS bytes, stats_reset,
          round(100.0*blks_hit/nullif(blks_hit+blks_read,0),2)::float AS cache,
          (SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()
            AND state='active' AND pid<>pg_backend_pid()) AS active
        FROM pg_stat_database WHERE datname=current_database()
    """).fetchone()
    with lock:
        now = monotonic()
        http = [r for r in requests if r[0] > now-300]
        sql = [q for q in queries if q[0] > now-300]
        capped = len(http)==requests.maxlen or len(sql)==queries.maxlen
    buckets = [0]*30
    for t, *_ in http:
        buckets[29-int((now-t)/10)] += 1
    return dict(database=db, seconds=round(min(300, now-started)), capped=capped,
                total=len(http), buckets=buckets, p95=percentile([r[1] for r in http]),
                client_errors=sum(400<=r[2]<500 for r in http),
                server_errors=sum(r[2]>=500 for r in http),
                queries=len(sql), failed=sum(not q[2] for q in sql),
                sql_p95=percentile([q[1] for q in sql]),
                recent=[dict(age=int(now-t),ms=round(ms,2),status=status,method=method,route=route)
                        for t,ms,status,method,route in reversed(http[-8:])])
