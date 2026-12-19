// Layout adapted from assistant-ui ChatGPT example (MIT); see THIRD_PARTY_NOTICES.md.
import {useEffect,useRef,useState,useId,useMemo,useSyncExternalStore,createContext,useContext,createElement,type ReactNode,type CSSProperties,type RefObject} from "react";
import {ActionBarPrimitive,AuiIf,useAui,useAuiState,ComposerPrimitive,MessagePrimitive,ThreadPrimitive} from "@assistant-ui/react";
import {MarkdownTextPrimitive} from "@assistant-ui/react-markdown";
import {ArrowUp,ArrowDown,Copy,Check,LoaderCircle,Paperclip,X,Download,Volume2,Square,Mic,AudioLines} from "lucide-react";
import remarkGfm from "remark-gfm";
import type {Persona,Attachment,SourceCard,ArticlePlayback,VoiceCaps} from "./api";
import {createVoice,type VoiceState} from "./library/fresh-voice/v3/voice.mjs";
type VoiceAPI={voiceCapabilities:()=>Promise<VoiceCaps>;transcribe:(blob:Blob,signal:AbortSignal)=>Promise<string>;synthesize:(text:string,signal:AbortSignal)=>Promise<Blob>};
type VoiceCtx={caps:VoiceCaps;controller:ReturnType<typeof createVoice>;state:VoiceState;detail:string;active:string;setActive:(s:string)=>void;permit:()=>boolean;dialog:boolean;setDialog:(b:boolean)=>void;pending:React.MutableRefObject<boolean>};
const VoiceContext=createContext<VoiceCtx|null>(null);
function CloudRead({content}:{content:RefObject<HTMLDivElement|null>}) {
  const voice=useContext(VoiceContext),id=useId();
  const hasText=useAuiState(s=>s.message.content.some(p=>p.type==="text"&&Boolean(p.text.trim())));
  const active=voice?.active===id&&voice.state!=="idle"&&voice.state!=="error";
  if(!voice?.caps.tts||!hasText)return null;
  return <button type="button" className="fc-icon" aria-label={active?"Zastavit předčítání":"Přečíst nahlas (kredity)"} title={active?"Zastavit předčítání":"Přečíst nahlas (kredity)"} disabled={!active&&["recording","permission","transcribing"].includes(voice.state)} onClick={()=>{if(active){voice.controller.stop();return;}if(!voice.permit())return;voice.setDialog(false);voice.pending.current=false;voice.setActive(id);void voice.controller.play(content.current?.innerText||"");}}>{active?<Square size={16}/>:<Volume2 size={17}/>}</button>;
}
function VoiceProvider({api,latest,busy,disabled,children}:{api?:VoiceAPI;latest?:string;busy:boolean;disabled:boolean;children:ReactNode}){
  const [caps,setCaps]=useState<VoiceCaps>({stt:false,tts:false});
  const [state,setState]=useState<VoiceState>("idle"),[detail,setDetail]=useState(""),[active,setActive]=useState(""),[dialog,setDialog]=useState(false);
  const pending=useRef(false),consent=useRef(false),previous=useRef(latest);
  const controller=useMemo(()=>api?createVoice({transcribe:api.transcribe,synthesize:api.synthesize,onState:(s,d)=>{setState(s);setDetail(d||"");}}):null,[api]);
  const permit=()=>{if(consent.current)return true;consent.current=window.confirm("Hlas je placen kredity. Nahrávka nebo text se odešle prostřednictvím Fresh AI Engine ke zpracování poskytovateli. Fresh Chat audio neukládá. Pokračovat?");return consent.current;};
  useEffect(()=>{if(!api||!controller)return;let live=true;void api.voiceCapabilities().then(c=>{if(live)setCaps(c);}).catch(()=>{});const stop=()=>{controller.stop();pending.current=false;setDialog(false);};const visibility=()=>{if(document.hidden)stop();};window.addEventListener("pagehide",stop);document.addEventListener("visibilitychange",visibility);return()=>{live=false;window.removeEventListener("pagehide",stop);document.removeEventListener("visibilitychange",visibility);controller.stop();};},[api,controller]);
  useEffect(()=>{if(disabled&&controller){controller.stop();pending.current=false;setDialog(false);}},[disabled,controller]);
  useEffect(()=>{if(busy)return;const changed=latest&&latest!==previous.current;previous.current=latest;if(changed&&pending.current&&dialog&&controller&&caps.tts){pending.current=false;setActive("dialog");void controller.play(latest);}else if(pending.current&&!busy){pending.current=false;}},[latest,busy,dialog,controller,caps.tts]);
  return <VoiceContext.Provider value={controller?{caps,controller,state,detail,active,setActive,permit,dialog,setDialog,pending}:null}>{children}</VoiceContext.Provider>;
}
const DownloadContext=createContext<(a:Attachment)=>Promise<void>>(async()=>{});
import {safeHref,linkDestination} from "./chat-links";
const LinkContext=createContext({origin:location.origin,framed:window.parent!==window,articleVoice:false,advisor:false,busy:false});
function ChatText(){const ctx=useContext(LinkContext);return <MarkdownTextPrimitive remarkPlugins={[remarkGfm]} components={{img:({alt})=><span>[Obrázek: {alt||"externí obrázek"}]</span>,a:({href,children})=>{const dest=linkDestination(href,ctx.origin,ctx.framed);return dest?<a {...dest}>{children}</a>:<span>{children}</span>}}}/>;}
function BrandWelcome({html,origin}:{html:string;origin?:string}){
  // Inert template parsing; never insert untrusted HTML or allow interactive/active tags.
  const template=document.createElement('template');template.innerHTML=html.slice(0,6000);
  const tags=new Set(['div','span','p','strong','b','em','i','small','br','h2','h3','h4','ul','ol','li','a','img']);
  const styles=new Set(['color','backgroundColor','fontSize','fontWeight','fontStyle','textAlign','padding','margin','border','borderRadius','lineHeight','display','gap','alignItems','justifyContent','width','maxWidth','height']);
  function node(n:Node,key:number,depth=0):ReactNode{
    if(depth>12)return null;if(n.nodeType===3)return n.textContent;if(!(n instanceof HTMLElement))return null;
    const tag=n.tagName.toLowerCase();if(!tags.has(tag))return null;
    const style:Record<string,string>={};for(const property of styles){const v=(n.style as unknown as Record<string,string>)[property];if(v&&v.length<=120&&!/url\s*\(|expression|var\s*\(|javascript|@|[{}]/i.test(v))style[property]=v;}
    const props:Record<string,unknown>={key,style:style as CSSProperties};
    if(tag==='a'){const dest=linkDestination(n.getAttribute('href')||'',origin||location.origin,window.parent!==window);if(!dest)return n.textContent;Object.assign(props,dest);}
    if(tag==='img'){const src=safeHref(n.getAttribute('src')||'');if(!src||!origin||new URL(src).origin!==origin||new URL(src).protocol!=='https:')return null;return createElement('img',{...props,src,alt:n.getAttribute('alt')||'',loading:'lazy',referrerPolicy:'no-referrer'});}
    if(tag==='br')return createElement('br',{key});
    return createElement(tag,props,Array.from(n.childNodes).map((child,i)=>node(child,i,depth+1)));
  }
  return <div className="fc-welcome-html">{Array.from(template.content.childNodes).map((n,i)=>node(n,i))}</div>;
}
const states:Record<string,string>={text_extracted:"Text načten",text_truncated:"Text částečně načten",needs_vision:"Obrazová analýza zatím nedostupná",encrypted_pdf:"Šifrované PDF",extract_error:"Text nelze načíst",empty:"Bez textu"};
function MessageFiles(){const files=useAuiState(s=>s.message.metadata.custom?.attachments) as Attachment[]|undefined;const download=useContext(DownloadContext);return files?.length?<div className="fc-files">{files.map(f=><button type="button" className="fc-file" key={f.id} onClick={()=>void download(f)}><Download size={15}/><span>{f.name}<small>{states[f.status]||f.status} · {Math.ceil(f.size_bytes/1024)} kB</small></span></button>)}</div>:null;}
function MessageTime(){const at=useAuiState(s=>s.message.createdAt);return at?<small className="fc-message-time">{at.toLocaleString("cs-CZ")}</small>:null;}

import {createFreshVoice} from "./library/fresh-voice/v2/voice.mjs";
// #96: shared release switch for standalone/PWA, embedded chat and Advisor.
const VOICE_ENABLED = false;
const freshVoice=VOICE_ENABLED ? createFreshVoice({workerUrl:"/static/fresh-chat-ui/voice/2.0.0/worker.js?v=2.0.2",AudioContext:window.AudioContext||(window as Window & {webkitAudioContext?:typeof AudioContext}).webkitAudioContext,Worker:window.Worker}) : null;
if (freshVoice) {
  window.addEventListener("pagehide",()=>freshVoice.stop());
  window.addEventListener("fc-embed-revoked",()=>freshVoice.stop());
  window.addEventListener("fc-voice-stop",()=>freshVoice.stop());
}

function VoiceAction({content}:{content:RefObject<HTMLDivElement|null>}){
  if (!freshVoice) return null;
  const id=useId();
  const state=useSyncExternalStore(freshVoice.subscribe,freshVoice.getSnapshot);
  const active=state.activeId===id;
  const advisor=useContext(LinkContext).advisor;
  const hasText=useAuiState(s=>s.message.content.some(part=>part.type==="text"&&Boolean(part.text.trim())));
  const label=!freshVoice.supported?"Předčítání není v tomto prohlížeči dostupné":active?"Zastavit předčítání":"Přečíst nahlas";
  useEffect(()=>()=>freshVoice.stop(id),[id]);
  if(!hasText)return null;
  if(advisor&&!active&&state.readiness!=="ready")return state.errorId===id?<small role="status" className="fc-voice-error">{state.error}</small>:null;
  return <><button type="button" className="fc-icon fc-voice" aria-label={label} title={label} aria-pressed={active} disabled={!freshVoice.supported} onClick={()=>freshVoice.toggle(id,content.current?.innerText||"")} >{active?<Square size={16}/>:<Volume2 size={17}/>}</button>{(state.errorId===id||(active&&state.status))&&<small role="status" className="fc-voice-error">{state.errorId===id?state.error:state.status}</small>}</>;
}

function ArticleListen({href,disabled}:{href:string;disabled:boolean}){
  if (!freshVoice) return null;
  const id=useId();
  const state=useSyncExternalStore(freshVoice.subscribe,freshVoice.getSnapshot);
  const active=state.activeId===id;
  useEffect(()=>()=>freshVoice.stop(id),[id]);
  const play=()=>freshVoice.toggle(id,async()=>{
    const listen=(window as Window & {FreshAdvisorListen?:(href:string)=>Promise<ArticlePlayback>}).FreshAdvisorListen;
    if(!listen)throw Error("Poslech článku není dostupný.");
    const article=await listen(href);
    if(!article.text)throw Error(article.error||"Text článku není dostupný.");
    return article.title+". "+article.text;
  });
  if(!active&&state.readiness!=="ready")return state.errorId===id?<small role="status" className="fc-voice-error">{state.error}</small>:null;
  return <><button type="button" className="fc-article-listen" aria-pressed={active} disabled={(!active&&disabled)||!freshVoice.supported} onClick={play}>{active?<Square size={16}/>:<Volume2 size={17}/>} {active?"Zastavit předčítání":"Poslechnout článek"}</button>{(state.errorId===id||active)&&<small role="status" className="fc-voice-error">{state.errorId===id?state.error:state.status||"Probíhá poslech článku."}</small>}</>;
}
function CopyAction({content}:{content:RefObject<HTMLDivElement|null>}){
  return <ActionBarPrimitive.Root hideWhenRunning className="fc-actions">
    <ActionBarPrimitive.Copy aria-label="Kopírovat zprávu" title="Kopírovat zprávu" className="fc-icon">
      <AuiIf condition={s=>s.message.isCopied}><Check size={17}/></AuiIf>
      <AuiIf condition={s=>!s.message.isCopied}><Copy size={17}/></AuiIf>
    </ActionBarPrimitive.Copy>
    {VOICE_ENABLED && <VoiceAction content={content}/>}<CloudRead content={content}/>
  </ActionBarPrimitive.Root>;
}
function UserMessage(){
  const state=useAuiState(s=>s.message.metadata.custom?.requestState);
  const content=useRef<HTMLDivElement>(null);
  return <MessagePrimitive.Root className="fc-message fc-user"><div ref={content} className="fc-bubble fc-user-markdown"><MessagePrimitive.Parts>{({part})=>part.type==="text"?<ChatText/>:null}</MessagePrimitive.Parts></div>{(state==='unknown'||state==='pending'||state==='failed')&&<small className="fc-request-state">{state==='unknown'?'Výsledek nepotvrzen – automaticky neopakovat':state==='failed'?'Požadavek nebyl zpracován':'Požadavek přijat, čeká na výsledek'}</small>}<MessageFiles/><MessageTime/><CopyAction content={content}/></MessagePrimitive.Root>;
}
function MessageCards(){
  const cards=useAuiState(s=>s.message.metadata.custom?.cards) as SourceCard[]|undefined;
  const ctx=useContext(LinkContext);
  if(!Array.isArray(cards)||!cards.length)return null;
  return <div className="fc-source-cards">{cards.slice(0,4).map((card,i)=>{
    if(!card||typeof card.title!=="string")return null;
    const external=card.source_kind==="core"||card.source_kind==="web"||card.source_kind==="directory";
    if(!external&&card.source_origin!==ctx.origin)return null;
    const dest=linkDestination(card.url,ctx.origin,ctx.framed);
    if(!dest||new URL(dest.href).origin!==(external?card.source_origin:ctx.origin))return null;
    const image=safeHref(card.image);
    const thumbnail=image&&new URL(image).protocol==="https:"&&(card.source_kind==="web"?new URL(image).origin==="https://imgs.search.brave.com":new URL(image).origin===card.source_origin)?image:null;
    const listen=(window as Window & {FreshAdvisorListen?:(href:string)=>Promise<ArticlePlayback>}).FreshAdvisorListen;
    const canListen=VOICE_ENABLED&&ctx.articleVoice&&!external&&card.type==="post"&&new URL(dest.href).origin===ctx.origin&&typeof listen==="function";
    return <div key={i} className="fc-source-item"><a className="fc-source-card" {...dest}>
      {thumbnail&&<img src={thumbnail} alt="" loading="lazy" referrerPolicy="no-referrer"/>}
      <span className="fc-source-card-copy"><small>{card.type==="product"?"Produkt":card.type==="post"?"Článek":"Stránka"}</small><strong>{card.title}</strong>{card.price&&<b>{card.price}{card.source_kind==="web"?" · indexovaná cena":""}</b>}{card.source_kind==="web"&&<small>{new URL(dest.href).hostname}{card.source_date?" · "+card.source_date:""}</small>}{typeof card.in_stock==="boolean"&&<small>{card.in_stock?"Skladem":"Není skladem"}</small>}
      {card.excerpt&&<span className="fc-source-excerpt">{card.excerpt}</span>}<span className="fc-source-cta">{card.type==="product"?"Prohlédnout produkt":card.type==="post"?"Přečíst článek":"Zjistit více"} →</span></span>
    </a>{canListen&&<ArticleListen href={dest.href} disabled={ctx.busy}/>}</div>;
  })}</div>;
}
function AssistantMessage(){
  const content=useRef<HTMLDivElement>(null);
  return <MessagePrimitive.Root className="fc-message fc-assistant"><div ref={content} className="fc-markdown">
    <MessagePrimitive.Parts>{({part})=>part.type==="text"?<ChatText/>:null}</MessagePrimitive.Parts>
    </div><MessageCards/><MessageTime/><CopyAction content={content}/></MessagePrimitive.Root>;
}
function PendingImage({file}:{file:File}){
  const [url,setUrl]=useState("");
  useEffect(()=>{const objectUrl=URL.createObjectURL(file);setUrl(objectUrl);return()=>URL.revokeObjectURL(objectUrl);},[file]);
  return url?<img className="fc-file-preview" src={url} alt=""/>:<Paperclip size={15}/>;
}
function Composer({draftKey,busy,disabled,files,setFiles,allowAttachments}:{draftKey:string;busy:boolean;disabled:boolean;files:File[];setFiles:(f:File[])=>void;allowAttachments:boolean}){
  const aui=useAui();
  const text=useAuiState(s=>s.composer.text);
  const picker=useRef<HTMLInputElement>(null);
  const voice=useContext(VoiceContext);const composerRef=useRef({text,files,busy,disabled,draftKey});composerRef.current={text,files,busy,disabled,draftKey};
  const manualFinish=useRef(false);
  const voiceStart=(dialogMode:boolean)=>{
    if(!voice||!voice.caps.stt||!voice.controller.supported()||busy||disabled||!voice.permit())return;
    if(voice.state==="recording"){manualFinish.current=true;voice.controller.finish();return;}
    if(!["idle","error"].includes(voice.state))return;
    manualFinish.current=false;voice.pending.current=false;voice.setDialog(dialogMode);voice.setActive(dialogMode?"dialog":"dictation");
    void voice.controller.record(transcript=>{
      const current=composerRef.current;const value=(current.text.trim()+" "+transcript.trim()).trim().slice(0,12000);
      if(!value)return;aui.composer.setText(value);
      try{sessionStorage.setItem("fc:draft:"+current.draftKey,value);}catch{}
      if(dialogMode&&manualFinish.current&&!current.text.trim()&&!current.files.length&&!current.busy&&!current.disabled){voice.pending.current=true;aui.composer.send();}
    });
  };
  const voiceRecording=voice?.state==="recording";
  const voiceWorking=voice&&!["idle","error"].includes(voice.state);

  const [fileError,setFileError]=useState('');
  const add=(incoming:File[])=>{if(busy||disabled||!allowAttachments)return;const next=[...files,...incoming];if(next.length>8||next.some(f=>!f.size||f.size>2*1024*1024)||next.reduce((n,f)=>n+f.size,0)>6*1024*1024){setFileError('Nejvýše 8 příloh, 2 MB na soubor a 6 MB celkem.');return;}if(next.some(f=>!/[.](pdf|txt|csv|json|md|docx|xlsx|jpe?g|png|webp)$/i.test(f.name))){setFileError('Nepodporovaný typ přílohy.');return;}setFileError('');setFiles(next);};
  // A screenshot pasted anywhere inside the focused chat frame belongs to
  // this composer, not just to its textarea. Normal text paste is unchanged.
  useEffect(()=>{
    if(!allowAttachments||busy||disabled)return;
    const paste=(event:ClipboardEvent)=>{
      const pasted=Array.from(event.clipboardData?.files||[]);
      if(!pasted.length)return;
      event.preventDefault();
      add(pasted.map(file=>file.name.includes(".")?file:new File([file],"screenshot."+(file.type==="image/jpeg"?"jpg":file.type==="image/webp"?"webp":"png"),{type:file.type})));
    };
    const drag=(event:DragEvent)=>{if(event.dataTransfer?.types.includes("Files"))event.preventDefault();};
    const drop=(event:DragEvent)=>{
      const incoming=Array.from(event.dataTransfer?.files||[]);
      if(!incoming.length)return;
      event.preventDefault();add(incoming);
    };
    document.addEventListener("paste",paste);
    document.addEventListener("dragover",drag);
    document.addEventListener("drop",drop);
    return()=>{document.removeEventListener("paste",paste);document.removeEventListener("dragover",drag);document.removeEventListener("drop",drop);};
  },[files,busy,disabled,allowAttachments,setFiles]);
  useEffect(()=>{
    try {const saved=sessionStorage.getItem("fc:draft:"+draftKey);if(saved&&!text&&!busy)aui.composer.setText(saved);} catch {}
    // Restore only when the conversation key changes, never during typing.
  },[draftKey]);
  return <ComposerPrimitive.Root className="fc-composer">
    {files.length>0&&<div className="fc-files">{files.map((file,i)=><div className="fc-file" key={i}>{file.type.startsWith("image/")?<PendingImage file={file}/>:<Paperclip size={15}/>}<span>{file.name}<small>{Math.ceil(file.size/1024)} kB{file.type.startsWith("image/")?" · vision zatím nedostupná":""}</small></span><button type="button" className="fc-icon" disabled={busy||disabled} aria-label={"Odebrat "+file.name} onClick={()=>setFiles(files.filter((_,j)=>j!==i))}><X size={15}/></button></div>)}</div>}
    {busy&&files.length>0&&<small role="status" className="fc-file-state">Odesílám a zpracovávám přílohy…</small>}
    {allowAttachments&&!busy&&!disabled&&<small className="fc-file-hint">Přilož soubor nebo vlož screenshot Ctrl+V.</small>}
    {fileError&&<small role="alert" className="fc-error">{fileError}</small>}
    <ComposerPrimitive.Input addAttachmentOnPaste={false} onChange={e=>{try{if(e.currentTarget.value)sessionStorage.setItem("fc:draft:"+draftKey,e.currentTarget.value);else sessionStorage.removeItem("fc:draft:"+draftKey);}catch{}}} aria-label="Zpráva" placeholder="Napiš, co potřebuješ…" rows={1} maxLength={12000} className="fc-input"/>
    {voice&&(voiceWorking||voice.state==="error"||voice.dialog)&&<div className="fc-voice-status" role="status">{voice.detail||({permission:"Čekám na mikrofon…",recording:"Nahrávám (max. 60 sekund)",transcribing:"Přepisuji…",preparing:"Připravuji zvuk…",playing:"Přehrávám…",blocked:"Přehrávání blokuje prohlížeč.",idle:voice.dialog?"Hlasový dialog – další tah zahájíš tlačítkem vlny.":"",error:"Hlas nedostupný."}[voice.state])}
      {voice.state==="blocked"&&<button type="button" onClick={()=>voice.controller.resume()}>Přehrát zvuk</button>}
      <button type="button" onClick={()=>{voice.controller.stop();voice.setDialog(false);voice.pending.current=false;}}>Ukončit</button>
    </div>}
    <div className="fc-composer-actions">
      {allowAttachments&&<><input ref={picker} type="file" multiple hidden accept=".pdf,.txt,.csv,.json,.md,.docx,.xlsx,.jpg,.jpeg,.png,.webp" onChange={e=>{add(Array.from(e.currentTarget.files||[]));e.currentTarget.value="";}}/><button type="button" className="fc-icon" title="Přiložit soubory" aria-label="Přiložit soubory" disabled={busy||disabled} onClick={()=>picker.current?.click()}><Paperclip size={20}/></button></>}<span className="fc-composer-note">Enter odešle · Shift+Enter nový řádek</span>
      {voice?.caps.stt&&voice.controller.supported()&&<button type="button" className="fc-icon" aria-label={voiceRecording?"Dokončit nahrávku":"Diktovat zprávu (kredity)"} title={voiceRecording?"Dokončit nahrávku":"Diktovat zprávu (kredity)"} disabled={busy||disabled||Boolean(voiceWorking&&!voiceRecording)||Boolean(voiceRecording&&voice.active==="dialog")} onClick={()=>voiceStart(false)}>{voiceRecording&&voice.active==="dictation"?<Square size={20}/>:<Mic size={20}/>}</button>}
      {voiceRecording&&voice?.active==="dialog"?<button type="button" className="fc-send" aria-label="Dokončit hlasovou zprávu" onClick={()=>voiceStart(true)}><Square size={19}/></button>:voice?.caps.stt&&voice.caps.tts&&voice.controller.supported()&&!text.trim()&&!files.length?<button type="button" className="fc-send" aria-label="Hlasový dialog (kredity)" title="Hlasový dialog (kredity)" disabled={busy||disabled||Boolean(voiceWorking)} onClick={()=>voiceStart(true)}><AudioLines size={23}/></button>:files.length>0&&!text.trim()?<button type="button" className="fc-send" aria-label="Odeslat přílohy" disabled={busy||disabled} onClick={()=>{aui.composer.setText("Zpracuj přiložené soubory.");aui.composer.send();}}><ArrowUp size={23}/></button>:<ComposerPrimitive.Send className="fc-send" aria-label="Odeslat zprávu" title="Odeslat zprávu"><ArrowUp size={23}/></ComposerPrimitive.Send>}
    </div>
  </ComposerPrimitive.Root>;
}
export function ChatThread({persona,error,busy,disabled,draftKey,files,setFiles,download,allowAttachments=true,welcomeHtml,welcomeOrigin,webSearch=false,advisor=false,articleVoice=false,voiceApi,latestAssistant}:{persona:Persona;error:string;busy:boolean;disabled:boolean;draftKey:string;files:File[];setFiles:(f:File[])=>void;download:(a:Attachment)=>Promise<void>;allowAttachments?:boolean;welcomeHtml?:string;welcomeOrigin?:string;webSearch?:boolean;advisor?:boolean;articleVoice?:boolean;voiceApi?:VoiceAPI;latestAssistant?:string}){
  // Warm only an open, usable chat. Public WordPress pages do not mount this iframe until opening the Advisor.
  useEffect(()=>{
    if(!freshVoice||disabled||!freshVoice.supported||(navigator as Navigator & {connection?:{saveData?:boolean}}).connection?.saveData)return;
    let timer:number|undefined;
    const schedule=()=>{
      if(document.visibilityState!=="visible"||freshVoice.getSnapshot().readiness!=="idle")return;
      window.clearTimeout(timer);timer=window.setTimeout(()=>{if(document.visibilityState==="visible")void freshVoice.prepare();},650);
    };
    schedule();document.addEventListener("visibilitychange",schedule);
    return()=>{window.clearTimeout(timer);document.removeEventListener("visibilitychange",schedule);};
  },[disabled]);
  const composer=<><Composer draftKey={draftKey} busy={busy} disabled={disabled} files={files} setFiles={setFiles} allowAttachments={allowAttachments}/><p>Fresh AI může chybovat. Ověřuj důležité informace.{webSearch&&" Ve veřejném vyhledávání nesdílej osobní údaje."}</p></>;
  return <VoiceProvider api={voiceApi} latest={latestAssistant} busy={busy} disabled={disabled}><LinkContext.Provider value={{origin:welcomeOrigin||location.origin,framed:window.parent!==window,articleVoice:advisor&&articleVoice,advisor,busy:busy||disabled}}><ThreadPrimitive.Root className="fc-thread">
    <ThreadPrimitive.Viewport className="fc-viewport">
      <AuiIf condition={s=>s.thread.isEmpty}>{!disabled&&<div className="fc-welcome">{welcomeHtml?<BrandWelcome html={welcomeHtml} origin={welcomeOrigin}/>:<h1>{persona.greeting||"S čím ti mohu pomoci?"}</h1>}</div>}</AuiIf>
      <DownloadContext.Provider value={download}><ThreadPrimitive.Messages components={{UserMessage,AssistantMessage}}/></DownloadContext.Provider>
      {busy&&<div className="fc-progress" role="status"><LoaderCircle size={17} className="fc-spin"/> Fresh AI Engine zpracovává požadavek…</div>}
      {error&&<div role="alert" className="fc-error">{error}</div>}
      {advisor?<ThreadPrimitive.ScrollToBottom aria-label="Přejít na konec" title="Přejít na konec" className="fc-scroll fc-advisor-scroll"><ArrowDown size={18}/></ThreadPrimitive.ScrollToBottom>:<ThreadPrimitive.ViewportFooter className="fc-footer">
        <ThreadPrimitive.ScrollToBottom aria-label="Přejít na konec" title="Přejít na konec" className="fc-scroll"><ArrowDown size={18}/></ThreadPrimitive.ScrollToBottom>
        {composer}
      </ThreadPrimitive.ViewportFooter>}
    </ThreadPrimitive.Viewport>
    {advisor&&<div className="fc-footer fc-advisor-composer-footer">{composer}</div>}
  </ThreadPrimitive.Root></LinkContext.Provider></VoiceProvider>;
}

