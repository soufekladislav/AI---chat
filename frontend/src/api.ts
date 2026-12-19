export type Persona = {assistant_name:string;avatar_key:string;greeting:string};
export type SourceCard={type:"product"|"post"|"page";title:string;url:string;image?:string;excerpt?:string;price?:string;in_stock?:boolean;source_origin:string;source_kind?:"core"|"web"|"directory";source_date?:string};
export type Credit = {state:"ready"|"unlinked"|"unavailable";credits?:number;billing_enabled?:boolean};
export type ArticlePlayback={title:string;text?:string;lang?:string;error?:string};
export type VoiceCaps={stt:boolean;tts:boolean};
export type Config = {voiceEnabled?:boolean;articleVoice?:boolean;articleVoiceOneClick?:boolean;initial?:{conversations:Thread[];latest:Detail|null};isAdmin?:boolean;advisor?:boolean;webSearch?:boolean;guest?:boolean;canClaimGuest?:boolean;brand?:{name:string;claim:string;color:string;theme?:"light"|"dark";avatar:string;origin?:string;welcomeHtml?:string;headerHtml?:string;launcherHtml?:string};loginUrl?:string;csrf:string;persona:Persona;displayName:string;showModelMeta:boolean;version:string;draftNamespace:string;mode?:"embedded"|"drawer";accessToken?:string;expiresIn?:number;localPage?:string|null;context?:{organization_label?:string;project_label?:string;module_label?:string}|null};
export type Thread = {id:string;title:string;updated_at:string;archived?:boolean};
export type Attachment={id:string;name:string;mime_type:string;size_bytes:number;status:string};
export type WorkProposal={request_id:string;label:string;operation:string;arguments:Record<string,string|number|null>;state:"pending"|"executing"|"executed"|"unknown"};
export type StoredMessage = {id:string;role:"user"|"assistant";content:string;created_at:string;meta?:{persona?:Persona;provider?:string;model?:string;attachments?:Attachment[];cards?:SourceCard[];work?:WorkProposal}|null;request_state?:"pending"|"completed"|"unknown"|"failed"|null};
export type Detail = {id:string;persona:Persona;messages:StoredMessage[]};
export function getConfig():Config {
  const element=document.getElementById("fresh-chat-config");
  if(!element?.textContent) throw new Error("Chybí konfigurace chatu.");
  return JSON.parse(element.textContent) as Config;
}
export function makeApi(config:Config) {
  const embedded=Boolean(config.accessToken);
  const rpc=(window as Window & {FreshAdvisorRpc?:(op:string,data?:Record<string,unknown>)=>Promise<unknown>}).FreshAdvisorRpc;
  let revoked=false;
  let expiresAt=Date.now()+Math.min(900,Math.max(1,config.expiresIn||900))*1000;
  let renewing:Promise<void>|null=null;
  let checkingContext:Promise<unknown>|null=null;
  let activeRequests=0;
  let idleResolve:(()=>void)|null=null;
  function waitForIdle():Promise<void>{return activeRequests===0?Promise.resolve():new Promise(resolve=>{idleResolve=resolve;});}
  function release(){activeRequests--;if(activeRequests===0){const done=idleResolve;idleResolve=null;done?.();}}
  async function beginRequest(){
    await ensureSession();
    // A renewal may have started while this caller awaited ensureSession.
    if(renewing)await renewing;
    if(revoked)throw revoke();
    activeRequests++;
    return release;
  }
  const renewal=()=> (window as Window & {FreshChatRenewSession?:()=>Promise<Config>}).FreshChatRenewSession;
  function revoke(){
    if(!revoked){revoked=true;config.accessToken=undefined;window.dispatchEvent(new Event('fc-embed-revoked'));}
    return new Error("Přihlášení nebo oprávnění v aplikaci již není platné. Přihlas se znovu.");
  }
  function signal(state:string){window.dispatchEvent(new CustomEvent("fc-embed-connection",{detail:state}));}
  async function ensureSession(force=false){
    if(revoked)throw revoke();
    if(!embedded)return;
    if(renewing)return renewing;
    if(!force&&Date.now()<expiresAt-180000)return;
    const renew=renewal();
    if(!renew){if(force||Date.now()>=expiresAt)throw revoke();return;}
    if(force)expiresAt=0;
    renewing=(async()=>{
      try{
        // Host bootstrap revokes the old host reference. Never renew while an
        // existing AI response, approval or other API operation is in flight.
        await waitForIdle();
        if(revoked)throw revoke();
        signal("renewing");
        const next=await renew();
        if(revoked||next.draftNamespace!==config.draftNamespace||next.mode!==config.mode)throw revoke();
        if(typeof next.accessToken!=="string"||!next.accessToken)throw Error("Fresh Chat nevrátil platnou relaci.");
        config.accessToken=next.accessToken;
        expiresAt=Date.now()+Math.min(900,Math.max(1,next.expiresIn||900))*1000;
        signal("ready");
      }catch(e){
        const status=(e as {status?:number})?.status;
        if(revoked||status===401||status===403)throw revoke();
        signal("unavailable");
        throw Error("Spojení se nyní nepodařilo obnovit. Zkus to znovu; rozepsaný text zůstává.");
      }
    })();
    try{await renewing;}finally{renewing=null;}
  }
  async function request<T>(path:string, init:RequestInit={}, retry=true):Promise<T> {
    if(revoked)throw revoke();
    if(config.advisor){if(!rpc)throw Error("Chybí hostitelský adaptér.");return await rpc("api",{path,method:init.method||"GET",body:typeof init.body==="string"?JSON.parse(init.body):null}) as T;}
    const end=await beginRequest();
    const headers=new Headers(init.headers);
    const usedToken=config.accessToken;
    if(embedded) headers.set("Authorization","Bearer "+usedToken);
    else headers.set("X-CSRF-Token",config.csrf);
    headers.set("Accept","application/json");
    if(!embedded&&config.localPage&&path==="/api/chat")headers.set("X-Fresh-Chat-Page",config.localPage);
    if(init.body&&!(init.body instanceof FormData)) headers.set("Content-Type","application/json");
    let res:Response;
    let body;
    try{
      res=await fetch(embedded?path.replace("/api/","/api/embed/"):path,{...init,headers,credentials:embedded?"omit":"same-origin",cache:"no-store"});
      body=await res.json().catch(()=>({}));
    }finally{end();}
    if(embedded&&res.status===403)throw revoke();
    if(embedded&&res.status===401){
      if(!retry){expiresAt=0;signal("unavailable");throw Error("Spojení stále není dostupné. Zkus to znovu.");}
      if(usedToken===config.accessToken)await ensureSession(true);
      // Read-only requests may be repeated once. Never replay a mutation or a paid AI request.
      if(retry&&(!init.method||init.method==="GET"))return request<T>(path,init,false);
      throw Error("Spojení bylo obnoveno. Ověř historii před případným opakováním akce.");
    }
    if(revoked)throw revoke();
    if(!res.ok||!body.ok) throw new Error(body.error||`Chyba HTTP ${res.status}`);
    return body as T;
  }
  return {
    voiceCapabilities:()=>request<VoiceCaps>("/api/voice/capabilities"),
    transcribe:async(blob:Blob,signal:AbortSignal)=>{const body=new FormData();body.append("request_id",crypto.randomUUID());body.append("audio",blob,"speech.wav");return (await request<{text:string}>("/api/voice/stt",{method:"POST",body,signal},false)).text;},
    synthesize:async(text:string,signal:AbortSignal)=>{const data=await request<{audio:string;mime:string}>("/api/voice/tts",{method:"POST",body:JSON.stringify({request_id:crypto.randomUUID(),text}),signal},false);if(data.mime!=="audio/mpeg")throw Error("Neplatný formát zvuku.");return new Blob([Uint8Array.from(atob(data.audio),c=>c.charCodeAt(0))],{type:data.mime});},
    list:(archived=false,q="",offset=0)=>request<{conversations:Thread[];total?:number;has_more?:boolean}>("/api/conversations?"+new URLSearchParams({archived:archived?"1":"0",q,offset:String(offset)})),
    change:(id:string,data:{title?:string;archived?:boolean})=>request("/api/conversations/"+encodeURIComponent(id),{method:"PATCH",body:JSON.stringify(data)}),
    open:(id:string)=>request<Detail>("/api/conversations/"+encodeURIComponent(id)),
    create:()=>request<{id:string;persona:Persona}>("/api/conversations",{method:"POST"}),
    remove:(id:string)=>request("/api/conversations/"+encodeURIComponent(id),{method:"DELETE"}),
    send:(id:string,message:string,requestId:string,files:File[]=[])=>{
      if(config.advisor)return request<{reply:string;persona:Persona;meta?:StoredMessage["meta"];messages?:StoredMessage[];work?:WorkProposal}>("/api/chat",{method:"POST",body:JSON.stringify({conversation_id:id,message,request_id:requestId})});
      const body=new FormData();body.set("conversation_id",id);body.set("message",message);body.set("request_id",requestId);files.forEach(file=>body.append("attachments",file));
      return request<{reply:string;persona:Persona;meta?:StoredMessage["meta"];messages?:StoredMessage[];work?:WorkProposal}>("/api/chat",{method:"POST",body:files.length?body:JSON.stringify({conversation_id:id,message,request_id:requestId})});
    },
    approveWork:(id:string,rid:string)=>request<{executed:boolean;reply:string}>("/api/conversations/"+encodeURIComponent(id)+"/work/"+encodeURIComponent(rid)+"/approve",{method:"POST",body:JSON.stringify({confirmed:true})}),
    share:(id:string)=>request<{path:string;expires_days:number}>("/api/conversations/"+encodeURIComponent(id)+"/share",{method:"POST",body:JSON.stringify({confirmed:true})}),
    revokeShare:(id:string)=>request<{revoked:boolean}>("/api/conversations/"+encodeURIComponent(id)+"/share",{method:"DELETE"}),
    download:async(file:Attachment)=>{
      let usedToken=config.accessToken;
      const fetchFile=async()=>{
        const end=await beginRequest();
        try{
          usedToken=config.accessToken;
          return await fetch((embedded?"/api/embed/attachments/":"/api/attachments/")+encodeURIComponent(file.id),{credentials:embedded?"omit":"same-origin",headers:embedded?{"Authorization":"Bearer "+usedToken}:{},cache:"no-store"});
        }finally{end();}
      };
      let res=await fetchFile();
      if(embedded&&res.status===401){if(usedToken===config.accessToken)await ensureSession(true);res=await fetchFile();}
      if(embedded&&res.status===403)throw revoke();
      if(embedded&&res.status===401){expiresAt=0;signal("unavailable");}
      if(revoked)throw revoke();
      if(!res.ok)throw Error("Přílohu nelze stáhnout.");
      const url=URL.createObjectURL(await res.blob());const link=document.createElement("a");link.href=url;link.download=file.name;link.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
    },
    status:()=>request<{engine_ok:boolean;authorization_verified:boolean;credits_verified:boolean;credit?:Credit|null}>("/api/status"),
    credits:()=>request<{credit:Credit|null}>("/api/account/credits"),
    checkContext:()=>{
      // Coalesce overlapping heartbeat/focus/manual checks, never cache authorization.
      if(!checkingContext)checkingContext=request("/api/context").finally(()=>{checkingContext=null;});
      return checkingContext;
    },
    claimGuest:()=>request<{moved:number}>("/api/advisor/claim",{method:"POST",body:JSON.stringify({confirmed:true})}),
  };
}

