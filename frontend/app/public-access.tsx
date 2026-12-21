"use client";
import {useState,type FormEvent} from "react";
import {request} from "./operations";
import {Activity,ArrowLeft,ArrowRight,Eye,EyeOff,ShieldCheck} from "lucide-react";
import {Waves} from "./landing";
import type {ReactNode} from "react";

export function AccessFrame({home,children}:{home?:()=>void;children:ReactNode}){
  return <main className="access-screen">
    <Waves/>
    <div className="access-box">
      <div className="brand"><Activity size={34}/>Log<span>IT</span></div>
      <section className="login-form">{children}</section>
      {home&&<button className="text-link" onClick={home}><ArrowLeft size={15}/>Back to home</button>}
    </div>
  </main>
}

export function PublicAccess({signin,home,done}:{signin:boolean;home:()=>void;done:()=>void}){
  const [visible,reveal]=useState(false);
  const [mode,setMode]=useState(signin?"login":"register");
  const [busy,setBusy]=useState(false),[error,setError]=useState(""),[secret,save]=useState("");
  function change(next:string){reveal(false);setError("");setMode(next);save("")}
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const values=Object.fromEntries(new FormData(event.currentTarget)) as Record<string,string>;
    setBusy(true);setError("");
    try{
      const result=await request<{recovery?:string}>("/auth/"+mode,"POST",mode==="recover"?values:
        {email:values.username,name:values.username,password:values.password,code:values.code||undefined});
      if(result.recovery)save(result.recovery);
      else done();
    }catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  return <AccessFrame home={secret?undefined:home}>
      {secret?<><h1>Save your recovery code</h1>
        <p>This code is shown once. Store it in your password manager. It replaces any earlier code and resets your password, not your authenticator.</p>
        <code className="key" style={{overflowWrap:"anywhere"}}>{secret}</code>
        <button className="btn primary" onClick={()=>change("login")}>I saved it · Sign in</button></>:
      <><h1>{mode==="login"?"Welcome back":mode==="recover"?"Reset password":"Create your account"}</h1>
      <p className="muted">{mode==="login"?"Sign in to your LogIT workspace.":mode==="recover"?"Use your saved recovery code to set a new password.":"Start with a sample incident. No email required."}</p>
      <form key={mode} onSubmit={submit}>
        <label>Username<input required name="username" autoComplete="username" minLength={4} maxLength={32} pattern="[a-zA-Z0-9][a-zA-Z0-9_\-]{3,31}" placeholder={mode==="register"?"4–32 letters, digits, _ or -":"Enter your username"} autoCapitalize="none" spellCheck={false}/></label>
        {mode==="recover"&&<label>Recovery code<input name="recovery" type="password" required autoComplete="off"/></label>}
        <div className="access-password"><label htmlFor="access-password">{mode==="recover"?"New password":"Password"}</label><input id="access-password" type={visible?"text":"password"} name="password" required minLength={8} maxLength={128} placeholder={mode==="login"?"Enter your password":"At least 8 characters"} autoComplete={mode==="login"?"current-password":"new-password"}/><button type="button" aria-label={visible?"Hide password":"Show password"} onClick={()=>reveal(!visible)}>{visible?<EyeOff size={18}/>:<Eye size={18}/>}</button></div>
        {mode==="login"&&<details><summary>Use authenticator code (if enabled)</summary><label>Six-digit code<input name="code" inputMode="numeric" pattern="[0-9]{6}" autoComplete="one-time-code"/></label></details>}
        <button disabled={busy} className="btn primary">{busy?"Working…":mode==="login"?"Sign in":mode==="recover"?"Reset password":"Create account"}<ArrowRight size={17}/></button>
      </form>
      {error&&<p role="alert" className="error">{error}</p>}
      {mode==="register"&&<p className="access-policy"><ShieldCheck size={17}/>Use sample data only. Workspace data is stored on Oracle Cloud and backed up by the operator. Never submit secrets or personal records.</p>}
      <div className="access-links"><button className="text-link" disabled={busy} onClick={()=>change(mode==="login"?"register":"login")}>{mode==="login"?"Create an account":"Back to sign in"}</button>
      {mode==="login"&&<button className="text-link" disabled={busy} onClick={()=>change("recover")}>Use a recovery code</button>}</div></>}
  </AccessFrame>
}
