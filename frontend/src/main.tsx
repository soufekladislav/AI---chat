import {useCallback,useEffect,useRef,useState,type MouseEvent as ReactMouseEvent,type PointerEvent as ReactPointerEvent} from "react";
import {createRoot} from "react-dom/client";
import {AssistantRuntimeProvider,useExternalStoreRuntime,type AppendMessage,type ThreadMessageLike} from "@assistant-ui/react";
import {Menu,PanelLeftClose,SquarePen,Search,Trash2,Settings,UserRound,Wallet,LogOut,Shield,Download,X,Archive,ArchiveRestore,Pencil,MoreHorizontal,Copy,Link2,FileText,Newspaper} from "lucide-react";
import {getConfig,makeApi,type StoredMessage,type Thread,type Attachment,type Credit,type WorkProposal} from "./api";
import {ChatThread} from "./Thread";
import {normalizeChatLinks} from "./chat-links";
import "./theme.css";
const config=getConfig();
const api=makeApi(config);
const embedded=Boolean(config.accessToken)||Boolean(config.advisor);
if(config.advisor)document.documentElement.dataset.advisorTheme=(config.brand?.theme||document.documentElement.dataset.advisorTheme)==="dark"?"dark":"light";
if(config.advisor&&config.brand&&/^#[a-f0-9]{6}$/i.test(config.brand.color)){const color=config.brand.color;const rgb=[1,3,5].map(i=>parseInt(color.slice(i,i+2),16)/255).map(v=>v<=.04045?v/12.92:Math.pow((v+.055)/1.055,2.4));document.documentElement.style.setProperty("--fc-advisor-color",color);document.documentElement.style.setProperty("--fc-advisor-ink",.2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2]>.179?"#17251a":"#fff");}
const drawer=config.mode==="drawer";
const localPanel=Boolean(config.localPage);
function toMessage(m:StoredMessage):ThreadMessageLike{
  return {id:m.id,role:m.role,content:normalizeChatLinks(m.content,config.advisor?config.brand?.origin:location.origin),createdAt:new Date(m.created_at),metadata:{custom:{requestState:m.request_state||null,attachments:m.meta?.attachments||[],cards:m.meta?.cards||[]}}};
}
function Feedback(){
  const dialog=useRef<HTMLDialogElement>(null);
  const [category,setCategory]=useState("bug");
  const [message,setMessage]=useState("");
  const [result,setResult]=useState("");
  const [sending,setSending]=useState(false);
  const feedbackRequest=useRef<{value:string;id:string}|null>(null);
  async function submit(){
    if(sending||message.trim().length<5)return;
    setSending(true);setResult("");
    try{
      const value=JSON.stringify({category,message:message.trim()});
      if(!feedbackRequest.current||feedbackRequest.current.value!==value)feedbackRequest.current={value,id:crypto.randomUUID()};
      const response=await fetch("/api/feedback",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json","X-CSRF-Token":config.csrf},body:JSON.stringify({category,message,source_id:feedbackRequest.current.id})});
      const data=await response.json();if(!response.ok||!data.ok)throw Error(data.error||"Odeslání selhalo.");
      feedbackRequest.current=null;setMessage("");setResult("Děkujeme. Zpětná vazba byla uložena.");
    }catch(e){setResult(e instanceof Error?e.message:"Odeslání selhalo.");}finally{setSending(false);}
  }
  return <><button type="button" className="fc-feedback-tab" onClick={()=>dialog.current?.showModal()}>Zpětná vazba</button>
    <dialog ref={dialog} className="fc-feedback-dialog"><form onSubmit={e=>{e.preventDefault();void submit();}}>
    <div className="fc-feedback-title"><strong>Zpětná vazba</strong><button type="button" className="fc-icon" aria-label="Zavřít" onClick={()=>dialog.current?.close()}><X size={20}/></button></div>
    <p>Co nefunguje nebo co můžeme zlepšit? Zpráva jde do administrace, nikoli do AI. Historie chatu se neposílá.</p>
    <label>Typ<select value={category} onChange={e=>setCategory(e.target.value)}><option value="bug">Chyba</option><option value="idea">Nápad / zlepšení</option><option value="other">Ostatní</option></select></label>
    <label>Zpráva<textarea required minLength={5} maxLength={3000} rows={5} value={message} onChange={e=>setMessage(e.target.value)}/></label>
    <button className="fc-feedback-submit" type="submit" disabled={sending||message.trim().length<5}>{sending?"Odesílám…":"Odeslat"}</button><p role="status">{result}</p></form></dialog></>;
}
type HistoryMenu={thread:Thread;x:number;y:number;trigger:HTMLElement};
function HistoryRow({thread,selected,disabled,onSelect,onMenu}:{thread:Thread;selected:boolean;disabled:boolean;onSelect:()=>void;onMenu:(menu:HistoryMenu)=>void}){
  const timer=useRef<number|null>(null),start=useRef<{x:number;y:number}|null>(null),held=useRef(false);
  const cancel=()=>{if(timer.current!==null)window.clearTimeout(timer.current);timer.current=null;start.current=null;};
  useEffect(()=>()=>{if(timer.current!==null)window.clearTimeout(timer.current);},[]);
  const open=(x:number,y:number,trigger:HTMLElement)=>{cancel();held.current=true;onMenu({thread,x,y,trigger});};
  function context(e:ReactMouseEvent<HTMLButtonElement>){e.preventDefault();if(!disabled)open(e.clientX||e.currentTarget.getBoundingClientRect().right,e.clientY||e.currentTarget.getBoundingClientRect().bottom,e.currentTarget);}
  function down(e:ReactPointerEvent<HTMLButtonElement>){cancel();held.current=false;if(disabled||e.pointerType!=="touch")return;
    const trigger=e.currentTarget,x=e.clientX,y=e.clientY;start.current={x,y};timer.current=window.setTimeout(()=>open(x,y,trigger),550);
  }
  function move(e:ReactPointerEvent<HTMLButtonElement>){if(start.current&&Math.hypot(e.clientX-start.current.x,e.clientY-start.current.y)>10)cancel();}
  return <div className={"fc-history-row"+(selected?" fc-history-selected":"")}>
    <button type="button" className={"fc-history-item"+(selected?" fc-active":"")} title={thread.title} aria-current={selected?"page":undefined} disabled={disabled}
      onContextMenu={context} onPointerDown={down} onPointerMove={move} onPointerUp={cancel} onPointerCancel={cancel} onPointerLeave={cancel}
      onClick={e=>{if(held.current&&e.detail!==0){held.current=false;return;}held.current=false;onSelect();}}>{thread.title||"Nový chat"}</button>
    <button type="button" className="fc-history-more" disabled={disabled} aria-label={"Možnosti: "+(thread.title||"Nový chat")} aria-haspopup="menu" onClick={e=>{const r=e.currentTarget.getBoundingClientRect();open(r.right,r.bottom,e.currentTarget);}}><MoreHorizontal size={17}/></button>
  </div>;
}
function transcriptText(messages:ThreadMessageLike[],name:string){
  return messages.map(m=>{
    const content=typeof m.content==="string"?m.content:(m.content||[]).map(part=>part.type==="text"?part.text:"").join("\n");
    return (m.role==="user"?"Uživatel":name)+(m.createdAt?" · "+m.createdAt.toLocaleString("cs-CZ"):"")+"\n"+content;
  }).join("\n\n");
}
function ExportMenu({id,messages,disabled,onError}:{id:string|null;messages:ThreadMessageLike[];disabled:boolean;onError:(text:string)=>void}){
  const menu=useRef<HTMLDetailsElement>(null);
  const [notice,setNotice]=useState("");
  const [shareBusy,setShareBusy]=useState(false);
  const [manual,setManual]=useState("");
  const shareAllowed=!embedded&&!localPanel;
  const text=transcriptText(messages,config.persona.assistant_name);
  useEffect(()=>{setNotice("");setManual("");if(menu.current)menu.current.open=false;},[id]);
  useEffect(()=>{
    const outside=(event:PointerEvent)=>{if(menu.current&&!menu.current.contains(event.target as Node))menu.current.open=false;};
    const key=(event:KeyboardEvent)=>{if(event.key==="Escape"&&menu.current?.open){menu.current.open=false;menu.current.querySelector("summary")?.focus();}};
    document.addEventListener("pointerdown",outside);document.addEventListener("keydown",key);
    return()=>{document.removeEventListener("pointerdown",outside);document.removeEventListener("keydown",key);};
  },[]);
  async function copy(value:string,label:string){
    try{await navigator.clipboard.writeText(value);setNotice(label+" zkopírován.");}
    catch{setManual(value);setNotice("Zkopíruj text ručně.");}
  }
  async function share(){
    if(!id||!shareAllowed||shareBusy||!window.confirm("Kdokoli s odkazem bude 7 dní moci číst snímek posledních až 300 zpráv. Přílohy ani interní metadata se nesdílí. Text může obsahovat citlivé údaje. Vytvořením odkazu zrušíš předchozí odkaz. Pokračovat?"))return;
    setShareBusy(true);
    try{const response=await api.share(id);const link=new URL(response.path,location.origin);if(link.origin!==location.origin||!link.pathname.startsWith("/share/"))throw Error("Neplatný odkaz.");setManual(link.href);await copy(link.href,"Odkaz");}
    catch(e){onError(String(e));}finally{setShareBusy(false);}
  }
  async function revoke(){
    if(!id||!shareAllowed||shareBusy)return;
    setShareBusy(true);
    try{const result=await api.revokeShare(id);setManual("");setNotice(result.revoked?"Sdílení zrušeno.":"Žádný aktivní odkaz.");}
    catch(e){onError(String(e));}finally{setShareBusy(false);}
  }
  return <details ref={menu} className="fc-export">
    <summary className="fc-icon" aria-label="Export a sdílení chatu" title="Export a sdílení chatu" onClick={e=>{if(disabled||!messages.length)e.preventDefault();}} aria-disabled={disabled||!messages.length}><Download size={21}/></summary>
    <div className="fc-export-menu">
      <button type="button" disabled={disabled||!messages.length} onClick={()=>{if(menu.current)menu.current.open=false;window.print();}}><FileText size={17}/> Uložit jako PDF</button>
      <button type="button" disabled={disabled||!messages.length||!shareAllowed||shareBusy||!id} onClick={()=>void share()}><Link2 size={17}/> Sdílet jako odkaz</button>
      <button type="button" disabled={disabled||!messages.length} onClick={()=>void copy(text,"Chat")}><Copy size={17}/> Zkopírovat chat</button>
      {shareAllowed&&id&&<button type="button" disabled={shareBusy||disabled} onClick={()=>void revoke()}>Zrušit sdílení</button>}
      {!shareAllowed&&<small>Veřejný odkaz není v tomto typu chatu povolen.</small>}
      <small>Export zobrazených zpráv, bez obsahu příloh. PDF uložíš v nabídce tisku.</small>
      {notice&&<p role="status">{notice}</p>}
      {manual&&<textarea readOnly aria-label="Text ke zkopírování" value={manual} onFocus={e=>e.currentTarget.select()}/>}
    </div>
  </details>;
}
function App(){
  const [threads,setThreads]=useState<Thread[]>(config.initial?.conversations||[]);
  const [id,setId]=useState<string|null>(null);
  const [messages,setMessages]=useState<ThreadMessageLike[]>([]);
  const [busy,setBusy]=useState(false);
  const [pendingWork,setPendingWork]=useState<WorkProposal|null>(null);
  const [workBusy,setWorkBusy]=useState(false);
  const pendingFrom=(items:StoredMessage[])=>[...items].reverse().find(m=>m.meta?.work?.state==="pending")?.meta?.work||null;
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const [filter,setFilter]=useState("");
  const [archived,setArchived]=useState(false);
  const [currentArchived,setCurrentArchived]=useState(false);
  const [historyMenu,setHistoryMenu]=useState<HistoryMenu|null>(null);
  const menuRef=useRef<HTMLDivElement>(null);
  const [files,setFiles]=useState<File[]>([]);
  const listRevision=useRef(0);
  const [mobileOpen,setMobileOpen]=useState(false);
  const [collapsed,setCollapsed]=useState(false);
  const [status,setStatus]=useState<"checking"|"online"|"offline"|"unverified">("checking");
  const [credit,setCredit]=useState<Credit|null>(null);
  const [settingsOpen,setSettingsOpen]=useState(false);
  const [revoked,setRevoked]=useState(false);
  const [connection,setConnection]=useState("ready");
  const [canClaim,setCanClaim]=useState(Boolean(config.canClaimGuest));
  const [epoch,setEpoch]=useState(0);
  const [unsent,setUnsent]=useState("");
  const active=useRef<string|null>(null);
  const locked=useRef(false);
  const pending=useRef(false);
  const remember=(next:string|null,isArchived=false)=>{if(!config.advisor)return;try{sessionStorage.setItem("fc:advisor-thread:"+config.draftNamespace,JSON.stringify({id:next,archived:isArchived}));}catch{}};
  const refresh=useCallback(async()=>{const serial=++listRevision.current;const data=await api.list(archived,filter);if(serial===listRevision.current)setThreads(data.conversations);return data.conversations;},[archived,filter]);
  const select=useCallback(async(next:string|null,isArchived=false)=>{
    if(locked.current||pending.current)return;
    pending.current=true;setLoading(true);setError("");setUnsent("");setFiles([]);
    try{
      const data=next?await api.open(next):null;
      active.current=next;remember(next,isArchived);setId(next);setCurrentArchived(isArchived);setMessages(data?data.messages.map(toMessage):[]);setPendingWork(data?pendingFrom(data.messages):null);setEpoch(e=>e+1);setMobileOpen(false);
    }catch(e){setError(e instanceof Error?e.message:String(e));}
    finally{pending.current=false;setLoading(false);}
  },[]);
  useEffect(()=>{
    let live=true;
    (config.initial?Promise.resolve(config.initial):api.list()).then(data=>{if(live){setThreads(data.conversations);const items=data.conversations;let saved:{id:string|null;archived:boolean}|null=null;if(config.advisor){try{const raw=sessionStorage.getItem("fc:advisor-thread:"+config.draftNamespace);if(raw){const value=JSON.parse(raw);if((value.id===null&&config.guest)||typeof value.id==="string"&&items.some(t=>t.id===value.id))saved=value;}}catch{}}const next=saved?saved.id:new URLSearchParams(location.search).get("new")==="1"?null:items[0]?.id||null;
      if(config.initial&&(next===null||config.initial.latest?.id===next)){
        active.current=next;remember(next);setId(next);setMessages(next&&config.initial.latest?config.initial.latest.messages.map(toMessage):[]);setLoading(false);
      }else void select(next,!!saved?.archived);}}).catch(e=>{if(live){setError(String(e));setLoading(false);}});
    if(config.advisor&&config.initial)setStatus("online");
    else api.status().then(s=>{if(live){setStatus(s.engine_ok?(s.authorization_verified?"online":"unverified"):"offline");if(!embedded&&!localPanel)setCredit(s.credit||null);}}).catch(()=>{if(live)setStatus("offline");});
    // PWA registration and update lifecycle are owned by the shared top-level helper.
    return()=>{live=false;};
  },[select]);
  const creditRefresh=useRef(false);
  useEffect(()=>{
    if(embedded||localPanel||busy){if(busy)creditRefresh.current=true;return;}
    let live=true;
    const update=()=>{void api.credits().then(x=>{if(live)setCredit(x.credit);}).catch(()=>{if(live)setCredit({state:"unavailable"});});};
    if(creditRefresh.current)update();
    window.addEventListener("focus",update);
    return()=>{live=false;window.removeEventListener("focus",update);};
  },[busy]);
  const initialRefresh=useRef(true);
  useEffect(()=>{if(initialRefresh.current){initialRefresh.current=false;if(config.initial)return;}const timer=window.setTimeout(()=>{void refresh().catch(e=>setError(String(e)));},250);return()=>window.clearTimeout(timer);},[refresh]);
  useEffect(()=>{
    if(!embedded)return;
    const revoke=()=>{setRevoked(true);setMessages([]);setThreads([]);setUnsent("");setFiles([]);try{for(let i=sessionStorage.length-1;i>=0;i--){const key=sessionStorage.key(i);if(key?.startsWith("fc:draft:"+config.draftNamespace+":"))sessionStorage.removeItem(key);}}catch{}};
    window.addEventListener("fc-embed-revoked",revoke);
    const connectionChanged=(event:Event)=>setConnection((event as CustomEvent<string>).detail);
    window.addEventListener("fc-embed-connection",connectionChanged);
    const check=()=>{void api.checkContext().catch(()=>{});};
    const visible=()=>{if(!document.hidden)check();};
    const interval=window.setInterval(check,30000);
    window.addEventListener("focus",check);window.addEventListener("online",check);
    document.addEventListener("visibilitychange",visible);
    return()=>{window.removeEventListener("fc-embed-revoked",revoke);window.removeEventListener("fc-embed-connection",connectionChanged);window.removeEventListener("focus",check);window.removeEventListener("online",check);document.removeEventListener("visibilitychange",visible);window.clearInterval(interval);};
  },[]);
  useEffect(()=>{
    if(!mobileOpen)return;
    const close=(e:KeyboardEvent)=>{if(e.key==="Escape")setMobileOpen(false);};
    document.addEventListener("keydown",close);return()=>document.removeEventListener("keydown",close);
  },[mobileOpen]);
  useEffect(()=>{
    if(config.advisor||!drawer||loading||!window.matchMedia("(pointer:fine)").matches)return;
    // Focus only on first panel readiness, not after every message or thread.
    if(document.activeElement===document.body)document.querySelector<HTMLTextAreaElement>(".fc-input")?.focus({preventScroll:true});
  },[loading]);
  useEffect(()=>{
    if(!localPanel||window.parent===window)return;
    const escape=(event:KeyboardEvent)=>{if(event.key==="Escape"&&!mobileOpen){window.parent.postMessage({type:"fresh-chat:close"},location.origin);}};
    const link=(event:MouseEvent)=>{
      const a=(event.target instanceof Element)?event.target.closest<HTMLAnchorElement>("a[href]"):null;
      if(!a||!event.isTrusted||event.defaultPrevented||event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
      if(a.target==="_top"||a.target==="_blank")window.parent.postMessage({type:"fresh-chat:link"},location.origin);
    };
    document.addEventListener("keydown",escape);document.addEventListener("click",link);
    return()=>{document.removeEventListener("keydown",escape);document.removeEventListener("click",link);};
  },[mobileOpen]);
  const send=useCallback(async(message:AppendMessage)=>{
    if(locked.current||pending.current)return;
    const text=message.content.map(p=>p.type==="text"?p.text:"").join("").trim();
    if(!text)return;
    if(config.advisor&&text.length>4000){setError("Zpráva může mít nejvýše 4000 znaků.");setUnsent(text);return;}
    if(text.length>12000){setError("Zpráva je příliš dlouhá.");setUnsent(text);return;}
    locked.current=true;setBusy(true);setError("");setUnsent("");
    let threadId=active.current;
    try{
      if(!threadId){const created=await api.create();threadId=created.id;active.current=threadId;remember(threadId);setId(threadId);try{sessionStorage.setItem('fc:draft:'+config.draftNamespace+':'+threadId,sessionStorage.getItem('fc:draft:'+config.draftNamespace+':new')||text);sessionStorage.removeItem('fc:draft:'+config.draftNamespace+':new');}catch{}}
      const uid=crypto.randomUUID();
      setMessages(prev=>[...prev,{id:uid,role:"user",content:normalizeChatLinks(text,config.advisor?config.brand?.origin:location.origin)}]);
      const result=await api.send(threadId,text,uid,files);
      if(embedded&&!config.advisor)setPendingWork(result.work?.state==="pending"?result.work:null);
      setFiles([]);
      try{const key="fc:draft:"+config.draftNamespace+":"+threadId;if(sessionStorage.getItem(key)?.trim()===text)sessionStorage.removeItem(key);}catch{}
      setMessages(prev=>[...prev,{id:crypto.randomUUID(),role:"assistant",content:normalizeChatLinks(result.reply,config.advisor?config.brand?.origin:location.origin),metadata:{custom:{cards:result.meta?.cards||[]}}}]);
      // Canonical server data replaces temporary display messages; never resend automatically.
      if(config.advisor&&Array.isArray(result.messages)){setMessages(result.messages.map(toMessage));}
      else try{const detail=await api.open(threadId);setMessages(detail.messages.map(toMessage));}catch{setError("Odpověď dorazila, ale historii se nepodařilo obnovit. Obnov stránku.");}
    }catch(e){
      setUnsent(text);
      setError((e instanceof Error?e.message:String(e))+" Zkontroluj historii před případným opakováním; požadavek mohl být zpracován.");
      if(threadId){try{const detail=await api.open(threadId);setMessages(detail.messages.map(toMessage));}catch{/* preserve displayed content */}}
    }finally{
      // Advisor response already contains the authoritative saved history.
      // Refresh titles without keeping the composer locked; listRevision rejects stale results.
      if(config.advisor){locked.current=false;setBusy(false);void refresh().catch(()=>{});}
      else{try{await refresh();}catch{/* list can be refreshed manually */}locked.current=false;setBusy(false);}
    }
  },[refresh,files]);
  const approveWork=async()=>{
    if(!id||!pendingWork||workBusy||busy||locked.current||!config.accessToken)return;
    const rid=pendingWork.request_id,thread=id;
    setWorkBusy(true);setError("");locked.current=true;
    try{
      const result=await api.approveWork(thread,rid);
      setPendingWork(null);
      const detail=await api.open(thread);
      if(active.current===thread)setMessages(detail.messages.map(toMessage));
      if(!result.executed)setError(result.reply);
    }catch(e){setPendingWork(null);setError((e instanceof Error?e.message:String(e))+" Ověř úkoly v Emě před opakováním.");}
    finally{locked.current=false;setWorkBusy(false);}
  };
  const remove=useCallback(async(current:string)=>{

    if(!current||locked.current||pending.current||!confirm("Smazat tuto konverzaci včetně všech zpráv?"))return;
    pending.current=true;setLoading(true);
    try{await api.remove(current);try{sessionStorage.removeItem('fc:draft:'+config.draftNamespace+':'+current);}catch{}if(active.current===current){active.current=null;remember(null);setId(null);setCurrentArchived(false);setMessages([]);setFiles([]);setEpoch(e=>e+1);setError("");setUnsent("");}await refresh();}
    catch(e){setError(String(e));}
    finally{pending.current=false;setLoading(false);}
  },[refresh]);
  const shown=threads;
  const editThread=async(item:Thread,mode:"rename"|"archive")=>{
    const current=item.id;if(locked.current||pending.current||mode==="rename"&&item.archived)return;
    const title=mode==="rename"?window.prompt("Název konverzace",item.title||""):null;
    if(mode==="rename"&&!title?.trim())return;
    pending.current=true;setLoading(true);
    try{await api.change(current,mode==="rename"?{title:title!.trim()}:{archived:!item.archived});
      if(mode==="archive"&&active.current===current){active.current=null;remember(null);setId(null);setCurrentArchived(false);setMessages([]);setFiles([]);setEpoch(e=>e+1);}
      await refresh();
    }catch(e){setError(String(e));}finally{pending.current=false;setLoading(false);}
  };
  const closeHistoryMenu=(restore=false)=>{const trigger=historyMenu?.trigger;setHistoryMenu(null);if(restore&&trigger?.isConnected)trigger.focus();};
  useEffect(()=>{
    if(!historyMenu)return;
    const close=(e:PointerEvent)=>{if(!menuRef.current?.contains(e.target as Node))setHistoryMenu(null);};
    const key=(e:KeyboardEvent)=>{if(e.key==="Escape"){e.preventDefault();e.stopPropagation();setHistoryMenu(null);if(historyMenu.trigger.isConnected)historyMenu.trigger.focus();}};
    const resize=()=>setHistoryMenu(null);
    document.addEventListener("pointerdown",close,true);document.addEventListener("keydown",key,true);window.addEventListener("resize",resize);
    menuRef.current?.querySelector<HTMLButtonElement>("button")?.focus({preventScroll:true});
    return()=>{document.removeEventListener("pointerdown",close,true);document.removeEventListener("keydown",key,true);window.removeEventListener("resize",resize);};
  },[historyMenu]);
  const newChat=()=>{setHistoryMenu(null);setArchived(false);void select(null);};
  const menuAction=(mode:"rename"|"archive"|"delete")=>{if(!historyMenu)return;const item=historyMenu.thread;closeHistoryMenu(true);if(mode==="delete")void remove(item.id);else void editThread(item,mode);};
  const claimGuest=async()=>{if(busy||loading||!confirm("Převést dočasné rozhovory z tohoto prohlížeče do tvého přihlášeného účtu?"))return;setLoading(true);try{await api.claimGuest();setCanClaim(false);const list=await refresh();await select(list[0]?.id||null);}catch(e){setError(String(e));}finally{setLoading(false);}};
  const download=async(file:Attachment)=>{try{await api.download(file);}catch(e){setError(String(e));}};
  if(revoked)return <main className="fc-revoked" role="alert">Přihlášení nebo oprávnění v aplikaci již není platné. Po ověření účtu otevři Fresh Chat znovu.</main>;
  return <><div className={"fc-shell"+(collapsed?" fc-collapsed":"")+(embedded?" fc-embedded":"")+(drawer?" fc-drawer":"")+(config.advisor?" fc-advisor fc-advisor-"+(document.documentElement.dataset.advisorTheme==="dark"?"dark":"light"):"")+(config.guest?" fc-guest":"")}>
    {mobileOpen&&<button type="button" className="fc-overlay" aria-label="Zavřít historii" onClick={()=>setMobileOpen(false)}/>}
    <aside className={"fc-sidebar"+(mobileOpen?" fc-mobile-open":"")} aria-label="Historie konverzací">
      <div className="fc-brand"><img className="fc-brand-logo" src={config.advisor&&config.brand?.avatar?config.brand.avatar:"/static/brand/fresh-crackers-logo.png"} alt={config.advisor?config.persona.assistant_name:"Fresh Crackers"}/><strong>{config.advisor?"Historie":embedded?config.persona.assistant_name:<><span className="fc-wordmark-fresh">Fresh</span> <span>Chat</span></>}</strong><button className="fc-icon fc-desktop" aria-label="Sbalit historii" onClick={()=>setCollapsed(true)}><PanelLeftClose size={20}/></button><button className="fc-icon fc-mobile" aria-label="Zavřít historii" onClick={()=>setMobileOpen(false)}><X size={20}/></button></div>
      {!embedded&&!localPanel&&<div className="fc-account-top"><button type="button" className="fc-install" data-fc-install hidden><Download size={19}/> Nainstalovat aplikaci</button> </div>}
      {!embedded&&!localPanel&&<a className="fc-nav fc-news-nav" href="/news"><Newspaper size={19}/> Fresh News</a>}
      <button className="fc-nav" disabled={busy||loading} onClick={newChat}><SquarePen size={19}/> Nový chat</button>
      <label className="fc-search"><Search size={17}/><input aria-label="Hledat konverzace" placeholder="Hledat podle názvu" value={filter} onChange={e=>setFilter(e.target.value)}/></label>
      <div className="fc-history"><button className="fc-history-filter" type="button" onClick={()=>{setHistoryMenu(null);setArchived(v=>!v);}}>{archived?"Archivované – zobrazit aktivní":"Aktivní – zobrazit archiv"}</button><small>{archived?"Archiv":"Konverzace"}</small>{shown.map(t=><HistoryRow key={t.id} thread={t} selected={id===t.id} disabled={busy||loading} onSelect={()=>{setHistoryMenu(null);void select(t.id,!!t.archived);}} onMenu={setHistoryMenu}/>)}{!shown.length&&<p>Žádné konverzace.</p>}</div>
      {!embedded&&!localPanel&&<nav className="fc-account fc-account-controls" aria-label="Můj účet"><a href="/account/profile" title="Můj účet"><UserRound size={17}/><span className="fc-account-name">{config.displayName||"Můj účet"}</span></a>
      {credit?.state==="ready"&&typeof credit.credits==="number"?<a className="fc-credit-link" href="https://aiengine.freshcrackers.cz/account/login?next=%2Faccount%23buy-credits" target="_blank" rel="noopener noreferrer" title="Dobít kredity"><Wallet size={17}/><span>{credit.credits.toLocaleString("cs-CZ",{maximumFractionDigits:2})} kr. <small>Dobít</small></span></a>:<a href="/account/profile"><Wallet size={17}/>{credit?.state==="unlinked"?"Propojit účet":credit?.state==="unavailable"?"Kredit nedostupný":"Kredity"}</a>}
      {config.isAdmin&&<a href="/admin"><Shield size={17}/> Superadmin</a>}<form method="post" action="/account/logout"><input type="hidden" name="csrf" value={config.csrf}/><button type="submit"><LogOut size={17}/> Odhlásit se</button></form></nav>}
    </aside>
    <main className="fc-main">
      <header className="fc-header">
        <button type="button" className="fc-icon fc-menu" aria-label="Otevřít historii" onClick={()=>{setCollapsed(false);setMobileOpen(true);}}><Menu size={23}/></button>
        <span className="fc-heading">{config.persona.assistant_name}{config.advisor&&config.brand?.claim&&<small className="fc-advisor-claim">{config.brand.claim}</small>}</span>
        <span className="fc-status"><i data-status={status}/>{config.advisor?(status==="offline"?"Nedostupný":"AI poradce"):status==="online"?"Engine připojen":status==="unverified"?"Klíč neověřen":status==="offline"?"Engine nedostupný":"Kontrola Engine"}</span>
        {!embedded&&!localPanel&&<div className="fc-settings-wrap"><button type="button" className="fc-icon" aria-label="Nastavení" title="Nastavení" aria-expanded={settingsOpen} onClick={()=>setSettingsOpen(v=>!v)}><Settings size={21}/></button>{settingsOpen&&<div className="fc-settings-menu" onKeyDown={e=>{if(e.key==="Escape")setSettingsOpen(false);}}><a href="/account/personality">Osobnost</a><a href="/account/memory">Paměť</a></div>}</div>}
        <button type="button" className="fc-icon fc-new-chat" aria-label="Nový chat" title="Nový chat" disabled={busy||loading} onClick={newChat}><SquarePen size={21}/></button>
        <ExportMenu id={id} messages={messages} disabled={busy||loading} onError={setError}/>
      </header>
      {!config.advisor&&(embedded||localPanel)&&config.context&&<div className="fc-context">{localPanel?"Aktuální stránka: ":""}{[config.context.organization_label,config.context.project_label,config.context.module_label].filter(Boolean).join(" · ")||"Pracovní kontext aplikace"}{localPanel&&<small>Uložené údaje · pouze čtení</small>}</div>}
      {config.advisor&&config.guest&&config.loginUrl&&<div className="fc-advisor-login"><a href={config.loginUrl} target="_top" rel="noopener">Přihlásit se / vytvořit účet</a> · Dočasná historie</div>}
      {config.advisor&&canClaim&&<div className="fc-advisor-login"><button type="button" disabled={busy||loading} onClick={()=>void claimGuest()}>Převzít dočasné rozhovory</button></div>}
      {connection!=="ready"&&!config.advisor&&<div className="fc-loading" role="status">{connection==="renewing"?"Obnovuji spojení…":"Spojení se nepodařilo obnovit."} {connection==="unavailable"&&<button type="button" onClick={()=>void api.checkContext().catch(()=>{})}>Zkusit znovu</button>}</div>}
      {loading?<div className="fc-loading" role="status">Načítám konverzaci…</div>:null}
      {config.accessToken&&pendingWork&&<section className="fc-work-proposal" role="status"><strong>{pendingWork.label} – potvrzení</strong><dl>{Object.entries(pendingWork.arguments).map(([k,v])=><div key={k}><dt>{({organization_id:"Firma ID",project_id:"Projekt ID",title:"Název",description:"Popis",due_date:"Termín",task_id:"Úkol ID"} as Record<string,string>)[k]||k}</dt><dd>{v===null?"—":String(v)}</dd></div>)}</dl><button type="button" disabled={workBusy||busy||loading} onClick={()=>void approveWork()}>{workBusy?"Provádím…":"Potvrdit provedení"}</button><button type="button" disabled={workBusy} onClick={()=>setPendingWork(null)}>Teď ne</button></section>}
      <RuntimeThread key={epoch} messages={messages} busy={busy} loading={loading||currentArchived} send={send} error={error} files={files} setFiles={setFiles} download={download} draftKey={config.draftNamespace+":"+(id||"new")}/>
      {!embedded&&!localPanel&&<Feedback/>}
      {unsent&&<section className="fc-recovery" role="status"><strong>Text posledního požadavku</strong><textarea readOnly value={unsent} aria-label="Text posledního požadavku"/><button type="button" onClick={()=>setUnsent("")}>Skrýt</button></section>}
    </main>
    {historyMenu&&<div ref={menuRef} role="menu" aria-label="Možnosti konverzace" className="fc-history-menu" style={{left:Math.max(8,Math.min(historyMenu.x,window.innerWidth-196)),top:Math.max(8,Math.min(historyMenu.y,window.innerHeight-(historyMenu.thread.archived?96:136)))}} onKeyDown={e=>{if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();const buttons=Array.from(e.currentTarget.querySelectorAll("button"));const i=buttons.indexOf(document.activeElement as HTMLButtonElement);buttons[(i+(e.key==="ArrowDown"?1:buttons.length-1))%buttons.length]?.focus();}}}>
      <button type="button" role="menuitem" onClick={()=>menuAction("archive")}>{historyMenu.thread.archived?<ArchiveRestore size={17}/>:<Archive size={17}/>} {historyMenu.thread.archived?"Obnovit":"Archivovat"}</button>
      {!historyMenu.thread.archived&&<button type="button" role="menuitem" onClick={()=>menuAction("rename")}><Pencil size={17}/> Přejmenovat</button>}
      <button type="button" role="menuitem" className="fc-history-delete" onClick={()=>menuAction("delete")}><Trash2 size={17}/> Smazat</button>
    </div>}
  </div><article className="fc-print-transcript"><h1>{config.persona.assistant_name} – konverzace</h1><p>Zobrazená historie · {new Date().toLocaleDateString("cs-CZ")}</p><pre>{transcriptText(messages,config.persona.assistant_name)}</pre></article></>;
}
function RuntimeThread({messages,busy,loading,send,error,draftKey,files,setFiles,download}:{messages:ThreadMessageLike[];busy:boolean;loading:boolean;send:(message:AppendMessage)=>Promise<void>;error:string;draftKey:string;files:File[];setFiles:(f:File[])=>void;download:(a:Attachment)=>Promise<void>}){
  const runtime=useExternalStoreRuntime({messages,convertMessage:(message:ThreadMessageLike)=>message,isRunning:busy,isDisabled:loading,onNew:send});
  return <AssistantRuntimeProvider runtime={runtime}><ChatThread persona={config.persona} busy={busy} disabled={loading} error={error} draftKey={draftKey} files={files} setFiles={setFiles} download={download} allowAttachments={!config.advisor} welcomeHtml={config.advisor?config.brand?.welcomeHtml:undefined} welcomeOrigin={config.brand?.origin} webSearch={Boolean(config.webSearch)} advisor={Boolean(config.advisor)}/></AssistantRuntimeProvider>;
}
createRoot(document.getElementById("fresh-chat-root")!).render(<App/>);
