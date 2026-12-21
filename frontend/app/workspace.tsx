"use client";
import {useEffect,useState,useRef} from "react";
import {Activity,ArrowRight,ShieldCheck,Radio,Sparkles,Network,Clock,ChevronRight,Play,Pause,X} from "lucide-react";
import {request,useChatModel,askCopilot} from "./operations";

type Incident={id:number;title:string;service:string;status:string;severity:string};
type Service={id:number;name:string;health:string};
type Open=(id:number)=>void;
type Sample={time:string;cpu:number|null;memory:number|null;latency:number|null;uptime:number|null;throughput:number;errors:number|null;logs:number};
type Pulse={series:Sample[];sla:number|null;insight:{summary:string;incident_id:number;mode:string}|null;
activity:{id:number;incident_id:number;kind:string;detail:string;title:string;created_at:string;name:string|null}[];
pending:{incident_id:number;name:string;reason:string;created_at:string}[];
releases:{name:string;revision:string;created_at:string}[]};
type Ops={services:{id:number;upstream:number|null}[];shifts:{id:number;starts:string;ends:string;name:string}[]};
const stamp=(t:string)=>new Date(t).toLocaleString(undefined,{month:"short",day:"numeric",hour:"numeric",minute:"2-digit"});
export function usePulse(enabled:boolean,version:unknown){
 const [data,set]=useState<{pulse:Pulse;ops:Ops}>(),[error,fail]=useState("");
 useEffect(()=>{
  if(!enabled){set(undefined);return}
  let live=true;
  const refresh=()=>Promise.all([request<Pulse>("/pulse"),request<Ops>("/operations")]).then(([pulse,ops])=>{if(live){set({pulse,ops});fail("")}}).catch(e=>{if(live)fail(e.message)});
  refresh();const interval=setInterval(refresh,30000);
  return ()=>{live=false;clearInterval(interval)}
 },[enabled,version]);
 return {data,error}
}

export {Landing} from "./landing";

export function Chart({values,times,title,unit}:{values:(number|null)[];times:string[];title:string;unit:string}){
 const [index,pick]=useState<number|null>(null);
 const max=Math.max(0.001,...values.map(v=>v??0));
 const last=values.reduce<number>((p,v,i)=>v===null?p:i,-1);
 const i=index??last;
 return <section className="card plot"><h2>{title}</h2>
 <strong>{values[i]==null?"No samples":Number(values[i]!.toFixed(4))+" "+unit}</strong>
 <small>{times[i]?stamp(times[i]):"Awaiting telemetry"}</small>
 <div className="series" onMouseLeave={()=>pick(null)}>{values.map((v,j)=><i key={j} onMouseEnter={()=>pick(j)} className={i===j?"chosen":""}><b style={{height:v===null?0:Math.max(2,v/max*100)+"%"}}/></i>)}</div>
 <input type="range" aria-label={title+" interval"} aria-valuetext={(times[i]?stamp(times[i]):"")+" "+(values[i]??"No samples")+" "+unit} min="0" max={values.length-1} value={Math.max(i,0)} onChange={e=>pick(+e.target.value)}/>
 </section>
}

export function Monitor({services,version}:{services:Service[];version:unknown}){
 const [sid,select]=useState(""),[hours,range]=useState("1"),[rows,set]=useState<Sample[]>(),[error,fail]=useState("");
 useEffect(()=>{let live=true;
 const refresh=()=>request<Pulse>("/pulse?hours="+hours+(sid?"&service_id="+sid:"")).then(r=>{if(live){set(r.series);fail("")}}).catch(e=>{if(live)fail(e.message)});
 refresh();const interval=setInterval(refresh,15000);return()=>{live=false;clearInterval(interval)}
 },[sid,hours,version]);
 return <><div className="tools"><select aria-label="Service" value={sid} onChange={e=>{set(undefined);select(e.target.value)}}><option value="">All services</option>{services.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select><select aria-label="Time range" value={hours} onChange={e=>{set(undefined);range(e.target.value)}}>{[1,6,24,168].map(h=><option key={h} value={h}>Last {h}h</option>)}</select></div>
 <p className="muted">48 intervals · HTTP 5xx errors and requests with status codes · Uptime from reported probes. Drag below a chart to inspect an interval.</p>
 {error?<p role="alert">{error}</p>:!rows?<div className="skeleton"/>:<div className="duo">{([["latency","Mean response time","ms"],["errors","Server error rate","%"],["throughput","Throughput","req/s"],["uptime","Probe uptime","%"],["cpu","CPU","%"],["memory","Memory","%"]] as const).map(([k,label,u])=><Chart key={k} values={rows.map(r=>r[k])} times={rows.map(r=>r.time)} title={label} unit={u}/>)}</div>}</>
}

export function Feed({pulse,open,limit=40}:{pulse:Pulse;open:Open;limit?:number}){
 return <div className="listiq">{pulse.activity.slice(0,limit).map(e=><button key={e.id} onClick={()=>open(e.incident_id)}><small>INC-{e.incident_id} · {e.name||"System"} · {stamp(e.created_at)}</small><strong>{e.title}</strong>{e.detail}</button>)}{!pulse.activity.length&&<p>No incident activity yet.</p>}</div>
}
export function Extra({page,data,services,incidents,open}:{page:string;data:{pulse:Pulse;ops:Ops};services:Service[];incidents:Incident[];open:Open}){
 const {pulse,ops}=data;
 const upstream=(id:number)=>services.find(s=>s.id===ops.services.find(v=>v.id===id)?.upstream);
 const shifts=ops.shifts.filter(s=>Date.parse(s.starts)<=Date.now()&&Date.parse(s.ends)>Date.now());
 if(page==="Overview")return <>
 <div className="duo"><section className="card"><h2><Clock size={16}/> On call now</h2>{shifts.map(s=><p key={s.id}>{s.name} · until {stamp(s.ends)}</p>)}{!shifts.length&&<p>No active shift</p>}<p>Resolution SLA · {pulse.sla==null?"No completed targets":pulse.sla.toFixed(1)+"% met"}</p></section>
 <section className="card"><h2><Sparkles size={17}/> Investigation insight</h2>{pulse.insight?<button className="text-link" onClick={()=>open(pulse.insight!.incident_id)}>INC-{pulse.insight.incident_id} · {pulse.insight.mode} · {pulse.insight.summary}</button>:<p>Run an investigation to see its findings here.</p>}</section></div>
 <section className="card"><h2>Live activity</h2><Feed pulse={pulse} open={open} limit={5}/></section></>
 if(page==="Deployments")return <section className="card"><h2>Release history</h2>{pulse.releases.map((r,i)=><p key={i}>{stamp(r.created_at)} · {r.name} · {r.revision}</p>)}{!pulse.releases.length&&<p>No deployments recorded.</p>}</section>
 if(page==="Approvals")return <section className="card listiq"><h2>Pending rotations</h2>{pulse.pending.map((r,i)=><button key={i} onClick={()=>open(r.incident_id)}>INC-{r.incident_id} · {r.name} · {stamp(r.created_at)}<strong>{r.reason}</strong>Review in Remediation approvals →</button>)}{!pulse.pending.length&&<p>No pending requests.</p>}</section>
 if(page==="Dependency map")return <section className="card"><h2><Network size={16}/> Service → upstream dependency</h2><p>Open incidents appear below each affected service.</p>{services.map(s=><div className="edge" key={s.id}><strong>{s.name} · {s.health}</strong><ArrowRight/><span>{upstream(s.id)?.name||"No upstream"} {upstream(s.id)?.health}</span>{incidents.filter(i=>![ "closed","resolved"].includes(i.status)&&(i.service===s.name||i.service===upstream(s.id)?.name)).map(i=><button key={i.id} className="text-link" onClick={()=>open(i.id)}>INC-{i.id} · {i.title}</button>)}</div>)}{!services.length&&<p>Register a service to start mapping dependencies.</p>}</section>
 return null
}

export function Replay({detail}:{detail:Incident & {deadline?:string;resolved_at?:string;events:{kind:string;detail:string;created_at:string}[];logs:{level:string;message:string;created_at:string}[];releases:{revision:string;created_at:string}[]}}){
 const [at,seek]=useState(0),[playing,play]=useState(false),[now,tick]=useState(Date.now());
 const frames=[...detail.events.map(e=>[e.created_at,e.kind,e.detail]),...detail.logs.map(l=>[l.created_at,l.level,l.message]),...(detail.releases||[]).map(r=>[r.created_at,"Release",r.revision])].sort((a,b)=>Date.parse(a[0])-Date.parse(b[0]));
 useEffect(()=>{const t=setInterval(()=>tick(Date.now()),1000);return()=>clearInterval(t)},[]);
 useEffect(()=>{if(!playing)return;if(at>=frames.length-1){play(false);return}const t=setTimeout(()=>seek(at+1),1800);return()=>clearTimeout(t)},[playing,at,frames.length]);
 const left=detail.deadline?Math.round((Date.parse(detail.deadline)-(detail.resolved_at?Date.parse(detail.resolved_at):now))/1000):null;
 const frame=frames[at];
 return <section className="card replay"><h2>Incident replay</h2><p>{left==null?"No target":detail.resolved_at?(left>=0?"SLA met":"SLA missed"):(left<0?"Overdue by ":"SLA remaining ")+Math.floor(Math.abs(left)/3600)+"h "+Math.floor(Math.abs(left)/60%60)+"m "+Math.abs(left)%60+"s"}</p>
 {frame&&<><div className="tools"><button className="btn" aria-label={playing?"Pause replay":"Play replay"} onClick={()=>{if(at===frames.length-1)seek(0);play(!playing)}}>{playing?<Pause size={16}/>:<Play size={16}/>}</button><input type="range" aria-label="Replay position" min={0} max={frames.length-1} value={at} onChange={e=>{play(false);seek(+e.target.value)}}/><small>{at+1}/{frames.length}</small></div>
 <p aria-live="polite">{stamp(frame[0])} · {frame[1]} · {frame[2]}</p><small>Events, nearby releases and up to 100 recent linked logs</small></>}</section>
}

export function Copilot({userId,incidents,selected,open}:{userId:number;incidents:Incident[];selected:number|null;open:Open}){
 const {model,picker}=useChatModel(userId);
 const [id,choose]=useState(selected||incidents[0]?.id),[lines,set]=useState<string[]>([]),[q,ask]=useState(""),[busy,wait]=useState(false),[error,fail]=useState("");
 return <>{picker(busy)}<label>Investigation<select disabled={busy} value={id||""} onChange={e=>{choose(+e.target.value);set([]);fail("")}}>{selected&&!incidents.some(i=>i.id===selected)&&<option value={selected}>INC-{selected}</option>}{incidents.map(i=><option value={i.id} key={i.id}>INC-{i.id} · {i.title}</option>)}</select></label>
 {!id?<p>Select an incident after one is detected.</p>:<><button className="text-link" onClick={()=>open(id)}>Review evidence and remediation <ChevronRight size={14}/></button>
 {["What changed near the failure?","Which logs support the likely cause?","What is the safest next step?"].map(t=><button className="btn" key={t} onClick={()=>ask(t)}>{t}</button>)}
 <div aria-live="polite">{lines.map((l,i)=><p key={i}><strong>{i%2?"Copilot":"You"} · </strong>{l}</p>)}</div>
 <form onSubmit={async e=>{e.preventDefault();wait(true);fail("");try{const r=await askCopilot(id,model,q,lines);set([...lines,q,r.model+" · "+r.answer+" "+r.hypotheses.map(h=>h.claim+" · Logs "+h.evidence.join(", ")).join(" ")]);ask("")}catch(e){fail((e as Error).message)}finally{wait(false)}}}>
 <textarea required minLength={2} maxLength={1200} aria-label="Question" value={q} onChange={e=>ask(e.target.value)} placeholder="Ask about this incident…"/><button disabled={busy} className="btn primary">{busy?"Investigating…":"Ask Copilot"}</button></form>{error&&<p role="alert">{error}</p>}</>}</>
}
