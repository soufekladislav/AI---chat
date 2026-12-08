export type Persona = {assistant_name:string;avatar_key:string;greeting:string};
export type SourceCard={type:"product"|"post"|"page";title:string;url:string;image?:string;excerpt?:string;price?:string;in_stock?:boolean;source_origin:string;source_kind?:"core"|"web"|"directory";source_date?:string};
export type Credit = {state:"ready"|"unlinked"|"unavailable";credits?:number;billing_enabled?:boolean};
export type Config = {initial?:{conversations:Thread[];latest:Detail|null};isAdmin?:boolean;advisor?:boolean;webSearch?:boolean;guest?:boolean;canClaimGuest?:boolean;brand?:{name:string;claim:string;color:string;theme?:"light"|"dark";avatar:string;origin?:string;welcomeHtml?:string;headerHtml?:string;launcherHtml?:string};loginUrl?:string;csrf:string;persona:Persona;displayName:string;showModelMeta:boolean;version:string;draftNamespace:string;mode?:"embedded"|"drawer";accessToken?:string;localPage?:string|null;context?:{organization_label?:string;project_label?:string;module_label?:string}|null};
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
  async function request<T>(path:string, init:RequestInit={}):Promise<T> {
    if(revoked)throw new Error("Relace vypršela. Otevři chat znovu.");
    if(config.advisor){if(!rpc)throw Error("Chybí hostitelský adaptér.");return await rpc("api",{path,method:init.method||"GET",body:typeof init.body==="string"?JSON.parse(init.body):null}) as T;}
    const headers=new Headers(init.headers);
    if(embedded) headers.set("Authorization","Bearer "+config.accessToken);
    else headers.set("X-CSRF-Token",config.csrf);
    headers.set("Accept","application/json");
    if(!embedded&&config.localPage&&path==="/api/chat")headers.set("X-Fresh-Chat-Page",config.localPage);
    if(init.body&&!(init.body instanceof FormData)) headers.set("Content-Type","application/json");
    const res=await fetch(embedded?path.replace("/api/","/api/embed/"):path,{...init,headers,credentials:embedded?"omit":"same-origin",cache:"no-store"});
    const body=await res.json().catch(()=>({}));
    if(embedded&&(res.status===401||res.status===403)) {revoked=true;config.accessToken=undefined;window.dispatchEvent(new Event('fc-embed-revoked'));}
    if(revoked)throw new Error("Relace vypršela nebo se změnila oprávnění. Otevři chat znovu.");
    if(!res.ok||!body.ok) throw new Error(body.error||`Chyba HTTP ${res.status}`);
    return body as T;
  }
  return {
    list:(archived=false,q="")=>request<{conversations:Thread[]}>("/api/conversations?"+new URLSearchParams({archived:archived?"1":"0",q})),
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
      if(revoked)throw Error("Relace vypršela.");
      const res=await fetch((embedded?"/api/embed/attachments/":"/api/attachments/")+encodeURIComponent(file.id),{credentials:embedded?"omit":"same-origin",headers:embedded?{"Authorization":"Bearer "+config.accessToken}:{},cache:"no-store"});
      if(embedded&&(res.status===401||res.status===403)){revoked=true;config.accessToken=undefined;window.dispatchEvent(new Event('fc-embed-revoked'));}
      if(!res.ok)throw Error("Přílohu nelze stáhnout.");
      const url=URL.createObjectURL(await res.blob());const link=document.createElement("a");link.href=url;link.download=file.name;link.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
    },
    status:()=>request<{engine_ok:boolean;authorization_verified:boolean;credits_verified:boolean;credit?:Credit|null}>("/api/status"),
    credits:()=>request<{credit:Credit|null}>("/api/account/credits"),
    checkContext:()=>request("/api/context"),
    claimGuest:()=>request<{moved:number}>("/api/advisor/claim",{method:"POST",body:JSON.stringify({confirmed:true})}),
  };
}
