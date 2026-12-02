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
},
// Optional shared drawer shell. Host may instead use its own container with mount().
mountDrawer({appCode,grantUrl,context={},csrfHeaders={},label="Fresh Chat",parent=document.body}){
  let active=null,open=false,currentContext=context;
  const launcher=document.createElement("button"),panel=document.createElement("section"),bar=document.createElement("header"),close=document.createElement("button"),body=document.createElement("div");
  launcher.type="button";launcher.textContent=label;launcher.setAttribute("aria-expanded","false");
  launcher.style.cssText="position:fixed;right:18px;bottom:18px;z-index:9999;background:#9EC415;color:#182400;border:0;border-radius:26px;padding:12px 20px;font:600 14px Poppins,system-ui,sans-serif;box-shadow:0 3px 14px #0003;cursor:pointer";
  panel.hidden=true;panel.setAttribute("role","dialog");panel.setAttribute("aria-label",label);
  panel.style.cssText="position:fixed;inset:auto 0 0 auto;width:min(100vw,460px);height:min(100dvh,850px);z-index:10000;background:#fff;box-shadow:-5px 0 24px #0003;border-radius:16px 0 0 0;overflow:hidden";
  bar.style.cssText="display:flex;align-items:center;justify-content:space-between;padding:8px 14px;background:#17251a;color:#d2ed82;font:600 14px Poppins,system-ui,sans-serif;border-bottom:3px solid #9ec415";
  bar.append(document.createTextNode(label));close.type="button";close.textContent="×";close.setAttribute("aria-label","Zavřít chat");close.style.cssText="background:transparent;color:#fff;border:0;font-size:26px;cursor:pointer";bar.append(close);
  body.style.cssText="min-height:0;flex:1";
  panel.append(bar,body);parent.append(launcher,panel);
  function hide(){if(active){active.destroy();active=null;}open=false;panel.hidden=true;panel.style.display="none";launcher.setAttribute("aria-expanded","false");launcher.focus();}
  function show(){if(open)return;open=true;panel.hidden=false;panel.style.display="flex";panel.style.flexDirection="column";launcher.setAttribute("aria-expanded","true");
    active=window.FreshChatConnector.mount({container:body,appCode,grantUrl,context:currentContext,mode:"drawer",csrfHeaders});close.focus();}
  function escape(e){if(open&&e.key==="Escape")hide();}
  launcher.addEventListener("click",show);close.addEventListener("click",hide);window.addEventListener("keydown",escape);
  return {open:show,close:hide,setContext(next){currentContext=next;const wasOpen=open;if(wasOpen){hide();show();}},destroy(){if(active)active.destroy();window.removeEventListener("keydown",escape);launcher.remove();panel.remove();}};
}};
})();
