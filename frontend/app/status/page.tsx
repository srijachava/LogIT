"use client";
import {useEffect,useState} from "react";

export default function Status(){
  const [services,setServices]=useState<{name:string;health:string}[]>([]);
  const [updated,setUpdated]=useState("Loading status…");
  useEffect(()=>{
    async function refresh(){
      try{
        const response=await fetch("/api/status",{cache:"no-store"});
        if(!response.ok)throw new Error();
        setServices(await response.json());
        setUpdated("Updated "+new Date().toLocaleTimeString())
      }catch{setUpdated("Current status unavailable")}
    }
    refresh();
    const timer=setInterval(refresh,30000);
    return ()=>clearInterval(timer)
  },[]);
  return <main className="content public-status">
    <p className="eyebrow">LogIT</p><h1>Service status</h1>
    <p aria-live="polite">{updated}</p>
    <section className="card">
      {services.map((s,i)=><div key={i} className="service-row"><strong>{s.name}</strong><span className={"pill "+s.health}>{s.health}</span></div>)}
      {!services.length&&updated.startsWith("Updated")&&<p>No services are published yet.</p>}
    </section><a href="/">Sign in to LogIT</a>
  </main>
}
