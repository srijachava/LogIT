"use client";
import {useEffect, useState} from "react";
import {Activity, Database} from "lucide-react";
import {request} from "./operations";

type Metrics = {
  total:number; seconds:number; capped:boolean; buckets:number[];
  p95:number|null; client_errors:number; server_errors:number;
  queries:number; failed:number; sql_p95:number|null;
  database:{connections:number; active:number; bytes:number; cache:number|null;
    commits:number; rollbacks:number; deadlocks:number; stats_reset:string|null};
  recent:{age:number; ms:number; status:number; method:string; route:string}[];
};
const ms = (n:number|null)=>n===null?"—":n+" ms";

export default function Runtime(){
  const [data,setData]=useState<Metrics>();
  const [updated,setUpdated]=useState("");
  const [error,setError]=useState("");
  useEffect(()=>{
    let stopped=false;
    let timer:ReturnType<typeof setTimeout>;
    async function refresh(){
      try {
        const next=await request<Metrics>("/runtime");
        if(stopped)return;
        setData(next);
        setUpdated(new Date().toLocaleTimeString());
        setError("");
      } catch {
        if(!stopped)setError("Live metrics unavailable. Retrying…");
      } finally {
        if(!stopped)timer=setTimeout(refresh,5000);
      }
    }
    refresh();
    return ()=>{stopped=true;clearTimeout(timer)};
  },[]);
  if(!data)return <div className="skeleton" role="status">{error||"Reading API and database metrics…"}</div>;
  const db=data.database;
  const peak=Math.max(1,...data.buckets);
  return <section className="runtime">
    <div className="tools"><h2>LogIT infrastructure</h2>
      <small>{error||"Updated "+updated+" · every 5 seconds"}</small>
    </div>
    <p>API process · last {data.seconds<300?data.seconds+" seconds":"5 minutes"} · includes health checks and ingestion{data.capped?" · sample limit reached":""}</p>
    <div className="duo">
      <section className="card">
        <h2><Activity size={17}/>API requests</h2>
        <div className="readings">
          <span>Requests<b>{data.total.toLocaleString()}</b></span>
          <span>95th percentile<b>{ms(data.p95)}</b></span>
          <span>4xx / 5xx<b>{data.client_errors} / {data.server_errors}</b></span>
        </div>
        <div className="series" role="img" aria-label="Request counts in ten-second intervals, oldest first">
          {data.buckets.map((n,i)=><i key={i} title={n+" requests · "+(29-i)*10+"–"+(30-i)*10+" seconds ago"}><b style={{height:n/peak*100+"%"}}/></i>)}
        </div>
        <small>5 minutes ago · 10 seconds per bar · now</small>
      </section>
      <section className="card">
        <h2><Database size={17}/>PostgreSQL</h2>
        <div className="readings">
          <span>SQL calls<b>{data.queries.toLocaleString()}</b></span>
          <span>95th percentile<b>{ms(data.sql_p95)}</b></span>
          <span>Failed calls<b>{data.failed}</b></span>
          <span>Connections<b>{db.connections}</b></span>
          <span>Active others<b>{db.active}</b></span>
          <span>Database size<b>{(db.bytes/1048576).toFixed(1)} MB</b></span>
        </div>
        <small>SQL timings include API round trips. Database totals since statistics reset</small>
        <p>{db.cache??"—"}% buffer hits · {db.commits.toLocaleString()} commits · {db.rollbacks.toLocaleString()} rollbacks · {db.deadlocks} deadlocks</p>
      </section>
    </div>
    <details className="card"><summary>Recent API requests · {data.recent.length}</summary>
      {data.recent.map((r,i)=><div className="request-line" key={i}><code>{r.method} {r.route}</code>
        <strong style={{color:r.status>=400?"#ff9898":"#77e1b5"}}>{r.status}</strong>
        <span>{ms(r.ms)}</span><small>{r.age}s ago</small></div>)}
      {!data.recent.length&&<p>Waiting for API traffic.</p>}
    </details>
  </section>
}
