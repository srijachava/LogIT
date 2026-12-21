"""Probe the local API every five seconds. CPU and memory describe the host."""
import fcntl
import os
from pathlib import Path
import time

import httpx
import psutil

local = Path(__file__).resolve().parents[1] / ".local"
key = (local / "backend-ingest.key").read_text().strip()
lock = (local / "backend-monitor.pid").open("a+")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    raise SystemExit("Monitor already running")
lock.truncate(0)
lock.write(str(os.getpid()))
lock.flush()
psutil.cpu_percent()
reported = False
with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=4) as client:
    while True:
        start = time.monotonic()
        try:
            check = client.get("/api/health")
            latency = round((time.monotonic() - start) * 1000)
            ok = check.is_success and check.json().get("status") == "ok"
            sample = dict(level="INFO" if ok else "ERROR",
                          message="FastAPI health probe passed" if ok else "FastAPI health probe failed",
                          status_code=check.status_code, response_time_ms=latency,
                          probe_ok=ok, cpu_percent=psutil.cpu_percent(),
                          memory_percent=psutil.virtual_memory().percent)
            response = client.post("/api/ingest", json=sample,
                                   headers={"Authorization": "Bearer " + key})
            if response.status_code == 401:
                raise SystemExit("Ingestion key rejected. Update the local key before restarting.")
            response.raise_for_status()
            if not reported:
                print("First sample accepted:", response.json()["id"], flush=True)
                reported = True
        except (httpx.HTTPError, ValueError) as error:
            print(time.ctime(), type(error).__name__, flush=True)
        time.sleep(max(0, 5 - (time.monotonic() - start)))
