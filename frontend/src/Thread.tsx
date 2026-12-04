// Layout adapted from assistant-ui ChatGPT example (MIT); see THIRD_PARTY_NOTICES.md.
import {useEffect,useRef,useState,createContext,useContext} from "react";
import {ActionBarPrimitive,AuiIf,useAui,useAuiState,ComposerPrimitive,MessagePrimitive,ThreadPrimitive} from "@assistant-ui/react";
import {MarkdownTextPrimitive} from "@assistant-ui/react-markdown";
import {ArrowUp,ArrowDown,Copy,Check,LoaderCircle,Paperclip,X,Download} from "lucide-react";
import remarkGfm from "remark-gfm";
import type {Persona,Attachment} from "./api";
const DownloadContext=createContext<(a:Attachment)=>Promise<void>>(async()=>{});
function safeHref(href?:string){try{if(!href)return null;const u=new URL(href);return ["https:","http:"].includes(u.protocol)&&!u.username&&!u.password?u.href:null;}catch{return null;}}
const states:Record<string,string>={text_extracted:"Text načten",text_truncated:"Text částečně načten",needs_vision:"Obrazová analýza zatím nedostupná",encrypted_pdf:"Šifrované PDF",extract_error:"Text nelze načíst",empty:"Bez textu"};
function MessageFiles(){const files=useAuiState(s=>s.message.metadata.custom?.attachments) as Attachment[]|undefined;const download=useContext(DownloadContext);return files?.length?<div className="fc-files">{files.map(f=><button type="button" className="fc-file" key={f.id} onClick={()=>void download(f)}><Download size={15}/><span>{f.name}<small>{states[f.status]||f.status} · {Math.ceil(f.size_bytes/1024)} kB</small></span></button>)}</div>:null;}
function MessageTime(){const at=useAuiState(s=>s.message.createdAt);return at?<small className="fc-message-time">{at.toLocaleString("cs-CZ")}</small>:null;}

function CopyAction(){
  return <ActionBarPrimitive.Root hideWhenRunning className="fc-actions">
    <ActionBarPrimitive.Copy aria-label="Kopírovat zprávu" title="Kopírovat zprávu" className="fc-icon">
      <AuiIf condition={s=>s.message.isCopied}><Check size={17}/></AuiIf>
      <AuiIf condition={s=>!s.message.isCopied}><Copy size={17}/></AuiIf>
    </ActionBarPrimitive.Copy>
  </ActionBarPrimitive.Root>;
}
function UserMessage(){
  const state=useAuiState(s=>s.message.metadata.custom?.requestState);
  return <MessagePrimitive.Root className="fc-message fc-user"><div className="fc-bubble"><MessagePrimitive.Parts/></div>{(state==='unknown'||state==='pending'||state==='failed')&&<small className="fc-request-state">{state==='unknown'?'Výsledek nepotvrzen – automaticky neopakovat':state==='failed'?'Požadavek nebyl zpracován':'Požadavek přijat, čeká na výsledek'}</small>}<MessageFiles/><MessageTime/><CopyAction/></MessagePrimitive.Root>;
}
function AssistantMessage(){
  return <MessagePrimitive.Root className="fc-message fc-assistant"><div className="fc-markdown">
    <MessagePrimitive.Parts>{({part})=>part.type==="text"?<MarkdownTextPrimitive remarkPlugins={[remarkGfm]} components={{img:({alt})=><span>[Obrázek: {alt||"externí obrázek"}]</span>,a:({href,children})=>{const url=safeHref(href);return url?<a href={url} target="_blank" rel="noopener noreferrer">{children}</a>:<span>{children}</span>}}}/>:null}</MessagePrimitive.Parts>
    </div><MessageTime/><CopyAction/></MessagePrimitive.Root>;
}
function Composer({draftKey,busy,disabled,files,setFiles,allowAttachments}:{draftKey:string;busy:boolean;disabled:boolean;files:File[];setFiles:(f:File[])=>void;allowAttachments:boolean}){
  const aui=useAui();
  const text=useAuiState(s=>s.composer.text);
  const picker=useRef<HTMLInputElement>(null);
  const [fileError,setFileError]=useState('');
  const add=(incoming:File[])=>{if(busy||disabled||!allowAttachments)return;const next=[...files,...incoming];if(next.length>8||next.some(f=>!f.size||f.size>2*1024*1024)||next.reduce((n,f)=>n+f.size,0)>6*1024*1024){setFileError('Nejvýše 8 příloh, 2 MB na soubor a 6 MB celkem.');return;}if(next.some(f=>!/[.](pdf|txt|csv|json|md|jpe?g|png|webp)$/i.test(f.name))){setFileError('Nepodporovaný typ přílohy.');return;}setFileError('');setFiles(next);};
  useEffect(()=>{
    try {const saved=sessionStorage.getItem("fc:draft:"+draftKey);if(saved&&!text&&!busy)aui.composer.setText(saved);} catch {}
    // Restore only when the conversation key changes, never during typing.
  },[draftKey]);
  return <ComposerPrimitive.Root className="fc-composer" onDragOver={e=>{if(e.dataTransfer.types.includes("Files"))e.preventDefault();}} onDrop={e=>{if(e.dataTransfer.files.length){e.preventDefault();add(Array.from(e.dataTransfer.files));}}}>
    {files.length>0&&<div className="fc-files">{files.map((file,i)=><div className="fc-file" key={i}><Paperclip size={15}/><span>{file.name}<small>{Math.ceil(file.size/1024)} kB{file.type.startsWith("image/")?" · vision zatím nedostupná":""}</small></span><button type="button" className="fc-icon" disabled={busy||disabled} aria-label={"Odebrat "+file.name} onClick={()=>setFiles(files.filter((_,j)=>j!==i))}><X size={15}/></button></div>)}</div>}
    {fileError&&<small role="alert" className="fc-error">{fileError}</small>}
    <ComposerPrimitive.Input addAttachmentOnPaste={false} onPaste={e=>{const pasted=Array.from(e.clipboardData.files);if(pasted.length){e.preventDefault();add(pasted.map(f=>f.name.includes(".")?f:new File([f],"screenshot."+(f.type==="image/jpeg"?"jpg":f.type==="image/webp"?"webp":"png"),{type:f.type})));}}} onChange={e=>{try{if(e.currentTarget.value)sessionStorage.setItem("fc:draft:"+draftKey,e.currentTarget.value);else sessionStorage.removeItem("fc:draft:"+draftKey);}catch{}}} aria-label="Zpráva" placeholder="Napiš, co potřebuješ…" rows={1} maxLength={12000} className="fc-input"/>
    <div className="fc-composer-actions">
      {allowAttachments&&<><input ref={picker} type="file" multiple hidden accept=".pdf,.txt,.csv,.json,.md,.jpg,.jpeg,.png,.webp" onChange={e=>{add(Array.from(e.currentTarget.files||[]));e.currentTarget.value="";}}/><button type="button" className="fc-icon" title="Přiložit soubory" aria-label="Přiložit soubory" disabled={busy||disabled} onClick={()=>picker.current?.click()}><Paperclip size={20}/></button></>}<span className="fc-composer-note">Enter odešle · Shift+Enter nový řádek</span>
      {files.length>0&&!text.trim()?<button type="button" className="fc-send" aria-label="Odeslat přílohy" disabled={busy||disabled} onClick={()=>{aui.composer.setText("Zpracuj přiložené soubory.");aui.composer.send();}}><ArrowUp size={23}/></button>:<ComposerPrimitive.Send className="fc-send" aria-label="Odeslat zprávu" title="Odeslat zprávu"><ArrowUp size={23}/></ComposerPrimitive.Send>}
    </div>
  </ComposerPrimitive.Root>;
}
export function ChatThread({persona,error,busy,disabled,draftKey,files,setFiles,download,allowAttachments=true}:{persona:Persona;error:string;busy:boolean;disabled:boolean;draftKey:string;files:File[];setFiles:(f:File[])=>void;download:(a:Attachment)=>Promise<void>;allowAttachments?:boolean}){
  return <ThreadPrimitive.Root className="fc-thread">
    <ThreadPrimitive.Viewport className="fc-viewport">
      <AuiIf condition={s=>s.thread.isEmpty}><div className="fc-welcome"><h1>{persona.greeting||"S čím ti mohu pomoci?"}</h1></div></AuiIf>
      <DownloadContext.Provider value={download}><ThreadPrimitive.Messages components={{UserMessage,AssistantMessage}}/></DownloadContext.Provider>
      {busy&&<div className="fc-progress" role="status"><LoaderCircle size={17} className="fc-spin"/> Fresh AI Engine zpracovává požadavek…</div>}
      {error&&<div role="alert" className="fc-error">{error}</div>}
      <ThreadPrimitive.ViewportFooter className="fc-footer">
        <ThreadPrimitive.ScrollToBottom aria-label="Přejít na konec" title="Přejít na konec" className="fc-scroll"><ArrowDown size={18}/></ThreadPrimitive.ScrollToBottom>
        <Composer draftKey={draftKey} busy={busy} disabled={disabled} files={files} setFiles={setFiles} allowAttachments={allowAttachments}/>
        <p>Fresh AI může chybovat. Ověřuj důležité informace.</p>
      </ThreadPrimitive.ViewportFooter>
    </ThreadPrimitive.Viewport>
  </ThreadPrimitive.Root>;
}
