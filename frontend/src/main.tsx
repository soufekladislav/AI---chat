import {useCallback,useEffect,useMemo,useRef,useState} from "react";
import {createRoot} from "react-dom/client";
import {AssistantRuntimeProvider,useExternalStoreRuntime,type AppendMessage,type ThreadMessageLike} from "@assistant-ui/react";
import {Menu,PanelLeftClose,SquarePen,Search,Trash2,Settings,User,Brain,X} from "lucide-react";
import {getConfig,makeApi,type StoredMessage,type Thread} from "./api";
import {ChatThread} from "./Thread";
import "./theme.css";
const config=getConfig();
const api=makeApi(config);
const embedded=Boolean(config.accessToken);
function toMessage(m:StoredMessage):ThreadMessageLike{
  return {id:m.id,role:m.role,content:m.content,createdAt:new Date(m.created_at),metadata:{custom:{requestState:m.request_state||null}}};
}
function App(){
  const [threads,setThreads]=useState<Thread[]>([]);
  const [id,setId]=useState<string|null>(null);
  const [messages,setMessages]=useState<ThreadMessageLike[]>([]);
  const [busy,setBusy]=useState(false);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const [filter,setFilter]=useState("");
  const [mobileOpen,setMobileOpen]=useState(false);
  const [collapsed,setCollapsed]=useState(false);
  const [status,setStatus]=useState<"checking"|"online"|"offline"|"unverified">("checking");
  const [revoked,setRevoked]=useState(false);
  const [epoch,setEpoch]=useState(0);
  const [unsent,setUnsent]=useState("");
  const active=useRef<string|null>(null);
  const locked=useRef(false);
  const pending=useRef(false);
  const refresh=useCallback(async()=>{const data=await api.list();setThreads(data.conversations);return data.conversations;},[]);
  const select=useCallback(async(next:string|null)=>{
    if(locked.current||pending.current)return;
    pending.current=true;setLoading(true);setError("");setUnsent("");
    try{
      const data=next?await api.open(next):null;
      active.current=next;setId(next);setMessages(data?data.messages.map(toMessage):[]);setEpoch(e=>e+1);setMobileOpen(false);
    }catch(e){setError(e instanceof Error?e.message:String(e));}
    finally{pending.current=false;setLoading(false);}
  },[]);
  useEffect(()=>{
    let live=true;
    refresh().then(items=>{if(live)void select(new URLSearchParams(location.search).get("new")==="1"?null:items[0]?.id||null);}).catch(e=>{if(live){setError(String(e));setLoading(false);}});
    api.status().then(s=>{if(live)setStatus(s.engine_ok?(s.authorization_verified?"online":"unverified"):"offline");}).catch(()=>{if(live)setStatus("offline");});
    if(!embedded&&"serviceWorker"in navigator) navigator.serviceWorker.register("/service-worker.js",{scope:"/"}).catch(()=>undefined);
    return()=>{live=false;};
  },[refresh,select]);
  useEffect(()=>{
    if(!embedded)return;
    const revoke=()=>{setRevoked(true);setMessages([]);setThreads([]);setUnsent("");try{for(let i=sessionStorage.length-1;i>=0;i--){const key=sessionStorage.key(i);if(key?.startsWith("fc:draft:"+config.draftNamespace+":"))sessionStorage.removeItem(key);}}catch{}};
    window.addEventListener("fc-embed-revoked",revoke);
    const interval=window.setInterval(()=>{void api.checkContext().catch(()=>{});},30000);
    return()=>{window.removeEventListener("fc-embed-revoked",revoke);window.clearInterval(interval);};
  },[]);
  useEffect(()=>{
    if(!mobileOpen)return;
    const close=(e:KeyboardEvent)=>{if(e.key==="Escape")setMobileOpen(false);};
    document.addEventListener("keydown",close);return()=>document.removeEventListener("keydown",close);
  },[mobileOpen]);
  const send=useCallback(async(message:AppendMessage)=>{
    if(locked.current||pending.current)return;
    const text=message.content.map(p=>p.type==="text"?p.text:"").join("").trim();
    if(!text)return;
    if(text.length>12000){setError("Zpráva je příliš dlouhá.");setUnsent(text);return;}
    locked.current=true;setBusy(true);setError("");setUnsent("");
    let threadId=active.current;
    try{
      if(!threadId){const created=await api.create();threadId=created.id;active.current=threadId;setId(threadId);try{sessionStorage.setItem('fc:draft:'+config.draftNamespace+':'+threadId,sessionStorage.getItem('fc:draft:'+config.draftNamespace+':new')||text);sessionStorage.removeItem('fc:draft:'+config.draftNamespace+':new');}catch{}}
      const uid=crypto.randomUUID();
      setMessages(prev=>[...prev,{id:uid,role:"user",content:text}]);
      const result=await api.send(threadId,text,uid);
      try{const key="fc:draft:"+config.draftNamespace+":"+threadId;if(sessionStorage.getItem(key)?.trim()===text)sessionStorage.removeItem(key);}catch{}
      setMessages(prev=>[...prev,{id:crypto.randomUUID(),role:"assistant",content:result.reply}]);
      // Canonical server data replaces temporary display messages; never resend automatically.
      try{const detail=await api.open(threadId);setMessages(detail.messages.map(toMessage));}catch{setError("Odpověď dorazila, ale historii se nepodařilo obnovit. Obnov stránku.");}
    }catch(e){
      setUnsent(text);
      setError((e instanceof Error?e.message:String(e))+" Zkontroluj historii před případným opakováním; požadavek mohl být zpracován.");
      if(threadId){try{const detail=await api.open(threadId);setMessages(detail.messages.map(toMessage));}catch{/* preserve displayed content */}}
    }finally{
      try{await refresh();}catch{/* list can be refreshed manually */}
      locked.current=false;setBusy(false);
    }
  },[refresh]);
  const remove=useCallback(async()=>{
    const current=active.current;
    if(!current||locked.current||pending.current||!confirm("Smazat tuto konverzaci včetně všech zpráv?"))return;
    pending.current=true;setLoading(true);
    try{await api.remove(current);try{sessionStorage.removeItem('fc:draft:'+config.draftNamespace+':'+current);}catch{}active.current=null;setId(null);setMessages([]);setEpoch(e=>e+1);setError("");setUnsent("");await refresh();}
    catch(e){setError(String(e));}
    finally{pending.current=false;setLoading(false);}
  },[refresh]);
  const shown=useMemo(()=>threads.filter(t=>t.title.toLocaleLowerCase("cs").includes(filter.toLocaleLowerCase("cs"))),[threads,filter]);
  if(revoked)return <main className="fc-revoked" role="alert">Relace vypršela nebo se změnila oprávnění. Zavři a znovu otevři Fresh Chat v aplikaci.</main>;
  return <div className={"fc-shell"+(collapsed?" fc-collapsed":"")+(embedded?" fc-embedded fc-"+config.mode:"")}>
    {mobileOpen&&<button type="button" className="fc-overlay" aria-label="Zavřít historii" onClick={()=>setMobileOpen(false)}/>}
    <aside className={"fc-sidebar"+(mobileOpen?" fc-mobile-open":"")} aria-label="Historie konverzací">
      <div className="fc-brand"><img src="/static/fresh-crackers.svg" alt="" width={28} height={28}/><strong>{embedded?config.persona.assistant_name.toUpperCase():"FRESH CHAT"}</strong><button className="fc-icon fc-desktop" aria-label="Sbalit historii" onClick={()=>setCollapsed(true)}><PanelLeftClose size={20}/></button><button className="fc-icon fc-mobile" aria-label="Zavřít historii" onClick={()=>setMobileOpen(false)}><X size={20}/></button></div>
      <button className="fc-nav" disabled={busy||loading} onClick={()=>void select(null)}><SquarePen size={19}/> Nový chat</button>
      <label className="fc-search"><Search size={17}/><input aria-label="Hledat konverzace" placeholder="Hledat v načtené historii" value={filter} onChange={e=>setFilter(e.target.value)}/></label>
      <div className="fc-history"><small>Konverzace</small>{shown.map(t=><button type="button" key={t.id} title={t.title} aria-current={id===t.id?"page":undefined} className={"fc-history-item"+(id===t.id?" fc-active":"")} disabled={busy||loading} onClick={()=>void select(t.id)}>{t.title||"Nový chat"}</button>)}{!shown.length&&<p>Žádné konverzace.</p>}</div>
      {!embedded&&<nav className="fc-account"><a href="/account/personality"><Settings size={17}/> Osobnost</a><a href="/account/memory"><Brain size={17}/> Paměť</a><a href="/account/profile"><User size={17}/> {config.displayName}</a></nav>}
    </aside>
    <main className="fc-main">
      <header className="fc-header">
        <button type="button" className="fc-icon fc-menu" aria-label="Otevřít historii" onClick={()=>{setCollapsed(false);setMobileOpen(true);}}><Menu size={23}/></button>
        <span className="fc-heading">{config.persona.assistant_name}</span>
        <span className="fc-status"><i data-status={status}/>{status==="online"?"Engine připojen":status==="unverified"?"Klíč neověřen":status==="offline"?"Engine nedostupný":"Kontrola Engine"}</span>
        <button className="fc-icon" aria-label="Smazat konverzaci" title="Smazat konverzaci" disabled={!id||busy||loading} onClick={()=>void remove()}><Trash2 size={18}/></button>
      </header>
      {embedded&&config.context&&<div className="fc-context">{[config.context.organization_label,config.context.project_label,config.context.module_label].filter(Boolean).join(" · ")||"Pracovní kontext aplikace"}</div>}
      {loading?<div className="fc-loading" role="status">Načítám konverzaci…</div>:null}
      <RuntimeThread key={epoch} messages={messages} busy={busy} loading={loading} send={send} error={error} draftKey={config.draftNamespace+":"+(id||"new")}/>
      {unsent&&<section className="fc-recovery" role="status"><strong>Text posledního požadavku</strong><textarea readOnly value={unsent} aria-label="Text posledního požadavku"/><button type="button" onClick={()=>setUnsent("")}>Skrýt</button></section>}
    </main>
  </div>;
}
function RuntimeThread({messages,busy,loading,send,error,draftKey}:{messages:ThreadMessageLike[];busy:boolean;loading:boolean;send:(message:AppendMessage)=>Promise<void>;error:string;draftKey:string}){
  const runtime=useExternalStoreRuntime({messages,convertMessage:(message:ThreadMessageLike)=>message,isRunning:busy,isDisabled:loading,onNew:send});
  return <AssistantRuntimeProvider runtime={runtime}><ChatThread persona={config.persona} busy={busy} error={error} draftKey={draftKey}/></AssistantRuntimeProvider>;
}
createRoot(document.getElementById("fresh-chat-root")!).render(<App/>);
