/* Fresh Chat Connector v1. Load from the registered central Chat origin.
 * Host backend must authorize the local session and call /v1/embed/sessions.
 * No host service key in JavaScript. */
(()=>{
"use strict";
const origin=new URL(document.currentScript.src).origin;
window.FreshChatConnector={mount({container,appCode,grantUrl,context={},mode="embedded",csrfHeaders={}}){
  if(!(container instanceof HTMLElement)||!["embedded","drawer"].includes(mode)||!/^[a-z][a-z0-9_-]{1,31}$/.test(appCode))throw Error("Invalid Fresh Chat host configuration");
  const url=new URL(grantUrl,location.origin);if(url.origin!==location.origin)throw Error("Grant endpoint must be same-origin");
  const iframe=document.createElement("iframe");iframe.title="Fresh Chat";iframe.style.cssText="display:block;width:100%;height:100%;border:0";iframe.referrerPolicy="no-referrer";
  iframe.src=origin+"/embed?app="+encodeURIComponent(appCode);
  let live=true,started=false;
  async function ready(event){
    if(!live||started||event.origin!==origin||event.source!==iframe.contentWindow||event.data?.type!=="fresh-chat:ready"||typeof event.data.nonce!=="string")return;
    started=true;
    try{
      const response=await fetch(url.href,{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json",...csrfHeaders},body:JSON.stringify({context,nonce:event.data.nonce,mode})});
      const data=await response.json();if(!response.ok||typeof data.grant!=="string")throw Error("Host authorization failed");
      if(live)iframe.contentWindow.postMessage({type:"fresh-chat:grant",grant:data.grant,nonce:event.data.nonce},origin);
    }catch{if(live){iframe.remove();container.textContent="Fresh Chat není dostupný nebo nemáš oprávnění."}}
  }
  window.addEventListener("message",ready);container.replaceChildren(iframe);
  return {destroy(){live=false;window.removeEventListener("message",ready);iframe.remove();}};
}};
})();
