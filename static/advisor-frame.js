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
    document.head.append(config);await import("/static/fresh-chat-ui/entry.js?v="+encodeURIComponent(cfg.version)+"-advisor3");config.remove();
  }catch(e){root.textContent=e.message||"Poradce není dostupný.";}
}
