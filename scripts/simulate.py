"""Send independent service events to the real ingestion endpoint."""
import argparse
import os
import time
import uuid
import httpx

parser=argparse.ArgumentParser()
parser.add_argument("--service",choices=["payment","order","auth"],required=True)
parser.add_argument("--scenario",choices=["failure","latency","recovery"],default="failure")
parser.add_argument("--count",type=int,default=6)
parser.add_argument("--url",default="http://127.0.0.1:8000")
args=parser.parse_args()
key=os.environ.get("INCIDENTIQ_SERVICE_KEY")
if not key:
    parser.error("Set INCIDENTIQ_SERVICE_KEY to a registered service's ingestion key.")
trace=uuid.uuid4().hex[:12]
failure={"payment":"Payment database connection timeout","order":"Order dependency unavailable","auth":"Identity provider request timed out"}
with httpx.Client(timeout=10) as client:
    for index in range(args.count):
        if args.scenario=="failure":
            event={"level":"ERROR","message":failure[args.service],"response_time_ms":1100,"status_code":503}
        elif args.scenario=="latency":
            event={"level":"WARN","message":"Request exceeded latency budget","response_time_ms":4400,"status_code":200}
        else:
            event={"level":"INFO","message":"Simulated health check successful","response_time_ms":90,"status_code":200}
        event["trace_id"]=f"{trace}-{index}"
        response=client.post(args.url+"/api/ingest",headers={"Authorization":"Bearer "+key},json=event)
        response.raise_for_status()
        print("Ingested log",response.json()["id"])
        time.sleep(.25)
