"use client";
import {useState} from "react";
import {Activity,ArrowRight,ArrowUpRight,ChartNoAxesCombined,ChevronDown,Clock3,TriangleAlert,Menu,Play,Radio,ShieldCheck,Sparkles,X,Layers} from "lucide-react";
import "./landing.css";

const metrics=[
 {label:"Latency",value:"842 ms",icon:Clock3,insight:"Latency rose after release v2.4. Check database connection times."},
 {label:"Error rate",value:"4.8%",icon:TriangleAlert,insight:"Most 503 errors came from checkout requests waiting for a connection."},
 {label:"Throughput",value:"186 req/s",icon:ChartNoAxesCombined,insight:"Throughput fell as checkout errors rose. Compare successful requests with retries."}
];
const steps=[
 [Radio,"Detect","Catch failed health checks, error spikes and unusually slow requests."],
 [Sparkles,"Investigate","Ask Copilot which logs, deployments and related incidents could explain a failure."],
 [ShieldCheck,"Resolve","Assign responders, approve a fix and capture what happened in a postmortem."]
] as const;

export function Waves(){
 return <svg className="lit-waves" viewBox="0 0 1440 580" preserveAspectRatio="none" aria-hidden="true">
 <defs><linearGradient id="ribbon"><stop stopColor="#8564ff"/><stop offset=".16" stopColor="#b498ff"/><stop offset=".4" stopColor="#733bff" stopOpacity=".04"/><stop offset=".6" stopColor="#844bff" stopOpacity=".06"/><stop offset=".86" stopColor="#be9cff"/><stop offset="1" stopColor="#6037ff"/></linearGradient></defs>
 {[0,1].map(k=><g key={k} fill="none" stroke="url(#ribbon)" strokeWidth={k?1:1.3}>
 {Array.from({length:42},(_,i)=>{
 const a=i*3.6;
 return <path key={i} opacity={k?.24:.52} d={k?
 `M-10 ${410-a} C230 ${570-a*2} 240 ${240+a} 720 490 S1200 ${80+a*2} 1450 ${410-a}`:
 `M-10 ${220+a} C220 ${190+a*2.3} 255 ${549-a} 720 472 S1210 ${500-a*2.5} 1450 ${198+a}`}/>
 })}</g>)}
 </svg>
}

function Preview(){
 const [tab,pick]=useState(0);
 const d=Array.from({length:136},(_,i)=>{
 const peak=i>68&&i<116? (tab===2?-45:46)+22*Math.sin(i*1.4+tab):0;
 return [i*4,(tab===2?42:100)-peak-6*Math.sin(i*1.76+tab)-8*Math.cos(i*.42)-Math.abs(8*Math.sin(i*8.3))].join(",")
 }).join(" ");
 return <section id="preview" aria-label="Interactive dashboard example" className="lit-panel">
 <div className="lit-bar"><Layers size={18}/>Incident overview<span className="lit-slash">/</span><span>Checkout API</span><small>Sample data</small></div>
 <div className="lit-grid"><div className="lit-graph">
 <div className="lit-metrics">{metrics.map(({label,value,icon:Icon},i)=><button key={label} aria-pressed={tab===i} onClick={()=>pick(i)}><span><Icon size={15}/>{label}</span><strong>{value}</strong></button>)}</div>
 <svg key={tab} viewBox="0 0 540 135" role="img" aria-label={metrics[tab].label+" changed after the 14:30 deployment"}>
 <defs><linearGradient id="lit-fill" x2="0" y2="1"><stop stopColor="#976aff" stopOpacity=".52"/><stop offset="1" stopColor="#8956ff" stopOpacity="0"/></linearGradient></defs>
 {[20,52,84,116].map(y=><path key={y} d={"M0 "+y+"h540"} stroke="#ffffff20" strokeDasharray="3 5"/>)}
 <polygon points={"0,135 "+d+" 540,135"} fill="url(#lit-fill)"/><polyline pathLength="1" points={d} stroke="#ba9aff" strokeWidth="2" fill="none"/>
 <path d="M270 0v135" stroke="#ffb688" strokeDasharray="4 4"/></svg>
 <div className="lit-times">14:00<span>14:30 · Deployment</span>15:00</div></div>
 <div className="lit-events"><h2>Incident timeline</h2>
 {["Release v2.4 deployed","Checkout errors detected","On-call engineer notified"].map((line,i)=><div className="lit-event" key={line}><i/>{line}<time>14:3{[0,2,3][i]}</time></div>)}
 <div className="lit-note" aria-live="polite"><b><Sparkles size={16}/>AI Copilot</b>{metrics[tab].insight}</div></div></div>
 </section>
}
export function Landing({enter}:{enter:(login:boolean)=>void}){
 const [open,toggle]=useState(false);
 return <main className="lit" id="top">
 <header><div className="lit-nav">
 <a className="lit-brand" href="#top"><Activity size={34} strokeWidth={2.6}/>Log<span>IT</span></a>
 <nav id="lit-links" data-open={open} onClick={()=>toggle(false)}><a href="#preview">Overview</a><a href="#process">How it works</a><a href="/status/">Service status <ArrowUpRight size={14}/></a></nav>
 <button onClick={()=>enter(true)}>Sign in</button><button className="lit-start" onClick={()=>enter(false)}>Create account <ArrowRight size={16}/></button>
 <button className="lit-menu" aria-controls="lit-links" aria-expanded={open} aria-label="Navigation" onClick={()=>toggle(!open)}>{open?<X/>:<Menu/>}</button>
 </div></header>
 <div className="lit-stage"><Waves/>
 <section className="lit-hero">
 <a href="#process" className="lit-tag"><Sparkles size={15}/> AI-powered incident response <ChevronDown size={14}/></a>
 <h1>See the signal.<br/><span>Resolve faster.</span></h1>
 <p>Monitor your services, investigate failures with AI, and bring your team together to resolve incidents in real time.</p>
 <div className="lit-actions"><button className="lit-start" onClick={()=>enter(false)}>Get started free <ArrowRight size={18}/></button><a href="/demo/"><Play size={16} fill="currentColor"/>Try live demo</a></div>
 </section>
 <Preview/></div>
 <section id="process"><h2>From alert to resolution</h2><div>{steps.map(([Icon,name,description])=><article key={name}><Icon/><h3>{name}</h3><p>{description}</p></article>)}</div></section>
 <footer><Activity/>LogIT<a href="/status/">Service status <ArrowUpRight size={14}/></a><a href="#top">Back to top ↑</a></footer>
 </main>
}
