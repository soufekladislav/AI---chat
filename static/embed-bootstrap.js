// Central iframe: no third-party cookie, no token in URL or browser storage.
const cfg=JSON.parse(document.getElementById("fresh-embed-config").textContent);
const root=document.getElementById("fresh-chat-root");
const nonce=crypto.randomUUID().replaceAll("-","")+crypto.randomUUID().replaceAll("-","");
let exchanged=false;
if(window.parent===window){root.textContent="Otevři chat uvnitř povolené aplikace.";}
else {
  const receive=async event=>{
    if(event.source!==window.parent||event.origin!==cfg.origin||event.data?.type!=="fresh-chat:grant"||event.data.nonce!==nonce||exchanged)return;
    exchanged=true;
    window.removeEventListener("message",receive);
    try {
      const response=await fetch("/api/embed/exchange",{method:"POST",credentials:"omit",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify({grant:event.data.grant,nonce,app_code:cfg.appCode})});
      const data=await response.json();
      if(!response.ok||!data.ok)throw Error(data.error||"Přístup odepřen.");
      const config=document.createElement("script");config.type="application/json";config.id="fresh-chat-config";config.textContent=JSON.stringify(data);document.head.append(config);
      await import("/static/fresh-chat-ui/entry.js?v="+encodeURIComponent(cfg.version));
      config.remove(); // token stays only in module memory
    }catch(error){root.textContent=error.message||"Fresh Chat není dostupný.";}
  };
  window.addEventListener("message",receive);
  window.parent.postMessage({type:"fresh-chat:ready",nonce},cfg.origin);
  setTimeout(()=>{if(!exchanged){window.removeEventListener("message",receive);root.textContent="Aplikace nepředala autorizovanou relaci. Otevři chat znovu.";}},30000);
}
