// Layout adapted from assistant-ui ChatGPT example (MIT); see THIRD_PARTY_NOTICES.md.
import {useEffect,useRef} from "react";
import {ActionBarPrimitive,AuiIf,ComposerPrimitive,MessagePrimitive,ThreadPrimitive} from "@assistant-ui/react";
import {MarkdownTextPrimitive} from "@assistant-ui/react-markdown";
import {ArrowUp,ArrowDown,Copy,Check,LoaderCircle} from "lucide-react";
import remarkGfm from "remark-gfm";
import type {Persona} from "./api";

function CopyAction(){
  return <ActionBarPrimitive.Root hideWhenRunning className="fc-actions">
    <ActionBarPrimitive.Copy aria-label="Kopírovat zprávu" title="Kopírovat zprávu" className="fc-icon">
      <AuiIf condition={s=>s.message.isCopied}><Check size={17}/></AuiIf>
      <AuiIf condition={s=>!s.message.isCopied}><Copy size={17}/></AuiIf>
    </ActionBarPrimitive.Copy>
  </ActionBarPrimitive.Root>;
}
function UserMessage(){
  return <MessagePrimitive.Root className="fc-message fc-user"><div className="fc-bubble"><MessagePrimitive.Parts/></div><CopyAction/></MessagePrimitive.Root>;
}
function AssistantMessage(){
  return <MessagePrimitive.Root className="fc-message fc-assistant"><div className="fc-markdown">
    <MessagePrimitive.Parts>{({part})=>part.type==="text"?<MarkdownTextPrimitive remarkPlugins={[remarkGfm]} components={{img:({alt})=><span>[Obrázek: {alt||"externí obrázek"}]</span>,a:({href,children})=><a href={href} target="_blank" rel="noopener noreferrer">{children}</a>}}/>:null}</MessagePrimitive.Parts>
    </div><CopyAction/></MessagePrimitive.Root>;
}
function Composer({draftKey}:{draftKey:string}){
  const inputRef=useRef<HTMLTextAreaElement>(null);
  useEffect(()=>{
    try {
      const field=inputRef.current;
      const saved=sessionStorage.getItem("fc:draft:"+draftKey);
      if(field && saved && !field.value){
        const setter=Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,"value")?.set;
        setter?.call(field,saved);
        field.dispatchEvent(new Event("input",{bubbles:true}));
      }
    } catch { /* private browsing can disable storage */ }
  },[draftKey]);
  return <ComposerPrimitive.Root className="fc-composer">
    <ComposerPrimitive.Input ref={inputRef} onInput={e=>{try{sessionStorage.setItem("fc:draft:"+draftKey,e.currentTarget.value);}catch{}}} aria-label="Zpráva" placeholder="Napiš, co potřebuješ…" rows={1} maxLength={12000} className="fc-input"/>
    <div className="fc-composer-actions">
      <span className="fc-composer-note">Enter odešle · Shift+Enter nový řádek</span>
      <ComposerPrimitive.Send className="fc-send" aria-label="Odeslat zprávu" title="Odeslat zprávu"><ArrowUp size={23}/></ComposerPrimitive.Send>
    </div>
  </ComposerPrimitive.Root>;
}
export function ChatThread({persona,error,busy,draftKey}:{persona:Persona;error:string;busy:boolean;draftKey:string}){
  return <ThreadPrimitive.Root className="fc-thread">
    <ThreadPrimitive.Viewport className="fc-viewport">
      <AuiIf condition={s=>s.thread.isEmpty}><div className="fc-welcome"><h1>{persona.greeting||"S čím ti mohu pomoci?"}</h1></div></AuiIf>
      <ThreadPrimitive.Messages components={{UserMessage,AssistantMessage}}/>
      {busy&&<div className="fc-progress" role="status"><LoaderCircle size={17} className="fc-spin"/> Fresh AI Engine zpracovává požadavek…</div>}
      {error&&<div role="alert" className="fc-error">{error}</div>}
      <ThreadPrimitive.ViewportFooter className="fc-footer">
        <ThreadPrimitive.ScrollToBottom aria-label="Přejít na konec" title="Přejít na konec" className="fc-scroll"><ArrowDown size={18}/></ThreadPrimitive.ScrollToBottom>
        <Composer draftKey={draftKey}/>
        <p>Fresh AI může chybovat. Ověřuj důležité informace.</p>
      </ThreadPrimitive.ViewportFooter>
    </ThreadPrimitive.Viewport>
  </ThreadPrimitive.Root>;
}
