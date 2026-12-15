// Same Assistant UI, external store bridge. No API credentials or WP cookies in iframe.
const cfg=JSON.parse(document.getElementById("fresh-advisor-config").textContent);
const root=document.getElementById("fresh-chat-root");
const initialTheme=new URLSearchParams(location.search).get("theme")==="dark"?"dark":"light";
document.documentElement.dataset.advisorTheme=initialTheme;
if(window.parent===window){root.textContent="Otevři poradce na připojeném webu.";}
else{
  const nonce=crypto.randomUUID()+crypto.randomUUID();
  const waiting=new Map();
  function rpc(op,data={}){
    const id=crypto.randomUUID();
    return new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>{waiting.delete(id);reject(Error("Požadavek nebyl potvrzen. Neopakuj automaticky."));},140000);
      waiting.set(id,{resolve,reject,timer});
      window.parent.postMessage({type:"fresh-advisor:rpc",nonce,id,op,data},cfg.origin);
    });
  }
  window.addEventListener("message",e=>{
    if(e.origin!==cfg.origin||e.source!==window.parent||e.data?.type!=="fresh-advisor:result"||e.data.nonce!==nonce)return;
    const p=waiting.get(e.data.id);if(!p)return;waiting.delete(e.data.id);clearTimeout(p.timer);
    if(e.data.result?.ok)p.resolve(e.data.result);
    else{if(e.data.status===401||e.data.status===403)window.dispatchEvent(new Event("fc-embed-revoked"));p.reject(Error(e.data.result?.error||"Poradce není dostupný."));}
  });
  // Use native external-tab opening (preserves the user gesture). For same
  // origin host links, let the verified parent save its drawer state BEFORE
  // navigating. Applies also to welcome HTML and the WordPress login link.
  document.addEventListener("click",event=>{
    const a=event.target?.closest?.("a[href]");
    if(!a||!event.isTrusted||event.defaultPrevented||event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
    let url;try{url=new URL(a.href);if(!["http:","https:"].includes(url.protocol)||url.username||url.password)return;}catch{return;}
    if(url.origin===cfg.origin&&a.target==="_top"){
      event.preventDefault();
      window.parent.postMessage({type:"fresh-advisor:link",nonce,kind:"internal",href:url.href},cfg.origin);
    }else if(a.target==="_blank"){
      window.parent.postMessage({type:"fresh-advisor:link",nonce,kind:"external"},cfg.origin);
    }
  });
  window.FreshAdvisorListen=async href=>(await rpc("article",{href})).article;
  window.addEventListener("message",e=>{if(e.origin===cfg.origin&&e.source===window.parent&&e.data?.type==="fresh-advisor:voice-stop"&&e.data.nonce===nonce)window.dispatchEvent(new Event("fc-voice-stop"));});
  window.FreshAdvisorRpc=rpc;
  window.parent.postMessage({type:"fresh-advisor:ready",nonce},cfg.origin);
  try{
    const data=await rpc("init");
    const savedTheme=data.config?.brand?.theme;
    const theme=savedTheme==="dark"||savedTheme==="light"?savedTheme:initialTheme;
    document.documentElement.dataset.advisorTheme=theme;
    data.config.brand={...data.config.brand,theme};
    const config=document.createElement("script");config.type="application/json";config.id="fresh-chat-config";
    config.textContent=JSON.stringify({...data.config,advisor:true,mode:"drawer",version:cfg.version,csrf:"",showModelMeta:false});
    document.head.append(config);await import("/static/fresh-chat-ui/entry-"+encodeURIComponent(cfg.version)+".js");config.remove();
  }catch(e){root.textContent=e.message||"Poradce není dostupný.";}
}
