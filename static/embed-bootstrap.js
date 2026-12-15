// Central iframe: no third-party cookie, no token in URL or browser storage.
const cfg=JSON.parse(document.getElementById("fresh-embed-config").textContent);
const root=document.getElementById("fresh-chat-root");
function failure(message,status=0){return Object.assign(new Error(message),{status});}
function grant(renew=false){
  const nonce=crypto.randomUUID().replaceAll("-","")+crypto.randomUUID().replaceAll("-","");
  return new Promise((resolve,reject)=>{
    const cleanup=()=>{clearTimeout(timer);window.removeEventListener("message",receive);};
    const receive=event=>{
      if(event.source!==window.parent||event.origin!==cfg.origin||event.data?.nonce!==nonce)return;
      if(event.data.type==="fresh-chat:grant-error"){
        cleanup();
        const status=Number(event.data.status)||0;
        reject(failure(status===401||status===403?"Přihlášení nebo oprávnění v aplikaci již není platné.":"Aplikace nyní nemůže obnovit spojení.",status));return;
      }
      if(event.data.type!=="fresh-chat:grant"||typeof event.data.grant!=="string")return;
      cleanup();resolve({grant:event.data.grant,nonce});
    };
    const timer=setTimeout(()=>{cleanup();reject(failure("Aplikace neodpověděla. Obnovení spojení se nezdařilo."));},35000);
    window.addEventListener("message",receive);
    window.parent.postMessage({type:renew?"fresh-chat:renew":"fresh-chat:ready",nonce},cfg.origin);
  });
}
async function exchange(renew=false){
  const challenge=await grant(renew);
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),20000);
  try{
    const response=await fetch("/api/embed/exchange",{method:"POST",credentials:"omit",cache:"no-store",signal:controller.signal,headers:{"Content-Type":"application/json"},body:JSON.stringify({...challenge,app_code:cfg.appCode})});
    const data=await response.json();
    if(!response.ok||!data.ok)throw failure("Fresh Chat nepovolil novou relaci.",response.status===403?403:0);
    return data;
  }finally{clearTimeout(timer);}
}
if(window.parent===window){root.textContent="Otevři chat uvnitř povolené aplikace.";}
else {
  // A fresh grant is requested through the still logged-in host, not by using
  // an expired bearer as a refresh token. The UI checks the new scope identity.
  window.FreshChatRenewSession=()=>exchange(true);
  try{
    const data=await exchange();
    const config=document.createElement("script");config.type="application/json";config.id="fresh-chat-config";config.textContent=JSON.stringify(data);document.head.append(config);
    try{await import("/static/fresh-chat-ui/entry-"+encodeURIComponent(cfg.version)+".js");}
    finally{config.remove();}
  }catch(error){root.textContent=error.message||"Fresh Chat není dostupný.";}
}
