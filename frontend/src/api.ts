export type Persona = {assistant_name:string;avatar_key:string;greeting:string};
export type Config = {csrf:string;persona:Persona;displayName:string;showModelMeta:boolean;version:string;draftNamespace:string;mode?:"embedded"|"drawer";accessToken?:string;context?:{organization_label:string;project_label:string;module_label:string}};
export type Thread = {id:string;title:string;updated_at:string};
export type StoredMessage = {id:string;role:"user"|"assistant";content:string;created_at:string;meta?:{persona?:Persona;provider?:string;model?:string}|null};
export type Detail = {id:string;persona:Persona;messages:StoredMessage[]};
export function getConfig():Config {
  const element=document.getElementById("fresh-chat-config");
  if(!element?.textContent) throw new Error("Chybí konfigurace chatu.");
  return JSON.parse(element.textContent) as Config;
}
export function makeApi(config:Config) {
  const embedded=Boolean(config.accessToken);
  async function request<T>(path:string, init:RequestInit={}):Promise<T> {
    const headers=new Headers(init.headers);
    if(embedded) headers.set("Authorization","Bearer "+config.accessToken);
    else headers.set("X-CSRF-Token",config.csrf);
    headers.set("Accept","application/json");
    if(init.body) headers.set("Content-Type","application/json");
    const res=await fetch(embedded?path.replace("/api/","/api/embed/"):path,{...init,headers,credentials:embedded?"omit":"same-origin",cache:"no-store"});
    const body=await res.json().catch(()=>({}));
    if(!res.ok||!body.ok) throw new Error(body.error||`Chyba HTTP ${res.status}`);
    return body as T;
  }
  return {
    list:()=>request<{conversations:Thread[]}>("/api/conversations"),
    open:(id:string)=>request<Detail>("/api/conversations/"+encodeURIComponent(id)),
    create:()=>request<{id:string;persona:Persona}>("/api/conversations",{method:"POST"}),
    remove:(id:string)=>request("/api/conversations/"+encodeURIComponent(id),{method:"DELETE"}),
    send:(id:string,message:string,requestId:string)=>request<{reply:string;persona:Persona;meta?:StoredMessage["meta"]}>("/api/chat",{method:"POST",body:JSON.stringify({conversation_id:id,message,request_id:requestId})}),
    status:()=>request<{engine_ok:boolean}>("/api/status"),
  };
}
