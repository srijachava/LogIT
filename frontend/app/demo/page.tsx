"use client";
import {useState} from "react";
import {Activity, ShieldCheck, RotateCcw} from "lucide-react";

// Deliberately independent of authenticated routes, browser storage and provider APIs.
const scenarios = [
  {name:"Checkout", title:"Payment requests timing out", code:"503", severity:"P2",
   logs:["Database pool has 20 active connections and 0 idle","15 requests waiting for a connection","Checkout failed after 2,000 ms"],
   finding:"All connections are busy. Check for slow queries or leaked connections before raising the pool limit.",
   fix:"Release stalled connections", proof:"5 checkout probes succeeded · 92 ms average"},
  {name:"Search", title:"Search latency spike", code:"504", severity:"P1",
   logs:["Search index v42 deployed","Query plan switched to a full scan","Gateway timeout after 5,000 ms"],
   finding:"The full scan began after the index change. Compare query plans with the prior release.",
   fix:"Restore the previous index", proof:"Index lookup restored · 81 ms average"},
];
export default function Demo(){
  const [index,select]=useState(0);
  const [stage,advance]=useState(0);
  const item=scenarios[index];
  const states=["Detected","Investigating","Monitoring","Resolved"];
  return <main className="content public-status">
    <div className="tools"><Activity color="#bba2ff"/><strong>LogIT</strong><a href="/">Exit demo</a>
      <button className="btn" onClick={()=>advance(0)}><RotateCcw size={15}/> Reset</button></div>
    <p className="eyebrow">RECRUITER WORKSPACE · SYNTHETIC DATA</p>
    <h1>Incident response drill</h1>
    <p className="muted">Try a recovery in this tab. All actions are simulated, and refreshing clears your changes.</p>
    <div className="tools">{scenarios.map((s,i)=><button key={s.name} aria-pressed={index===i}
      className={index===i?"btn primary":"btn"} onClick={()=>{select(i);advance(0)}}>{s.name} API</button>)}</div>
    <div className="duo">
      <section className="card"><p>{item.severity} · DEMO-00{index+1}</p><h2>{item.title}</h2>
        <strong aria-live="polite">{states[stage]}</strong>
        <p>HTTP {stage>=2?"200":item.code} · {stage>=2?"Probes passing":"Service degraded"}</p>
        {stage>0&&<><h3>Example analysis · prewritten</h3><p>{item.finding}</p></>}
        {stage>=2&&<p><ShieldCheck size={16}/> {item.proof}</p>}
        {stage<3?<button className="btn primary" onClick={()=>advance(stage+1)}>
          {["Investigate incident",item.fix,"Confirm recovery"][stage]}</button>:
        <a download="demo-report.txt" href={"data:text/plain;charset=utf-8,"+encodeURIComponent(["LogIT simulation",item.title,...item.logs,item.finding,item.fix,item.proof].join("\n"))}>Download incident report ↓</a>}
      </section>
      <section className="card"><h2>Evidence and timeline</h2>
        {item.logs.map((l,i)=><p key={l}>09:0{i} · {l}</p>)}
        {stage>0&&<p>09:03 · Investigation opened</p>}
        {stage>=2&&<p>09:04 · {item.fix}</p>}
        {stage===3&&<p>09:05 · Recovery confirmed</p>}
      </section>
    </div>
  </main>
}
