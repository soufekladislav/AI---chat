/* Fresh Chat Connector v1. Load from the registered central Chat origin.
 * Host backend must authorize the local session and call /v1/embed/sessions.
 * No host service key in JavaScript. */
(()=>{
"use strict";
const origin=new URL(document.currentScript.src).origin;
window.FreshChatConnector={mount({container,appCode,grantUrl,context={},mode="embedded",csrfHeaders={},onError=null}){
  if(!(container instanceof HTMLElement)||!["embedded","drawer"].includes(mode)||!/^[a-z][a-z0-9_-]{1,31}$/.test(appCode))throw Error("Invalid Fresh Chat host configuration");
  const url=new URL(grantUrl,location.origin);if(url.origin!==location.origin)throw Error("Grant endpoint must be same-origin");
  const iframe=document.createElement("iframe");iframe.title="Fresh Chat";iframe.style.cssText="display:block;width:100%;height:100%;border:0";iframe.referrerPolicy="no-referrer";
  iframe.src=origin+"/embed?app="+encodeURIComponent(appCode);
  let live=true,started=false,pending=false,lastRenew=0;
  let controller=null;
  function report(code,status=0){
    if(!live)return;
    iframe.remove();
    container.textContent=code==="frame_timeout"?"Fresh Chat se nepodařilo načíst. Ověř registraci aplikace a její origin v Superadminu.":"Fresh Chat není dostupný nebo nemáš oprávnění.";
    if(typeof onError==="function"){try{onError({code,status});}catch{}}
  }
  const timer=setTimeout(()=>{if(live&&!started)report("frame_timeout");},12000);
  async function ready(event){
    if(!live||event.origin!==origin||event.source!==iframe.contentWindow||!["fresh-chat:ready","fresh-chat:renew"].includes(event.data?.type)||typeof event.data.nonce!=="string"||!/^[a-zA-Z0-9_-]{24,128}$/.test(event.data.nonce))return;
    const renew=event.data.type==="fresh-chat:renew",nonce=event.data.nonce;
    if(renew?!started:started)return;
    function rejected(code,status=0){
      if(!live)return;
      if(!renew){report(code,status);return;}
      iframe.contentWindow?.postMessage({type:"fresh-chat:grant-error",nonce,status},origin);
    }
    if(pending||(renew&&Date.now()-lastRenew<5000)){if(renew)rejected("busy",429);return;}
    if(renew)lastRenew=Date.now();
    started=true;pending=true;clearTimeout(timer);
    controller=new AbortController();
    const current=controller;
    try{
      const timeout=setTimeout(()=>current.abort(),25000);
      let response,data;
      try{
        response=await fetch(url.href,{method:"POST",credentials:"same-origin",signal:current.signal,headers:{"Content-Type":"application/json",...csrfHeaders},body:JSON.stringify({context,nonce,mode})});
        if(response.redirected){rejected("host_rejected",401);return;}
        try{data=await response.json();}catch{rejected("host_response_invalid",response.status);return;}
      }finally{clearTimeout(timeout);}
      if(!response.ok||typeof data?.grant!=="string"){
        const code=typeof data?.code==="string"&&/^[a-z][a-z0-9_]{0,39}$/.test(data.code)?data.code:"host_rejected";
        rejected(code,response.status);return;
      }
      if(live)iframe.contentWindow?.postMessage({type:"fresh-chat:grant",grant:data.grant,nonce},origin);
    }catch{rejected(current.signal.aborted?"host_timeout":"host_network");}
    finally{pending=false;if(controller===current)controller=null;}
  }
  window.addEventListener("message",ready);container.replaceChildren(iframe);
  return {destroy(){live=false;controller?.abort();clearTimeout(timer);window.removeEventListener("message",ready);iframe.remove();}};
},
// Optional shared drawer shell. Host may instead use its own container with mount().
mountDrawer({appCode,grantUrl,context={},csrfHeaders={},label="Fresh Chat",parent=document.body,localPage=null}){
  if(localPage!==null&&(origin!==location.origin||!['personality','profile','memory','admin','news','general'].includes(localPage)))throw Error('Invalid local page');
  let active=null,open=false,currentContext=context;
  const launcher=document.createElement("button"),panel=document.createElement("section"),bar=document.createElement("header"),close=document.createElement("button"),body=document.createElement("div");
  launcher.type="button";launcher.textContent="";const avatar=document.createElement("img");avatar.src=origin+"/static/brand/icon-192.png";avatar.alt="";avatar.width=30;avatar.height=30;avatar.style.cssText="background:#fff;border-radius:50%;padding:4px";launcher.append(avatar,document.createTextNode(label));launcher.setAttribute("aria-expanded","false");launcher.setAttribute("aria-controls","fresh-chat-drawer");
  launcher.style.cssText="position:fixed;right:18px;bottom:18px;z-index:9999;background:#17251a;color:#fff;border:1px solid #9EC415;border-radius:28px;padding:7px 17px 7px 7px;display:flex;align-items:center;gap:9px;font:600 14px Poppins,system-ui,sans-serif;box-shadow:0 3px 14px #0003;cursor:pointer";
  panel.hidden=true;panel.id="fresh-chat-drawer";panel.setAttribute("role","dialog");panel.setAttribute("aria-label",label);
  panel.style.cssText="position:fixed;inset:0 0 0 auto;width:min(100vw,460px);height:100vh;height:100dvh;z-index:10000;background:#fff;box-shadow:-5px 0 24px #0003;border-radius:16px 0 0 0;overflow:hidden";
  bar.style.cssText="display:flex;align-items:center;justify-content:space-between;padding:8px 14px;background:#17251a;color:#d2ed82;font:600 14px Poppins,system-ui,sans-serif;border-bottom:3px solid #9ec415";
  bar.append(document.createTextNode(label));close.type="button";close.textContent="×";close.setAttribute("aria-label","Zavřít chat");close.style.cssText="background:transparent;color:#fff;border:0;font-size:26px;cursor:pointer";bar.append(close);
  body.style.cssText="min-height:0;min-width:0;flex:1 1 0;overflow:hidden";
  panel.append(bar,body);parent.append(launcher,panel);
  function mobileHost(){return Boolean(window.matchMedia?.("(max-width:767px)").matches);}
  function fitPanel(){
    const mobile=mobileHost(),vp=window.visualViewport;
    panel.style.boxSizing="border-box";panel.style.maxWidth="100%";
    panel.style.width=mobile?"100%":"min(100vw,460px)";
    panel.style.top=mobile&&vp?Math.max(0,vp.offsetTop)+"px":"0";
    panel.style.bottom="auto";panel.style.height=mobile&&vp?Math.max(1,Math.floor(vp.height))+"px":"100dvh";
    panel.style.maxHeight="100dvh";panel.style.left=mobile?"0":"auto";panel.style.right="0";
    panel.style.borderRadius=mobile?"0":"16px 0 0 0";
    bar.style.flex="0 0 auto";bar.style.paddingTop="max(8px, env(safe-area-inset-top))";
  }
  function hide(){if(active&&!localPage){active.destroy();active=null;}open=false;panel.hidden=true;panel.style.display="none";launcher.hidden=false;launcher.style.display="flex";launcher.setAttribute("aria-expanded","false");launcher.focus();}
  function show(){if(open)return;open=true;fitPanel();panel.hidden=false;panel.style.display="flex";panel.style.flexDirection="column";launcher.hidden=true;launcher.style.display="none";launcher.setAttribute("aria-expanded","true");
    if(!active&&localPage){
      const iframe=document.createElement("iframe");iframe.title=label;iframe.style.cssText="display:block;width:100%;height:100%;border:0";iframe.referrerPolicy="no-referrer";
      iframe.src=origin+"/account/chat-panel?page="+encodeURIComponent(localPage);
      iframe.addEventListener("load",()=>{if(open&&window.matchMedia("(pointer:fine)").matches)iframe.contentWindow?.focus();},{once:true});
      body.replaceChildren(iframe);
      active={destroy(){iframe.remove();},iframe};
    }else if(!active){active=window.FreshChatConnector.mount({container:body,appCode,grantUrl,context:currentContext,mode:"drawer",csrfHeaders});}
    close.focus();}
  function escape(e){if(open&&e.key==="Escape")hide();}
  function frameClose(e){if(open&&localPage&&e.origin===origin&&e.source===active?.iframe?.contentWindow&&(e.data?.type==="fresh-chat:close"||(e.data?.type==="fresh-chat:link"&&mobileHost())))hide();}
  launcher.addEventListener("click",show);close.addEventListener("click",hide);window.addEventListener("keydown",escape);window.addEventListener("message",frameClose);window.addEventListener("resize",fitPanel);window.visualViewport?.addEventListener("resize",fitPanel);window.visualViewport?.addEventListener("scroll",fitPanel);
  return {open:show,close:hide,setContext(next){currentContext=next;const wasOpen=open;if(wasOpen){hide();show();}},destroy(){if(active)active.destroy();window.removeEventListener("keydown",escape);window.removeEventListener("message",frameClose);window.removeEventListener("resize",fitPanel);window.visualViewport?.removeEventListener("resize",fitPanel);window.visualViewport?.removeEventListener("scroll",fitPanel);launcher.remove();panel.remove();}};
}};
})();
